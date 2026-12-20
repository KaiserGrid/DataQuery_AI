"""
Data Manager Module
Handles CSV/Excel ingestion, isolated DuckDB sessions, materialized BASE TABLEs,
strict read-only SQL validation, and cross-table relationship detection.
"""

from __future__ import annotations

import logging
import math
import re
import shutil
import time
import uuid
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path
from typing import Any

import duckdb
import pandas as pd

logger = logging.getLogger(__name__)

_ALLOWED_START_KEYWORDS = {"SELECT", "WITH", "EXPLAIN", "DESCRIBE", "SHOW", "SUMMARIZE"}

_FORBIDDEN_KEYWORDS = {
    "INSERT",
    "UPDATE",
    "DELETE",
    "DROP",
    "ALTER",
    "CREATE",
    "TRUNCATE",
    "REPLACE",
    "MERGE",
    "ATTACH",
    "DETACH",
    "COPY",
    "EXPORT",
    "IMPORT",
    "PRAGMA",
    "INSTALL",
    "LOAD",
    "CALL",
    "VACUUM",
    "CHECKPOINT",
    "SET",
    "RESET",
    "GRANT",
    "REVOKE",
}


class SessionNotFoundError(KeyError):
    """Raised when a DuckDB session ID does not exist."""


class TableNotFoundError(KeyError):
    """Raised when a requested table does not exist in the session."""


def strip_sql_comments_and_strings(sql: str) -> str:
    """Remove SQL comments and single-quoted string literals for safe keyword inspection."""
    cleaned = re.sub(r"/\*.*?\*/", " ", sql, flags=re.DOTALL)
    cleaned = re.sub(r"--[^\n]*", " ", cleaned)
    cleaned = re.sub(r"'(?:''|[^'])*'", " '' ", cleaned)
    return cleaned


def validate_readonly_sql(sql_query: str) -> str:
    """
    Validate that sql_query is a single read-only analytical statement.
    Returns normalized SQL (without trailing semicolon) or raises ValueError.
    """
    if not sql_query or not sql_query.strip():
        raise ValueError("SQL query is empty.")

    normalized = sql_query.strip()
    if normalized.endswith(";"):
        normalized = normalized[:-1].strip()

    sanitized = strip_sql_comments_and_strings(normalized)
    if ";" in sanitized:
        raise ValueError("Only a single read-only SQL statement is allowed.")

    tokens = re.findall(r"[A-Za-z_][A-Za-z0-9_]*", sanitized)
    if not tokens:
        raise ValueError("SQL query contains no valid statements.")

    first_kw = tokens[0].upper()
    if first_kw not in _ALLOWED_START_KEYWORDS:
        raise ValueError(
            f"Read-only mode: statement starting with '{first_kw}' is not permitted."
        )

    blocked = sorted({t.upper() for t in tokens} & _FORBIDDEN_KEYWORDS)
    if blocked:
        raise ValueError(
            f"Read-only mode: forbidden SQL keyword(s) detected: {', '.join(blocked)}."
        )

    return normalized


def _serialize_value(value: Any) -> Any:
    """Convert DuckDB / pandas values into strictly JSON-safe Python values."""
    if value is None or isinstance(value, bool):
        return value
    if isinstance(value, (int, str)):
        return value
    if isinstance(value, float):
        return None if (math.isnan(value) or math.isinf(value)) else value
    if isinstance(value, Decimal):
        fval = float(value)
        return None if (math.isnan(fval) or math.isinf(fval)) else fval
    if isinstance(value, (pd.Timestamp, datetime, date)):
        return value.isoformat()
    if isinstance(value, bytes):
        return value.decode("utf-8", errors="replace")
    try:
        if pd.isna(value):
            return None
    except (TypeError, ValueError):
        pass
    return str(value)


def _quote_ident(name: str) -> str:
    return f'"{str(name).replace(chr(34), chr(34) * 2)}"'


