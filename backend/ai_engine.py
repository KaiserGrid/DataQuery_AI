"""
AI Engine Module
Schema-aware, multi-table NL2SQL engine for DuckDB with pluggable local providers:
1. Ollama (optional local HTTP LLM at OLLAMA_BASE_URL, zero cloud)
2. Local T5 / Transformers seq2seq model (optional ML extra)
3. ONNX Runtime model detection hook
4. Upgraded deterministic DuckDB rule engine with JOIN support & value matching
"""

from __future__ import annotations

import logging
import os
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

import duckdb
import requests

logger = logging.getLogger(__name__)

_NUMERIC_TYPES = (
    "INT",
    "INTEGER",
    "BIGINT",
    "SMALLINT",
    "TINYINT",
    "UBIGINT",
    "UINTEGER",
    "DOUBLE",
    "FLOAT",
    "REAL",
    "DECIMAL",
    "NUMERIC",
    "HUGEINT",
)
_DATE_TYPES = ("DATE", "TIMESTAMP", "DATETIME", "TIME")
_STOPWORDS = {
    "the", "a", "an", "of", "in", "on", "for", "from", "to", "with", "and", "or",
    "is", "are", "was", "were", "show", "me", "all", "get", "list", "find",
    "display", "what", "which", "who", "how", "many", "give", "rows", "records",
    "table", "data", "by", "per", "grouped", "group", "sort", "order", "top",
    "bottom", "first", "last", "only", "that", "have", "has", "where",
}


@dataclass
class GenerationResult:
    sql: str
    provider: str
    explanation: str
    warnings: List[str]


def _quote_ident(name: str) -> str:
    return f'"{str(name).replace(chr(34), chr(34) * 2)}"'


def _extract_sql_from_text(text: str) -> str:
    """Extract clean SQL from LLM output that may include markdown fences."""
    fence = re.search(r"```(?:sql)?\s*(.*?)```", text, flags=re.DOTALL | re.IGNORECASE)
    if fence:
        return fence.group(1).strip().rstrip(";")
    # Fallback: take from first SELECT or WITH
    m = re.search(r"\b(WITH|SELECT)\b.*", text, flags=re.DOTALL | re.IGNORECASE)
    if m:
        candidate = m.group(0).strip()
        # Cut off at first semicolon
        return candidate.split(";")[0].strip()
    return text.strip().rstrip(";")


