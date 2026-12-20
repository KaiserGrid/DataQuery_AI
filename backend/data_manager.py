"""
Data Manager Module
Handles data ingestion, session management, SQL safety validation,
relationship detection, and database operations using materialized DuckDB tables.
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
from typing import Any, Dict, List, Optional, Tuple

import duckdb
import pandas as pd
from fastapi import HTTPException, UploadFile

logger = logging.getLogger(__name__)

# Allowed leading keywords for read-only analytical queries
_ALLOWED_START_KEYWORDS = {"SELECT", "WITH", "EXPLAIN", "DESCRIBE", "SHOW", "SUMMARIZE"}

# Keywords that mutate state, touch the filesystem, or attach external resources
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


def strip_sql_comments_and_strings(sql: str) -> str:
    """Remove SQL comments and single-quoted string literals for safe keyword inspection."""
    # Remove block comments /* ... */
    cleaned = re.sub(r"/\*.*?\*/", " ", sql, flags=re.DOTALL)
    # Remove line comments -- ...
    cleaned = re.sub(r"--[^\n]*", " ", cleaned)
    # Remove single-quoted string literals (handling escaped '')
    cleaned = re.sub(r"'(?:''|[^'])*'", " '' ", cleaned)
    return cleaned


def validate_readonly_sql(sql_query: str) -> str:
    """
    Validate that sql_query is a single read-only analytical statement.
    Returns the normalized SQL (without trailing semicolon) or raises ValueError.
    """
    if not sql_query or not sql_query.strip():
        raise ValueError("SQL query is empty.")

    normalized = sql_query.strip()
    # Allow a single trailing semicolon
    if normalized.endswith(";"):
        normalized = normalized[:-1].strip()

    sanitized = strip_sql_comments_and_strings(normalized)

    # Disallow multiple statements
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

    upper_tokens = {t.upper() for t in tokens}
    blocked = sorted(upper_tokens & _FORBIDDEN_KEYWORDS)
    # Allow `SHOW TABLES` / `SELECT ...` without false positives on `SET`?
    # Keep strict blocking for safety.
    if blocked:
        raise ValueError(
            f"Read-only mode: forbidden SQL keyword(s) detected: {', '.join(blocked)}."
        )

    return normalized


def _serialize_value(value: Any) -> Any:
    """Convert DuckDB / pandas values into strictly JSON-safe Python values."""
    if value is None:
        return None
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, str)):
        return value
    if isinstance(value, float):
        if math.isnan(value) or math.isinf(value):
            return None
        return value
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
    except Exception:
        pass
    return str(value)


def _quote_ident(name: str) -> str:
    """Safely double-quote a SQL identifier."""
    escaped = str(name).replace('"', '""')
    return f'"{escaped}"'


class DataManager:
    """Manages data sessions with isolated, materialized DuckDB instances."""

    def __init__(self, base_storage_path: str):
        self.base_storage_path = Path(base_storage_path)
        self.base_storage_path.mkdir(parents=True, exist_ok=True)
        self.active_sessions: Dict[str, duckdb.DuckDBPyConnection] = {}
        self.schema_overrides: Dict[str, Dict[str, Dict[str, Any]]] = {}
        logger.info("DataManager initialized with storage path: %s", base_storage_path)

    def _clean_identifier(self, raw_name: str, prefix: str, fallback: str) -> str:
        clean_name = str(raw_name).strip()
        clean_name = re.sub(r"[^a-zA-Z0-9_]", "_", clean_name).lower()
        clean_name = re.sub(r"_+", "_", clean_name).strip("_")
        if clean_name and clean_name[0].isdigit():
            clean_name = f"{prefix}_{clean_name}"
        return clean_name or fallback

    def _clean_column_name(self, column_name: str) -> str:
        return self._clean_identifier(column_name, "col", "unnamed_column")

    def _clean_table_name(self, table_name: str) -> str:
        return self._clean_identifier(table_name, "table", "unnamed_table")

    def _dedupe_columns(self, columns: List[Any]) -> List[str]:
        seen: Dict[str, int] = {}
        result: List[str] = []
        for col in columns:
            base = self._clean_column_name(col)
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
    ) -> str:
        """Persist a DataFrame as a real DuckDB BASE TABLE (not a transient view)."""
        df = df.copy()
        df.columns = self._dedupe_columns(list(df.columns))

        table_name = (
            desired_table_name
            if replace
            else self._unique_table_name(connection, desired_table_name)
        )
        staging = f"__staging_{uuid.uuid4().hex[:10]}"
        connection.register(staging, df)
        try:
            q_table = _quote_ident(table_name)
            q_staging = _quote_ident(staging)
            connection.execute(
                f"CREATE OR REPLACE TABLE {q_table} AS SELECT * FROM {q_staging}"
            )
        finally:
            try:
                connection.unregister(staging)
            except Exception:
                pass
        return table_name

    def create_session(self) -> str:
        """Create a new isolated session with its own DuckDB database file."""
        session_id = str(uuid.uuid4())
        session_dir = self.base_storage_path / session_id
        session_dir.mkdir(parents=True, exist_ok=True)

        db_path = session_dir / "data.duckdb"
        connection = duckdb.connect(str(db_path))

        self.active_sessions[session_id] = connection
        self.schema_overrides[session_id] = {}
        logger.info("Created session %s at %s", session_id, db_path)
        return session_id

    def get_connection(self, session_id: str) -> duckdb.DuckDBPyConnection:
        if session_id not in self.active_sessions:
            raise HTTPException(
                status_code=404, detail=f"Session {session_id} not found"
            )
        return self.active_sessions[session_id]

    def load_file_from_path(
        self, session_id: str, file_path: Path, original_filename: str, replace: bool = False
    ) -> Dict[str, Any]:
        """Load a CSV or Excel file from disk into materialized DuckDB tables."""
        connection = self.get_connection(session_id)
        file_extension = Path(original_filename).suffix.lower()
        tables_info: Dict[str, Any] = {}

        if file_extension == ".csv":
            df = pd.read_csv(file_path)
            desired = self._clean_table_name(Path(original_filename).stem)
            table_name = self._materialize_dataframe(
                connection, desired, df, replace=replace
            )
            df_cols = self._dedupe_columns(list(df.columns))
            tables_info[table_name] = {
                "rows": len(df),
                "columns": df_cols,
                "dtypes": {
                    df_cols[i]: str(dtype) for i, dtype in enumerate(df.dtypes.tolist())
                },
                "source_file": original_filename,
            }
        elif file_extension in {".xlsx", ".xls"}:
            excel_file = pd.ExcelFile(file_path)
            try:
                for sheet_name in excel_file.sheet_names:
                    df = pd.read_excel(excel_file, sheet_name=sheet_name)
                    if df.empty and len(df.columns) == 0:
                        continue
                    desired = self._clean_table_name(sheet_name)
                    table_name = self._materialize_dataframe(
                        connection, desired, df, replace=replace
                    )
                    df_cols = self._dedupe_columns(list(df.columns))
                    tables_info[table_name] = {
                        "rows": len(df),
                        "columns": df_cols,
                        "dtypes": {
                            df_cols[i]: str(dtype)
                            for i, dtype in enumerate(df.dtypes.tolist())
                        },
                        "source_file": f"{original_filename}::{sheet_name}",
                    }
            finally:
                excel_file.close()
        else:
            raise HTTPException(
                status_code=400, detail="Only CSV, XLSX, and XLS files are supported"
            )

        return tables_info

    async def load_file(
        self, session_id: str, file: UploadFile, replace: bool = False
    ) -> Dict[str, Any]:
        """Load an uploaded CSV or XLSX file into the session's DuckDB database."""
        self.get_connection(session_id)
        session_dir = self.base_storage_path / session_id
        file_extension = Path(file.filename or "upload.csv").suffix.lower()
        temp_file_path = session_dir / f"upload_{uuid.uuid4().hex[:8]}{file_extension}"

        try:
            content = await file.read()
            temp_file_path.write_bytes(content)
            return self.load_file_from_path(
                session_id, temp_file_path, file.filename or "upload.csv", replace=replace
            )
        except HTTPException:
            raise
        except Exception as e:
            logger.error("Failed to load file %s: %s", file.filename, e)
            raise HTTPException(status_code=500, detail=f"Failed to process file: {e}")
        finally:
            if temp_file_path.exists():
                temp_file_path.unlink()

    def execute_query_detailed(
        self, session_id: str, sql_query: str
    ) -> Tuple[List[Dict[str, Any]], List[str], float, str]:
        """Validate and execute a read-only SQL query, returning (rows, cols, ms, safe_sql)."""
        connection = self.get_connection(session_id)
        try:
            safe_sql = validate_readonly_sql(sql_query)
        except ValueError as e:
            raise HTTPException(status_code=400, detail=str(e))

        t0 = time.perf_counter()
        try:
            cursor = connection.execute(safe_sql)
            raw_rows = cursor.fetchall()
            columns = [desc[0] for desc in cursor.description] if cursor.description else []
            elapsed_ms = round((time.perf_counter() - t0) * 1000, 2)

            data = [
                {columns[i]: _serialize_value(row[i]) for i in range(len(columns))}
                for row in raw_rows
            ]
            return data, columns, elapsed_ms, safe_sql
        except HTTPException:
            raise
        except Exception as e:
            logger.error("Query failed: %s | Error: %s", safe_sql, e)
            raise HTTPException(status_code=400, detail=f"Query execution failed: {e}")

    def execute_query(self, session_id: str, sql_query: str) -> List[Dict[str, Any]]:
        data, _, _, _ = self.execute_query_detailed(session_id, sql_query)
        return data

    def explain_sql(self, session_id: str, sql_query: str) -> Tuple[bool, Optional[str]]:
        """Dry-run validate SQL against DuckDB using EXPLAIN."""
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
            raise HTTPException(status_code=404, detail=f"Table '{table_name}' not found")
        connection.execute(f"DROP TABLE {_quote_ident(table_name)}")
        overrides = self.schema_overrides.get(session_id, {})
        overrides.pop(table_name, None)

    def save_schema_overrides(
        self, session_id: str, overrides: Dict[str, Dict[str, Any]]
    ) -> None:
        self.get_connection(session_id)
        self.schema_overrides[session_id] = overrides

    def get_schema_overrides(self, session_id: str) -> Dict[str, Dict[str, Any]]:
        return self.schema_overrides.get(session_id, {})

    def detect_relationships(
        self, session_id: str, schema: Dict[str, Any]
    ) -> List[Dict[str, Any]]:
        """Detect likely join keys across multiple loaded tables."""
        tables = list(schema.keys())
        if len(tables) < 2:
            return []

        relationships: List[Dict[str, Any]] = []
        seen = set()

        for i in range(len(tables)):
            for j in range(i + 1, len(tables)):
                t1, t2 = tables[i], tables[j]
                cols1 = {c["name"]: c for c in schema[t1]["columns"]}
                cols2 = {c["name"]: c for c in schema[t2]["columns"]}

                # 1. Exact shared column names that look like keys/ids
                for col in set(cols1.keys()) & set(cols2.keys()):
                    low = col.lower()
                    if low == "id" or low.endswith("_id") or low.endswith("_key") or low.endswith("_code"):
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

                # 2. `<table>_id` -> `id` convention (e.g. orders.customer_id -> customers.id)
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
                                        "reason": f"Foreign key naming match ({t1}.{col1} → {t2}.id)",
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
                                        "reason": f"Foreign key naming match ({t2}.{col2} → {t1}.id)",
                                    }
                                )

        relationships.sort(key=lambda r: r["confidence"], reverse=True)
        return relationships

    def get_schema(self, session_id: str) -> Dict[str, Any]:
        """Get schema info, row counts, sample rows, and distinct hints for all tables."""
        connection = self.get_connection(session_id)

        try:
            tables_result = connection.execute(
                "SELECT table_name FROM information_schema.tables "
                "WHERE table_schema = 'main' AND table_type = 'BASE TABLE' "
                "ORDER BY table_name"
            ).fetchall()

            schema: Dict[str, Any] = {}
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
                    row_count = connection.execute(
                        f"SELECT COUNT(*) FROM {q_table}"
                    ).fetchone()[0]
                except Exception:
                    row_count = 0

                try:
                    sample_cursor = connection.execute(
                        f"SELECT * FROM {q_table} LIMIT 5"
                    )
                    sample_rows = sample_cursor.fetchall()
                    sample_cols = (
                        [desc[0] for desc in sample_cursor.description]
                        if sample_cursor.description
                        else []
                    )
                    sample_data = [
                        {sample_cols[i]: _serialize_value(row[i]) for i in range(len(sample_cols))}
                        for row in sample_rows
                    ]
                except Exception as sample_err:
                    logger.warning(
                        "Failed to read sample rows for %s: %s", table_name, sample_err
                    )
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
        except HTTPException:
            raise
        except Exception as e:
            logger.error("Failed to get schema for session %s: %s", session_id, e)
            raise HTTPException(status_code=500, detail=f"Failed to get schema: {e}")

    def close_session(self, session_id: str) -> None:
        if session_id in self.active_sessions:
            try:
                self.active_sessions[session_id].close()
            finally:
                del self.active_sessions[session_id]
        self.schema_overrides.pop(session_id, None)

        session_dir = self.base_storage_path / session_id
        if session_dir.exists():
            shutil.rmtree(session_dir, ignore_errors=True)
            logger.info("Session %s closed and cleaned up", session_id)

    def cleanup_all_sessions(self) -> None:
        for session_id in list(self.active_sessions.keys()):
            self.close_session(session_id)
        logger.info("All sessions cleaned up")