class DataManager:
    """Manages data sessions with isolated, materialized DuckDB instances."""

    def __init__(self, base_storage_path: str | Path):
        self.base_storage_path = Path(base_storage_path)
        self.base_storage_path.mkdir(parents=True, exist_ok=True)
        self.active_sessions: dict[str, duckdb.DuckDBPyConnection] = {}
        self.schema_overrides: dict[str, dict[str, dict[str, Any]]] = {}
        self.uploaded_files: dict[str, list[dict[str, Any]]] = {}
        logger.info("DataManager initialized with storage path: %s", base_storage_path)

    def _clean_identifier(self, raw_name: str, prefix: str, fallback: str) -> str:
        clean_name = str(raw_name).strip()
        clean_name = re.sub(r"[^a-zA-Z0-9_]", "_", clean_name).lower()
        clean_name = re.sub(r"_+", "_", clean_name).strip("_")
        if clean_name and clean_name[0].isdigit():
            clean_name = f"{prefix}_{clean_name}"
        return clean_name or fallback

    def _dedupe_columns(self, columns: list[Any]) -> list[str]:
        seen: dict[str, int] = {}
        result: list[str] = []
        for col in columns:
            base = self._clean_identifier(col, "col", "unnamed_column")
            count = seen.get(base, 0)
            seen[base] = count + 1
            result.append(base if count == 0 else f"{base}_{count + 1}")
        return result

    def _unique_table_name(
        self, connection: duckdb.DuckDBPyConnection, desired_name: str
    ) -> str:
        existing = {
            row[0]
            for row in connection.execute(
                "SELECT table_name FROM information_schema.tables "
                "WHERE table_schema = 'main' AND table_type = 'BASE TABLE'"
            ).fetchall()
        }
        if desired_name not in existing:
            return desired_name
        idx = 2
        while f"{desired_name}_{idx}" in existing:
            idx += 1
        return f"{desired_name}_{idx}"

    def _materialize_dataframe(
        self,
        connection: duckdb.DuckDBPyConnection,
        desired_table_name: str,
        df: pd.DataFrame,
        replace: bool = False,
    ) -> tuple[str, list[str]]:
        df = df.copy()
        deduped_cols = self._dedupe_columns(list(df.columns))
        df.columns = deduped_cols

        table_name = (
            desired_table_name
            if replace
            else self._unique_table_name(connection, desired_table_name)
        )
        staging = f"__staging_{uuid.uuid4().hex[:10]}"
        connection.register(staging, df)
        try:
            connection.execute(
                f"CREATE OR REPLACE TABLE {_quote_ident(table_name)} "
                f"AS SELECT * FROM {_quote_ident(staging)}"
            )
        finally:
            try:
                connection.unregister(staging)
            except Exception:
                pass
        return table_name, deduped_cols

    def create_session(self) -> str:
        session_id = str(uuid.uuid4())
        session_dir = self.base_storage_path / session_id
        session_dir.mkdir(parents=True, exist_ok=True)
        connection = duckdb.connect(str(session_dir / "data.duckdb"))

        self.active_sessions[session_id] = connection
        self.schema_overrides[session_id] = {}
        self.uploaded_files[session_id] = []
        return session_id

    def get_connection(self, session_id: str) -> duckdb.DuckDBPyConnection:
        if session_id not in self.active_sessions:
            raise SessionNotFoundError(f"Session {session_id} not found")
        return self.active_sessions[session_id]

    def load_file_from_path(
        self,
        session_id: str,
        file_path: Path,
        original_filename: str,
        replace: bool = False,
    ) -> dict[str, Any]:
        connection = self.get_connection(session_id)
        ext = Path(original_filename).suffix.lower()
        tables_info: dict[str, Any] = {}

        if ext == ".csv":
            df = pd.read_csv(file_path)
            desired = self._clean_identifier(
                Path(original_filename).stem, "table", "unnamed_table"
            )
            table_name, cols = self._materialize_dataframe(
                connection, desired, df, replace=replace
            )
            tables_info[table_name] = {
                "rows": len(df),
                "columns": cols,
                "dtypes": {cols[i]: str(dt) for i, dt in enumerate(df.dtypes.tolist())},
                "source_file": original_filename,
            }
        elif ext in {".xlsx", ".xls"}:
            excel_file = pd.ExcelFile(file_path)
            try:
                for sheet_name in excel_file.sheet_names:
                    df = pd.read_excel(excel_file, sheet_name=sheet_name)
                    if df.empty and len(df.columns) == 0:
                        continue
                    desired = self._clean_identifier(
                        sheet_name, "table", "unnamed_table"
                    )
                    table_name, cols = self._materialize_dataframe(
                        connection, desired, df, replace=replace
                    )
                    tables_info[table_name] = {
                        "rows": len(df),
                        "columns": cols,
                        "dtypes": {
                            cols[i]: str(dt) for i, dt in enumerate(df.dtypes.tolist())
                        },
                        "source_file": f"{original_filename}::{sheet_name}",
                    }
            finally:
                excel_file.close()
        else:
            raise ValueError("Only CSV, XLSX, and XLS files are supported.")

        self.uploaded_files.setdefault(session_id, []).append(
            {
                "name": original_filename,
                "size": file_path.stat().st_size if file_path.exists() else 0,
                "uploaded_at": datetime.now().isoformat(),
                "tables": list(tables_info.keys()),
            }
        )
        return tables_info

    def get_uploaded_files(self, session_id: str) -> list[dict[str, Any]]:
        self.get_connection(session_id)
        return self.uploaded_files.get(session_id, [])

    def execute_query_detailed(
        self, session_id: str, sql_query: str
    ) -> tuple[list[dict[str, Any]], list[str], float, str]:
        connection = self.get_connection(session_id)
        safe_sql = validate_readonly_sql(sql_query)

        t0 = time.perf_counter()
        cursor = connection.execute(safe_sql)
        raw_rows = cursor.fetchall()
        columns = [desc[0] for desc in cursor.description] if cursor.description else []
        elapsed_ms = round((time.perf_counter() - t0) * 1000, 2)

        data = [
            {columns[i]: _serialize_value(row[i]) for i in range(len(columns))}
            for row in raw_rows
        ]
        return data, columns, elapsed_ms, safe_sql

    def execute_query(self, session_id: str, sql_query: str) -> list[dict[str, Any]]:
        data, _, _, _ = self.execute_query_detailed(session_id, sql_query)
        return data

    def explain_sql(self, session_id: str, sql_query: str) -> tuple[bool, str | None]:
        connection = self.get_connection(session_id)
        try:
            safe_sql = validate_readonly_sql(sql_query)
            connection.execute(f"EXPLAIN {safe_sql}")
            return True, None
        except Exception as e:
            return False, str(e)

    def delete_table(self, session_id: str, table_name: str) -> None:
        connection = self.get_connection(session_id)
        existing = {
            row[0]
            for row in connection.execute(
                "SELECT table_name FROM information_schema.tables "
                "WHERE table_schema = 'main' AND table_type = 'BASE TABLE'"
            ).fetchall()
        }
        if table_name not in existing:
            raise TableNotFoundError(f"Table '{table_name}' not found")
        connection.execute(f"DROP TABLE {_quote_ident(table_name)}")
        self.schema_overrides.get(session_id, {}).pop(table_name, None)

    def save_schema_overrides(
        self, session_id: str, overrides: dict[str, dict[str, Any]]
    ) -> None:
        self.get_connection(session_id)
        self.schema_overrides[session_id] = overrides

    def get_schema_overrides(self, session_id: str) -> dict[str, dict[str, Any]]:
        return self.schema_overrides.get(session_id, {})

    def detect_relationships(
        self, schema: dict[str, Any]
    ) -> list[dict[str, Any]]:
        tables = list(schema.keys())
        if len(tables) < 2:
            return []

        relationships: list[dict[str, Any]] = []
        seen: set[tuple[str, str, str, str]] = set()

        for i in range(len(tables)):
            for j in range(i + 1, len(tables)):
                t1, t2 = tables[i], tables[j]
                cols1 = {c["name"] for c in schema[t1]["columns"]}
                cols2 = {c["name"] for c in schema[t2]["columns"]}

                for col in sorted(cols1 & cols2):
                    low = col.lower()
                    if (
                        low == "id"
                        or low.endswith("_id")
                        or low.endswith("_key")
                        or low.endswith("_code")
                    ):
                        key = (t1, col, t2, col)
                        if key not in seen:
                            seen.add(key)
                            relationships.append(
                                {
                                    "left_table": t1,
                                    "left_column": col,
                                    "right_table": t2,
                                    "right_column": col,
                                    "confidence": 0.9,
                                    "reason": f"Shared key column '{col}'",
                                }
                            )

                for col1 in cols1:
                    if col1.endswith("_id"):
                        stem = col1[:-3]
                        if (t2 == stem or t2 == f"{stem}s" or t2.startswith(stem)) and "id" in cols2:
                            key = (t1, col1, t2, "id")
                            if key not in seen:
                                seen.add(key)
                                relationships.append(
                                    {
                                        "left_table": t1,
                                        "left_column": col1,
                                        "right_table": t2,
                                        "right_column": "id",
                                        "confidence": 0.85,
                                        "reason": f"Foreign key match ({t1}.{col1} → {t2}.id)",
                                    }
                                )
                for col2 in cols2:
                    if col2.endswith("_id"):
                        stem = col2[:-3]
                        if (t1 == stem or t1 == f"{stem}s" or t1.startswith(stem)) and "id" in cols1:
                            key = (t2, col2, t1, "id")
                            if key not in seen:
                                seen.add(key)
                                relationships.append(
                                    {
                                        "left_table": t2,
                                        "left_column": col2,
                                        "right_table": t1,
                                        "right_column": "id",
                                        "confidence": 0.85,
                                        "reason": f"Foreign key match ({t2}.{col2} → {t1}.id)",
                                    }
                                )

        relationships.sort(key=lambda r: r["confidence"], reverse=True)
        return relationships

    def get_schema(self, session_id: str) -> dict[str, Any]:
        connection = self.get_connection(session_id)
        tables_result = connection.execute(
            "SELECT table_name FROM information_schema.tables "
            "WHERE table_schema = 'main' AND table_type = 'BASE TABLE' "
            "ORDER BY table_name"
        ).fetchall()

        schema: dict[str, Any] = {}
        for (table_name,) in tables_result:
            columns_result = connection.execute(
                "SELECT column_name, data_type, is_nullable "
                "FROM information_schema.columns "
                "WHERE table_name = ? AND table_schema = 'main' "
                "ORDER BY ordinal_position",
                [table_name],
            ).fetchall()

            q_table = _quote_ident(table_name)
            try:
                row_count = connection.execute(f"SELECT COUNT(*) FROM {q_table}").fetchone()[0]
            except Exception:
                row_count = 0

            try:
                cur = connection.execute(f"SELECT * FROM {q_table} LIMIT 5")
                sample_rows = cur.fetchall()
                sample_cols = [desc[0] for desc in cur.description] if cur.description else []
                sample_data = [
                    {sample_cols[i]: _serialize_value(row[i]) for i in range(len(sample_cols))}
                    for row in sample_rows
                ]
            except Exception:
                sample_data = []

            schema[table_name] = {
                "row_count": int(row_count),
                "columns": [
                    {
                        "name": col_name,
                        "type": data_type,
                        "nullable": is_nullable == "YES",
                    }
                    for col_name, data_type, is_nullable in columns_result
                ],
                "sample_data": sample_data,
            }

        return schema

    def close_session(self, session_id: str) -> None:
        conn = self.active_sessions.pop(session_id, None)
        if conn is not None:
            try:
                conn.close()
            except Exception:
                pass
        self.schema_overrides.pop(session_id, None)
        self.uploaded_files.pop(session_id, None)

        session_dir = self.base_storage_path / session_id
        if session_dir.exists():
            shutil.rmtree(session_dir, ignore_errors=True)

    def cleanup_all_sessions(self) -> None:
        for session_id in list(self.active_sessions.keys()):
            self.close_session(session_id)