class AIEngine:
    """Schema-aware multi-table NL2SQL and schema inference engine."""

    def __init__(self):
        self.ollama_url = os.getenv("OLLAMA_BASE_URL", "http://127.0.0.1:11434").rstrip("/")
        self.ollama_model = os.getenv("OLLAMA_MODEL", "")
        self.ollama_available = False
        self.ollama_models: List[str] = []

        self.tokenizer = None
        self.model = None
        self.model_loaded = False
        self.t5_model_path: Optional[str] = None
        self.onnx_model_path: Optional[str] = None
        self.device = "cpu"

        self._detect_ollama()
        self._detect_onnx()
        self._init_optional_t5()

    def _detect_ollama(self) -> None:
        """Probe local Ollama daemon (short timeout so startup stays instant)."""
        try:
            resp = requests.get(f"{self.ollama_url}/api/tags", timeout=1.0)
            if resp.status_code == 200:
                models = [m.get("name", "") for m in resp.json().get("models", []) if m.get("name")]
                self.ollama_models = models
                if models:
                    self.ollama_available = True
                    if not self.ollama_model:
                        preferred = [
                            m for m in models
                            if any(k in m.lower() for k in ("sql", "coder", "qwen", "llama", "gemma", "mistral"))
                        ]
                        self.ollama_model = preferred[0] if preferred else models[0]
                    logger.info("Ollama detected with model: %s", self.ollama_model)
        except Exception:
            self.ollama_available = False

    def _detect_onnx(self) -> None:
        for base in ("./models", "../models"):
            p = Path(base)
            if p.exists():
                found = list(p.rglob("*.onnx"))
                if found:
                    self.onnx_model_path = str(found[0])
                    logger.info("ONNX model detected at %s", self.onnx_model_path)
                    return

    def _init_optional_t5(self) -> None:
        """Lazily load local T5 model only if both files and ML packages are installed."""
        candidate_paths = [
            "./models/t5_base_wikisql",
            "./models/t5_small_nl2sql",
            "../models/t5_base_wikisql",
            "../models/t5_small_nl2sql",
            "../local_t5_nl2sql",
        ]
        existing = [Path(p) for p in candidate_paths if Path(p).exists()]
        if not existing:
            logger.info("No local T5 model directories found; using Ollama/rules.")
            return

        try:
            import torch
            from transformers import T5ForConditionalGeneration, T5Tokenizer
        except ImportError:
            logger.info("Optional ML packages (torch/transformers) not installed.")
            return

        self.device = "cuda" if torch.cuda.is_available() else "cpu"
        for model_path in existing:
            try:
                self.tokenizer = T5Tokenizer.from_pretrained(str(model_path))
                self.model = T5ForConditionalGeneration.from_pretrained(str(model_path))
                self.model.to(self.device)
                self.model.eval()
                self.model_loaded = True
                self.t5_model_path = str(model_path)
                logger.info("Loaded local T5 model from %s (%s)", model_path, self.device)
                return
            except Exception as e:
                logger.warning("Failed loading T5 model from %s: %s", model_path, e)

    def get_status(self) -> Dict[str, Any]:
        active = "ollama" if self.ollama_available else ("t5" if self.model_loaded else "rules")
        return {
            "active_provider": active,
            "ollama": {
                "available": self.ollama_available,
                "url": self.ollama_url,
                "model": self.ollama_model or None,
                "models": self.ollama_models,
            },
            "t5": {
                "available": self.model_loaded,
                "path": self.t5_model_path,
                "device": self.device,
            },
            "onnx": {
                "detected": self.onnx_model_path is not None,
                "path": self.onnx_model_path,
            },
            "rules": {"available": True},
        }

    # ------------------------------------------------------------------
    # Schema inference & relationship enrichment
    # ------------------------------------------------------------------
    def infer_schema(
        self,
        connection: duckdb.DuckDBPyConnection,
        basic_schema: Dict[str, Any],
        relationships: Optional[List[Dict[str, Any]]] = None,
        overrides: Optional[Dict[str, Dict[str, Any]]] = None,
    ) -> Dict[str, Any]:
        """Enrich basic DuckDB schema with semantic types, descriptions, keys, and suggestions."""
        relationships = relationships or []
        overrides = overrides or {}
        enhanced_schema: Dict[str, Any] = {}

        for table_name, table_info in basic_schema.items():
            table_override = overrides.get(table_name, {})
            col_overrides = table_override.get("columns", {})
            table_rels = [
                r for r in relationships
                if r["left_table"] == table_name or r["right_table"] == table_name
            ]
            enhanced_cols = []
            for column in table_info["columns"]:
                cname = column["name"]
                ov = col_overrides.get(cname, {})
                inferred_type = self._infer_semantic_type(cname, column["type"], table_info.get("sample_data", []))
                enhanced_cols.append(
                    {
                        "name": cname,
                        "type": column["type"],
                        "nullable": column["nullable"],
                        "semantic_type": ov.get("semantic_type") or inferred_type,
                        "description": ov.get("description") or self._generate_column_description(cname),
                        "is_primary_key": self._is_likely_primary_key(cname),
                        "is_foreign_key": self._is_likely_foreign_key(cname),
                    }
                )

            enhanced_schema[table_name] = {
                "name": table_name,
                "row_count": table_info.get("row_count", 0),
                "columns": enhanced_cols,
                "sample_data": table_info.get("sample_data", []),
                "relationships": table_rels,
                "suggested_queries": self._generate_suggested_queries(
                    table_name, enhanced_cols, table_rels
                ),
            }

        return enhanced_schema

    def _infer_semantic_type(
        self, column_name: str, sql_type: str, sample_data: List[Dict[str, Any]]
    ) -> str:
        low = column_name.lower()
        t_up = (sql_type or "").upper()

        if any(dt in t_up for dt in _DATE_TYPES) or any(
            k in low for k in ("date", "time", "created", "updated", "timestamp", "year")
        ):
            return "datetime"
        if low in ("id", "pk") or low.endswith("_id") or low.endswith("_key") or low.endswith("_code"):
            return "identifier"
        if "email" in low or "mail" in low:
            return "email"
        if "phone" in low or "mobile" in low or low.endswith("_tel"):
            return "phone"
        if any(k in low for k in ("address", "street", "city", "country", "zip", "postal", "region")):
            return "address"
        if any(nt in t_up for nt in _NUMERIC_TYPES) or any(
            k in low for k in ("amount", "price", "cost", "salary", "revenue", "total", "qty", "quantity", "score", "age", "rate")
        ):
            return "numeric"
        if any(k in low for k in ("status", "type", "category", "department", "dept", "state", "class", "tier", "grade", "group")):
            return "categorical"
        if any(k in low for k in ("name", "title", "label", "description", "notes", "comment")):
            return "text"
        # Peek at sample values
        vals = [row.get(column_name) for row in sample_data if row.get(column_name) is not None]
        if vals and all(isinstance(v, bool) for v in vals):
            return "categorical"
        return "general"

    def _generate_column_description(self, column_name: str) -> str:
        parts = column_name.replace("_", " ").replace("-", " ").split()
        return " ".join(p.capitalize() for p in parts)

    def _is_likely_primary_key(self, column_name: str) -> bool:
        low = column_name.lower()
        return low in {"id", "pk", "primary_key"}

    def _is_likely_foreign_key(self, column_name: str) -> bool:
        low = column_name.lower()
        return low.endswith("_id") and low != "id"

    def _generate_suggested_queries(
        self,
        table_name: str,
        columns: List[Dict[str, Any]],
        relationships: List[Dict[str, Any]],
    ) -> List[str]:
        suggestions = [
            f"Show all rows from {table_name}",
            f"How many rows are in {table_name}?",
        ]
        num_cols = [c for c in columns if c["semantic_type"] == "numeric"]
        cat_cols = [c for c in columns if c["semantic_type"] == "categorical"]

        if num_cols:
            col_label = num_cols[0]["description"].lower()
            suggestions.append(f"What is the average {col_label} in {table_name}?")
            suggestions.append(f"Top 5 rows by {col_label} in {table_name}")
        if cat_cols:
            cat_label = cat_cols[0]["description"].lower()
            if num_cols:
                suggestions.append(
                    f"Total {num_cols[0]['description'].lower()} by {cat_label} in {table_name}"
                )
            else:
                suggestions.append(f"Count {table_name} grouped by {cat_label}")
        if relationships:
            rel = relationships[0]
            suggestions.append(
                f"Join {rel['left_table']} and {rel['right_table']} on {rel['left_column']}"
            )
        return suggestions[:6]

    # ------------------------------------------------------------------
    # Schema context builder (shared by Ollama, T5, and debugging)
    # ------------------------------------------------------------------
    def _prepare_schema_context(
        self, schema: Dict[str, Any], relationships: Optional[List[Dict[str, Any]]] = None
    ) -> str:
        lines: List[str] = []
        for table_name, table_info in schema.items():
            cols_desc = ", ".join(
                f"{col['name']} {col['type']}" for col in table_info.get("columns", [])
            )
            rc = table_info.get("row_count")
            rc_str = f" (~{rc} rows)" if rc is not None else ""
            lines.append(f"TABLE {table_name}{rc_str}: ({cols_desc})")
            samples = table_info.get("sample_data", [])[:2]
            if samples:
                lines.append(f"  SAMPLE: {samples}")
        if relationships:
            rel_lines = [
                f"{r['left_table']}.{r['left_column']} = {r['right_table']}.{r['right_column']}"
                for r in relationships[:6]
            ]
            lines.append("RELATIONSHIPS: " + "; ".join(rel_lines))
        return "\n".join(lines)

    # ------------------------------------------------------------------
    # Public NL2SQL entry point with DuckDB validation & retry
    # ------------------------------------------------------------------
    def generate_sql_detailed(
        self,
        schema: Dict[str, Any],
        natural_language_query: str,
        relationships: Optional[List[Dict[str, Any]]] = None,
        connection: Optional[duckdb.DuckDBPyConnection] = None,
        validator: Optional[Callable[[str], Tuple[bool, Optional[str]]]] = None,
    ) -> GenerationResult:
        if not schema:
            raise ValueError("No data loaded. Please upload a CSV or Excel file first.")

        relationships = relationships or []
        warnings: List[str] = []

        # 1. Try Ollama with schema-aware prompt + DuckDB validation retry
        if self.ollama_available:
            res = self._try_ollama_with_retry(
                schema, natural_language_query, relationships, validator
            )
            if res is not None:
                return res
            warnings.append("Local Ollama query failed validation; fell back to DuckDB rule engine.")

        # 2. Try local T5 seq2seq model WITH schema context
        if self.model_loaded:
            ai_sql = self._ai_nl2sql_t5(schema, natural_language_query, relationships)
            if ai_sql:
                if validator is None or validator(ai_sql)[0]:
                    return GenerationResult(
                        sql=ai_sql,
                        provider="t5",
                        explanation="Generated by local T5 model using full schema context.",
                        warnings=warnings,
                    )
                warnings.append("Local T5 SQL failed DuckDB validation; fell back to rule engine.")

        # 3. Upgraded deterministic schema-aware DuckDB rule engine
        rule_sql, explanation = self._rule_based_nl2sql(
            schema, natural_language_query, relationships, connection
        )
        if validator is not None:
            ok, err = validator(rule_sql)
            if not ok:
                warnings.append(f"Adjusted query after validation note: {err}")
                first_table = _quote_ident(next(iter(schema.keys())))
                rule_sql = f"SELECT * FROM {first_table} LIMIT 100"
                explanation = "Fell back to safe preview query."

        return GenerationResult(
            sql=rule_sql,
            provider="rules",
            explanation=explanation,
            warnings=warnings,
        )

    def generate_sql(
        self,
        schema: Dict[str, Any],
        natural_language_query: str,
        relationships: Optional[List[Dict[str, Any]]] = None,
    ) -> str:
        return self.generate_sql_detailed(schema, natural_language_query, relationships).sql

    # ------------------------------------------------------------------
    # Provider 1: Ollama (with 1-shot DuckDB self-repair retry)
    # ------------------------------------------------------------------
    def _try_ollama_with_retry(
        self,
        schema: Dict[str, Any],
        question: str,
        relationships: List[Dict[str, Any]],
        validator: Optional[Callable[[str], Tuple[bool, Optional[str]]]],
    ) -> Optional[GenerationResult]:
        schema_ctx = self._prepare_schema_context(schema, relationships)
        last_error: Optional[str] = None
        last_sql: Optional[str] = None

        for attempt in range(2):
            if attempt == 0:
                prompt = (
                    "You are a DuckDB SQL expert. Given the schema below, write a single read-only "
                    "DuckDB SQL SELECT query answering the question. Use double quotes around table "
                    "and column identifiers. Return ONLY the SQL query.\n\n"
                    f"SCHEMA:\n{schema_ctx}\n\n"
                    f"QUESTION: {question}\nSQL:"
                )
            else:
                prompt = (
                    "The previous DuckDB SQL query failed validation. Fix it and return ONLY a single "
                    "valid read-only DuckDB SQL SELECT query.\n\n"
                    f"SCHEMA:\n{schema_ctx}\n\n"
                    f"QUESTION: {question}\n"
                    f"PREVIOUS SQL: {last_sql}\n"
                    f"DUCKDB ERROR: {last_error}\nFIXED SQL:"
                )

            try:
                resp = requests.post(
                    f"{self.ollama_url}/api/generate",
                    json={
                        "model": self.ollama_model,
                        "prompt": prompt,
                        "stream": False,
                        "options": {"temperature": 0.0, "num_predict": 256},
                    },
                    timeout=30,
                )
                if resp.status_code != 200:
                    return None
                raw = resp.json().get("response", "")
                sql = _extract_sql_from_text(raw)
                if not sql:
                    return None
                if validator is None:
                    return GenerationResult(
                        sql=sql,
                        provider=f"ollama:{self.ollama_model}",
                        explanation=f"Generated by local Ollama ({self.ollama_model}).",
                        warnings=[],
                    )
                ok, err = validator(sql)
                if ok:
                    note = (
                        f"Generated by Ollama ({self.ollama_model}) and repaired on retry."
                        if attempt > 0
                        else f"Generated by local Ollama ({self.ollama_model})."
                    )
                    return GenerationResult(
                        sql=sql,
                        provider=f"ollama:{self.ollama_model}",
                        explanation=note,
                        warnings=[],
                    )
                last_sql, last_error = sql, err
            except Exception as e:
                logger.warning("Ollama generation error: %s", e)
                return None

        return None

    # ------------------------------------------------------------------
    # Provider 2: Local T5 (now WITH real schema context)
    # ------------------------------------------------------------------
    def _ai_nl2sql_t5(
        self,
        schema: Dict[str, Any],
        question: str,
        relationships: List[Dict[str, Any]],
    ) -> Optional[str]:
        if not self.model_loaded or self.tokenizer is None or self.model is None:
            return None
        try:
            import torch

            ctx = self._prepare_schema_context(schema, relationships)
            prompt = f"translate to DuckDB SQL: {question} | schema: {ctx}"
            inputs = self.tokenizer(
                prompt,
                return_tensors="pt",
                max_length=512,
                truncation=True,
                padding=True,
            ).to(self.device)
            with torch.no_grad():
                outputs = self.model.generate(
                    **inputs,
                    max_length=160,
                    num_beams=3,
                    early_stopping=True,
                    do_sample=False,
                )
            sql = _extract_sql_from_text(
                self.tokenizer.decode(outputs[0], skip_special_tokens=True)
            )
            if sql and "SELECT" in sql.upper():
                if "LIMIT" not in sql.upper() and "COUNT(" not in sql.upper():
                    sql += " LIMIT 100"
                return sql
        except Exception as e:
            logger.warning("T5 SQL generation failed: %s", e)
        return None

    # ------------------------------------------------------------------
    # Provider 3: Upgraded Schema-Aware Multi-Table DuckDB Rule Engine
    # ------------------------------------------------------------------
    def _select_target_table(
        self, schema: Dict[str, Any], query_lower: str
    ) -> str:
        """Pick the table whose name and columns best match the question."""
        best_table = next(iter(schema.keys()))
        best_score = -1
        q_tokens = set(re.findall(r"[a-z0-9_]+", query_lower)) - _STOPWORDS

        for tname, tinfo in schema.items():
            score = 0
            t_low = tname.lower()
            t_words = set(re.findall(r"[a-z0-9]+", t_low))
            if t_low in query_lower:
                score += 10
            score += 4 * len(q_tokens & t_words)
            for col in tinfo.get("columns", []):
                c_low = col["name"].lower()
                c_words = set(re.findall(r"[a-z0-9]+", c_low))
                if c_low in query_lower:
                    score += 5
                else:
                    score += 2 * len(q_tokens & c_words)
            if score > best_score:
                best_score = score
                best_table = tname
        return best_table

    def _find_join_request(
        self,
        schema: Dict[str, Any],
        query_lower: str,
        relationships: List[Dict[str, Any]],
    ) -> Optional[Dict[str, Any]]:
        if len(schema) < 2 or not relationships:
            return None
        mentioned_tables = [
            t for t in schema.keys()
            if t.lower() in query_lower or t.lower().rstrip("s") in query_lower
        ]
        wants_join = "join" in query_lower or "combine" in query_lower or "across" in query_lower
        if len(mentioned_tables) >= 2 or wants_join:
            for rel in relationships:
                if (
                    rel["left_table"] in mentioned_tables
                    and rel["right_table"] in mentioned_tables
                ):
                    return rel
            if wants_join:
                return relationships[0]
        return None

    def _is_numeric_col(self, col: Dict[str, Any]) -> bool:
        return any(nt in (col.get("type") or "").upper() for nt in _NUMERIC_TYPES)

    def _is_date_col(self, col: Dict[str, Any]) -> bool:
        t_up = (col.get("type") or "").upper()
        n_low = col["name"].lower()
        return any(dt in t_up for dt in _DATE_TYPES) or "date" in n_low or "time" in n_low

    def _is_text_col(self, col: Dict[str, Any]) -> bool:
        t_up = (col.get("type") or "").upper()
        return any(k in t_up for k in ("CHAR", "TEXT", "STRING"))

    def _match_columns(self, table_info: Dict[str, Any], query_lower: str) -> List[Dict[str, Any]]:
        q_tokens = set(re.findall(r"[a-z0-9]+", query_lower)) - _STOPWORDS
        scored: List[Tuple[int, Dict[str, Any]]] = []
        for col in table_info.get("columns", []):
            name = col["name"]
            low = name.lower()
            spaced = low.replace("_", " ")
            score = 0
            if spaced in query_lower or low in query_lower:
                score += 10
            c_tokens = set(re.findall(r"[a-z0-9]+", low))
            score += 3 * len(q_tokens & c_tokens)
            # Semantic synonyms
            if any(w in q_tokens for w in ("pay", "paid", "compensation", "wage", "income")) and "salary" in low:
                score += 4
            if any(w in q_tokens for w in ("cost", "spend", "spent", "price", "revenue", "sales", "amount")) and any(
                k in low for k in ("cost", "price", "revenue", "sales", "amount", "total")
            ):
                score += 3
            if score > 0:
                scored.append((score, col))
        scored.sort(key=lambda pair: pair[0], reverse=True)
        return [col for _, col in scored]

    def _extract_where_clauses(
        self,
        table_name: str,
        table_info: Dict[str, Any],
        query: str,
        connection: Optional[duckdb.DuckDBPyConnection],
    ) -> List[str]:
        clauses: List[str] = []
        q_low = query.lower()
        cols = table_info.get("columns", [])

        # 1. Numeric comparisons: e.g. "salary > 50000", "age >= 30", "above 1000"
        comp_patterns = [
            (r"([a-z_][a-z0-9_]*)\s*(>=|<=|!=|>|<|=)\s*(-?\d+(?:\.\d+)?)", None),
            (r"(?:greater than|more than|above|over|exceeds?)\s*(-?\d+(?:\.\d+)?)", ">"),
            (r"(?:less than|fewer than|below|under)\s*(-?\d+(?:\.\d+)?)", "<"),
            (r"(?:at least)\s*(-?\d+(?:\.\d+)?)", ">="),
            (r"(?:at most)\s*(-?\d+(?:\.\d+)?)", "<="),
        ]
        m = re.search(comp_patterns[0][0], q_low)
        if m:
            raw_col, op, val = m.group(1), m.group(2), m.group(3)
            matched = next((c for c in cols if raw_col in c["name"].lower() and self._is_numeric_col(c)), None)
            if matched:
                clauses.append(f"{_quote_ident(matched['name'])} {op} {val}")
        else:
            num_cols = [c for c in self._match_columns(table_info, q_low) if self._is_numeric_col(c)]
            if not num_cols:
                num_cols = [c for c in cols if self._is_numeric_col(c)]
            for pat, op in comp_patterns[1:]:
                m2 = re.search(pat, q_low)
                if m2 and num_cols:
                    val = m2.group(1)
                    clauses.append(f"{_quote_ident(num_cols[0]['name'])} {op} {val}")
                    break

        # 2. Between X and Y
        bm = re.search(r"between\s+(-?\d+(?:\.\d+)?)\s+and\s+(-?\d+(?:\.\d+)?)", q_low)
        if bm:
            num_cols = [c for c in self._match_columns(table_info, q_low) if self._is_numeric_col(c)]
            if num_cols:
                clauses.append(
                    f"{_quote_ident(num_cols[0]['name'])} BETWEEN {bm.group(1)} AND {bm.group(2)}"
                )

        # 3. Date / Year filters: "after 2021", "before 2024", "in 2023"
        date_cols = [c for c in cols if self._is_date_col(c)]
        if date_cols:
            dc = _quote_ident(date_cols[0]["name"])
            if ym := re.search(r"\b(after|since)\s+(\d{4})\b", q_low):
                clauses.append(f"TRY_CAST({dc} AS DATE) >= DATE '{ym.group(2)}-01-01'")
            elif ym := re.search(r"\bbefore\s+(\d{4})\b", q_low):
                clauses.append(f"TRY_CAST({dc} AS DATE) < DATE '{ym.group(1)}-01-01'")
            elif ym := re.search(r"\bin\s+(20\d{2}|19\d{2})\b", q_low):
                clauses.append(f"YEAR(TRY_CAST({dc} AS DATE)) = {ym.group(1)}")

        # 4. Data-grounded categorical value matching (no hardcoded values!)
        if connection is not None and not clauses:
            q_table = _quote_ident(table_name)
            text_cols = [c for c in cols if self._is_text_col(c)]
            for col in text_cols[:6]:
                cname = col["name"]
                qc = _quote_ident(cname)
                try:
                    rows = connection.execute(
                        f"SELECT DISTINCT {qc} FROM {q_table} "
                        f"WHERE {qc} IS NOT NULL LIMIT 30"
                    ).fetchall()
                except Exception:
                    continue
                for (val,) in rows:
                    sval = str(val).strip()
                    if len(sval) < 2 or len(sval) > 40:
                        continue
                    # Match whole word/phrase inside user's question
                    if re.search(rf"\b{re.escape(sval.lower())}\b", q_low):
                        safe_val = sval.replace("'", "''")
                        clauses.append(f"LOWER({qc}) = LOWER('{safe_val}')")
                        break
                if clauses:
                    break

        return clauses

    def _rule_based_nl2sql(
        self,
        schema: Dict[str, Any],
        query: str,
        relationships: List[Dict[str, Any]],
        connection: Optional[duckdb.DuckDBPyConnection],
    ) -> Tuple[str, str]:
        q_low = query.lower().strip()

        # Multi-table JOIN check
        rel = self._find_join_request(schema, q_low, relationships)
        if rel:
            lt, lc = rel["left_table"], rel["left_column"]
            rt, rc = rel["right_table"], rel["right_column"]
            if any(k in q_low for k in ("count", "how many")):
                sql = (
                    f"SELECT COUNT(*) AS row_count FROM {_quote_ident(lt)} AS l "
                    f"INNER JOIN {_quote_ident(rt)} AS r "
                    f"ON l.{_quote_ident(lc)} = r.{_quote_ident(rc)}"
                )
                return sql, f"Joined {lt} and {rt} on {lc} = {rc} and counted matches."
            sql = (
                f"SELECT * FROM {_quote_ident(lt)} AS l "
                f"INNER JOIN {_quote_ident(rt)} AS r "
                f"ON l.{_quote_ident(lc)} = r.{_quote_ident(rc)} LIMIT 100"
            )
            return sql, f"Joined {lt} and {rt} on {lc} = {rc}."

        table_name = self._select_target_table(schema, q_low)
        tinfo = schema[table_name]
        q_table = _quote_ident(table_name)
        cols = tinfo.get("columns", [])
        matched = self._match_columns(tinfo, q_low)
        numeric_matched = [c for c in matched if self._is_numeric_col(c)]
        all_numeric = [c for c in cols if self._is_numeric_col(c)]
        cat_matched = [c for c in matched if not self._is_numeric_col(c) and not self._is_date_col(c)]
        all_cat = [c for c in cols if self._is_text_col(c)]

        where_clauses = self._extract_where_clauses(table_name, tinfo, query, connection)
        where_sql = f" WHERE {' AND '.join(where_clauses)}" if where_clauses else ""

        # Check aggregation intent
        agg_fn = None
        agg_label = None
        if any(w in q_low for w in ("average", "avg", "mean")):
            agg_fn, agg_label = "AVG", "avg"
        elif any(w in q_low for w in ("median",)):
            agg_fn, agg_label = "MEDIAN", "median"
        elif any(w in q_low for w in ("sum", "total")):
            agg_fn, agg_label = "SUM", "total"
        elif any(w in q_low for w in ("count", "how many", "number of")):
            agg_fn, agg_label = "COUNT", "count"

        # Group-by detection: "by <col>", "per <col>", "grouped by <col>"
        group_col = None
        gm = re.search(r"\b(?:grouped by|group by|by|per)\s+([a-z0-9_ ]+)", q_low)
        if gm:
            after_by = gm.group(1).strip()
            group_candidates = self._match_columns(tinfo, after_by)
            if group_candidates:
                group_col = group_candidates[0]

        # DISTINCT / unique list
        if any(w in q_low for w in ("distinct", "unique")) and matched:
            mc = _quote_ident(matched[0]["name"])
            return (
                f"SELECT DISTINCT {mc} FROM {q_table}{where_sql} ORDER BY {mc} LIMIT 100",
                f"Listed distinct values of {matched[0]['name']} from {table_name}.",
            )

        # Top / Bottom N
        tm = re.search(r"\b(top|bottom|highest|lowest|largest|smallest)\s*(\d+)?\b", q_low)
        if tm and not agg_fn:
            keyword = tm.group(1)
            limit_n = int(tm.group(2)) if tm.group(2) else (1 if keyword in ("highest", "lowest", "largest", "smallest") else 5)
            limit_n = max(1, min(limit_n, 100))
            direction = "ASC" if keyword in ("bottom", "lowest", "smallest") else "DESC"
            target_num = numeric_matched[0] if numeric_matched else (all_numeric[0] if all_numeric else None)
            if target_num:
                qn = _quote_ident(target_num["name"])
                return (
                    f"SELECT * FROM {q_table}{where_sql} ORDER BY {qn} {direction} LIMIT {limit_n}",
                    f"Returned {keyword} {limit_n} rows ordered by {target_num['name']} ({direction}).",
                )

        # Grouped aggregation
        if agg_fn and (group_col or "group by" in q_low or "grouped by" in q_low):
            gcol = group_col or (cat_matched[0] if cat_matched else (all_cat[0] if all_cat else None))
            if gcol:
                qg = _quote_ident(gcol["name"])
                if agg_fn == "COUNT":
                    return (
                        f"SELECT {qg}, COUNT(*) AS row_count FROM {q_table}{where_sql} "
                        f"GROUP BY {qg} ORDER BY row_count DESC LIMIT 100",
                        f"Counted rows in {table_name} grouped by {gcol['name']}.",
                    )
                target_num = numeric_matched[0] if numeric_matched else (all_numeric[0] if all_numeric else None)
                if target_num:
                    qn = _quote_ident(target_num["name"])
                    alias = f"{agg_label}_{target_num['name']}"
                    return (
                        f"SELECT {qg}, ROUND({agg_fn}({qn}), 2) AS {_quote_ident(alias)} "
                        f"FROM {q_table}{where_sql} GROUP BY {qg} ORDER BY {_quote_ident(alias)} DESC LIMIT 100",
                        f"Calculated {agg_fn}({target_num['name']}) grouped by {gcol['name']}.",
                    )

        # Scalar aggregations
        if agg_fn == "COUNT":
            return (
                f"SELECT COUNT(*) AS row_count FROM {q_table}{where_sql}",
                f"Counted matching rows in {table_name}.",
            )
        if agg_fn in ("AVG", "SUM", "MEDIAN"):
            target_num = numeric_matched[0] if numeric_matched else (all_numeric[0] if all_numeric else None)
            if target_num:
                qn = _quote_ident(target_num["name"])
                alias = f"{agg_label}_{target_num['name']}"
                return (
                    f"SELECT ROUND({agg_fn}({qn}), 2) AS {_quote_ident(alias)} FROM {q_table}{where_sql}",
                    f"Computed {agg_fn}({target_num['name']}) on {table_name}.",
                )

        # Min / Max scalar vs row
        if any(w in q_low for w in ("maximum", "max", "minimum", "min")):
            is_min = any(w in q_low for w in ("minimum", "min"))
            fn = "MIN" if is_min else "MAX"
            target_num = numeric_matched[0] if numeric_matched else (all_numeric[0] if all_numeric else None)
            if target_num:
                qn = _quote_ident(target_num["name"])
                return (
                    f"SELECT {fn}({qn}) AS {_quote_ident(fn.lower() + '_' + target_num['name'])} FROM {q_table}{where_sql}",
                    f"Computed {fn}({target_num['name']}) on {table_name}.",
                )

        # Explicit column projection (if specific columns were requested without wildcard words)
        if matched and not where_clauses and not any(w in q_low for w in ("show all", "all rows", "everything", "preview")):
            proj = ", ".join(_quote_ident(c["name"]) for c in matched[:6])
            return (
                f"SELECT {proj} FROM {q_table} LIMIT 100",
                f"Selected matching column(s) from {table_name}.",
            )

        # Filtered preview or default table preview
        if where_clauses:
            return (
                f"SELECT * FROM {q_table}{where_sql} LIMIT 100",
                f"Filtered {table_name} using detected condition(s).",
            )
        return (
            f"SELECT * FROM {q_table} LIMIT 100",
            f"Previewed first 100 rows from {table_name}.",
        )
