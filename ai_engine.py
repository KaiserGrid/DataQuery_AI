"""
AI Engine Module — Universal Provider Architecture (Zero Hardcoded ML Models)

Supports configuring any local or remote AI endpoint dynamically:
- rules: Built-in zero-dependency DuckDB NL2SQL engine (always available offline)
- ollama: Ollama daemon (default http://127.0.0.1:11434)
- llamacpp: llama.cpp server (OpenAI-compatible http://127.0.0.1:8080/v1)
- vllm: vLLM server (OpenAI-compatible http://127.0.0.1:8001/v1)
- openai_compatible: Any OpenAI-compatible API (LM Studio, LocalAI, Groq, OpenRouter, OpenAI, etc.)

All LLM providers use a schema-aware DuckDB prompt + 1-shot EXPLAIN validation & self-repair loop.
"""

from __future__ import annotations

import json
import logging
import os
import re
import time
from collections.abc import Callable
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

import duckdb
import requests

logger = logging.getLogger(__name__)

PROVIDER_PRESETS: dict[str, dict[str, Any]] = {
    "rules": {
        "label": "Built-in Rules",
        "description": "Zero-dependency local DuckDB rule engine (always air-gapped).",
        "default_base_url": "",
        "needs_model": False,
        "api_style": "rules",
    },
    "ollama": {
        "label": "Ollama",
        "description": "Local Ollama daemon (/api/tags & /api/generate).",
        "default_base_url": "http://127.0.0.1:11434",
        "needs_model": True,
        "api_style": "ollama",
    },
    "llamacpp": {
        "label": "llama.cpp",
        "description": "llama-server OpenAI-compatible endpoint (/v1/chat/completions).",
        "default_base_url": "http://127.0.0.1:8080/v1",
        "needs_model": True,
        "api_style": "openai",
    },
    "vllm": {
        "label": "vLLM",
        "description": "vLLM OpenAI-compatible inference server (/v1/chat/completions).",
        "default_base_url": "http://127.0.0.1:8001/v1",
        "needs_model": True,
        "api_style": "openai",
    },
    "openai_compatible": {
        "label": "Custom OpenAI-Compatible",
        "description": "LM Studio, LocalAI, OpenRouter, Groq, Together, OpenAI, etc.",
        "default_base_url": "http://127.0.0.1:1234/v1",
        "needs_model": True,
        "api_style": "openai",
    },
}

_NUMERIC_TYPES = (
    "INT", "INTEGER", "BIGINT", "SMALLINT", "TINYINT",
    "UBIGINT", "UINTEGER", "DOUBLE", "FLOAT", "REAL",
    "DECIMAL", "NUMERIC", "HUGEINT",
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
class ProviderConfig:
    provider: str = "rules"
    base_url: str = ""
    model: str = ""
    api_key: str = ""
    temperature: float = 0.0
    timeout_s: int = 45

    def to_public_dict(self) -> dict[str, Any]:
        """Never expose raw API keys over HTTP."""
        masked = ""
        if self.api_key:
            tail = self.api_key[-4:] if len(self.api_key) >= 4 else ""
            masked = f"••••{tail}"
        return {
            "provider": self.provider,
            "base_url": self.base_url,
            "model": self.model,
            "has_api_key": bool(self.api_key),
            "api_key_masked": masked,
            "temperature": self.temperature,
            "timeout_s": self.timeout_s,
        }


@dataclass
class GenerationResult:
    sql: str
    provider: str
    explanation: str
    warnings: list[str]


def _quote_ident(name: str) -> str:
    return f'"{str(name).replace(chr(34), chr(34) * 2)}"'


def _extract_sql_from_text(text: str) -> str:
    """Extract clean SQL from LLM output that may contain markdown code fences."""
    fence = re.search(r"```(?:sql)?\s*(.*?)```", text, flags=re.DOTALL | re.IGNORECASE)
    if fence:
        return fence.group(1).strip().rstrip(";")
    match = re.search(r"\b(WITH|SELECT)\b.*", text, flags=re.DOTALL | re.IGNORECASE)
    if match:
        return match.group(0).strip().split(";")[0].strip()
    return text.strip().rstrip(";")


def _normalize_openai_v1_url(base_url: str) -> str:
    url = base_url.strip().rstrip("/")
    if not url:
        return ""
    if not url.endswith("/v1") and "/v1/" not in url:
        # Leave custom versioned paths alone (e.g. /api/v1)
        if not re.search(r"/v\d+$", url):
            url = f"{url}/v1"
    return url


def _auth_headers(api_key: str) -> dict[str, str]:
    headers = {"Content-Type": "application/json"}
    if api_key and api_key.strip():
        headers["Authorization"] = f"Bearer {api_key.strip()}"
    return headers


class AIEngine:
    """Universal configurable NL2SQL engine with DuckDB validation & retry."""

    def __init__(self, config_path: str | Path = "config/provider.json"):
        self.config_path = Path(config_path)
        self.config = self._load_config()

    def _load_config(self) -> ProviderConfig:
        # 1. Load persisted local config if present
        if self.config_path.exists():
            try:
                raw = json.loads(self.config_path.read_text(encoding="utf-8"))
                provider = str(raw.get("provider", "rules")).lower()
                if provider not in PROVIDER_PRESETS:
                    provider = "rules"
                return ProviderConfig(
                    provider=provider,
                    base_url=str(raw.get("base_url", "")),
                    model=str(raw.get("model", "")),
                    api_key=str(raw.get("api_key", "")),
                    temperature=float(raw.get("temperature", 0.0)),
                    timeout_s=int(raw.get("timeout_s", 45)),
                )
            except Exception as exc:
                logger.warning("Failed to load provider config: %s", exc)

        # 2. Environment variable defaults (optional convenience)
        env_provider = os.getenv("DATAQUERY_PROVIDER", "").strip().lower()
        if env_provider in PROVIDER_PRESETS:
            return ProviderConfig(
                provider=env_provider,
                base_url=os.getenv(
                    "DATAQUERY_BASE_URL",
                    PROVIDER_PRESETS[env_provider]["default_base_url"],
                ),
                model=os.getenv("DATAQUERY_MODEL", ""),
                api_key=os.getenv("DATAQUERY_API_KEY", ""),
            )

        return ProviderConfig(provider="rules")

    def save_config(self, updates: dict[str, Any]) -> ProviderConfig:
        provider = str(updates.get("provider", self.config.provider)).strip().lower()
        if provider not in PROVIDER_PRESETS:
            raise ValueError(
                f"Unsupported provider '{provider}'. Choose from: {', '.join(PROVIDER_PRESETS)}"
            )

        base_url = str(
            updates.get("base_url", PROVIDER_PRESETS[provider]["default_base_url"])
        ).strip().rstrip("/")
        model = str(updates.get("model", "")).strip()

        # Keep existing API key if UI leaves the field untouched / blank unless explicitly cleared
        clear_key = bool(updates.get("clear_api_key", False))
        incoming_key = updates.get("api_key")
        if clear_key:
            api_key = ""
        elif incoming_key is not None and str(incoming_key).strip() != "":
            api_key = str(incoming_key).strip()
        elif provider == self.config.provider and base_url == self.config.base_url:
            api_key = self.config.api_key
        else:
            api_key = ""

        try:
            temperature = max(0.0, min(1.5, float(updates.get("temperature", 0.0))))
        except (TypeError, ValueError):
            temperature = 0.0
        try:
            timeout_s = max(5, min(180, int(updates.get("timeout_s", 45))))
        except (TypeError, ValueError):
            timeout_s = 45

        self.config = ProviderConfig(
            provider=provider,
            base_url=base_url,
            model=model,
            api_key=api_key,
            temperature=temperature,
            timeout_s=timeout_s,
        )

        self.config_path.parent.mkdir(parents=True, exist_ok=True)
        self.config_path.write_text(
            json.dumps(asdict(self.config), indent=2), encoding="utf-8"
        )
        return self.config

    def get_status(self) -> dict[str, Any]:
        preset = PROVIDER_PRESETS.get(self.config.provider, PROVIDER_PRESETS["rules"])
        active_label = (
            f"{self.config.provider}:{self.config.model}"
            if self.config.provider != "rules" and self.config.model
            else self.config.provider
        )
        return {
            "active_provider": active_label,
            "config": self.config.to_public_dict(),
            "preset_label": preset["label"],
            "presets": PROVIDER_PRESETS,
        }

    # ------------------------------------------------------------------
    # Provider discovery & connectivity check (live from Settings UI)
    # ------------------------------------------------------------------
    def list_models(
        self,
        provider: str,
        base_url: str,
        api_key: str = "",
        timeout_s: int = 8,
    ) -> list[str]:
        provider = (provider or "rules").strip().lower()
        if provider == "rules":
            return []
        if not base_url:
            raise ValueError("Base URL is required to list models.")

        key = api_key.strip() or (
            self.config.api_key
            if provider == self.config.provider and base_url.rstrip("/") == self.config.base_url
            else ""
        )
        headers = _auth_headers(key)
        clean_url = base_url.strip().rstrip("/")

        if provider == "ollama":
            resp = requests.get(f"{clean_url}/api/tags", headers=headers, timeout=timeout_s)
            resp.raise_for_status()
            data = resp.json()
            return sorted(
                m["name"] for m in data.get("models", []) if isinstance(m, dict) and m.get("name")
            )

        v1_url = _normalize_openai_v1_url(clean_url)
        resp = requests.get(f"{v1_url}/models", headers=headers, timeout=timeout_s)
        resp.raise_for_status()
        data = resp.json()
        models = data.get("data", [])
        return sorted(
            m["id"] for m in models if isinstance(m, dict) and m.get("id")
        )

    def test_connection(
        self,
        provider: str,
        base_url: str,
        model: str = "",
        api_key: str = "",
    ) -> dict[str, Any]:
        provider = (provider or "rules").strip().lower()
        if provider == "rules":
            return {
                "ok": True,
                "provider": "rules",
                "latency_ms": 0.0,
                "models": [],
                "message": "Built-in DuckDB rule engine is ready (100% offline).",
            }

        t0 = time.perf_counter()
        try:
            models = self.list_models(provider, base_url, api_key=api_key, timeout_s=8)
            latency_ms = round((time.perf_counter() - t0) * 1000, 1)
            msg = f"Connected to {PROVIDER_PRESETS[provider]['label']} ({len(models)} model(s) found)."
            if model and models and model not in models:
                msg += f" Note: '{model}' was not listed in /models."
            return {
                "ok": True,
                "provider": provider,
                "latency_ms": latency_ms,
                "models": models,
                "message": msg,
            }
        except Exception as exc:
            latency_ms = round((time.perf_counter() - t0) * 1000, 1)
            return {
                "ok": False,
                "provider": provider,
                "latency_ms": latency_ms,
                "models": [],
                "message": f"Connection failed: {exc}",
            }

    # ------------------------------------------------------------------
    # Schema inference & relationship enrichment
    # ------------------------------------------------------------------
    def infer_schema(
        self,
        basic_schema: dict[str, Any],
        relationships: list[dict[str, Any]] | None = None,
        overrides: dict[str, dict[str, Any]] | None = None,
    ) -> dict[str, Any]:
        relationships = relationships or []
        overrides = overrides or {}
        enhanced_schema: dict[str, Any] = {}

        for table_name, table_info in basic_schema.items():
            col_overrides = overrides.get(table_name, {}).get("columns", {})
            table_rels = [
                r for r in relationships
                if r["left_table"] == table_name or r["right_table"] == table_name
            ]
            enhanced_cols = []
            for column in table_info["columns"]:
                cname = column["name"]
                ov = col_overrides.get(cname, {})
                inferred = self._infer_semantic_type(
                    cname, column["type"], table_info.get("sample_data", [])
                )
                enhanced_cols.append(
                    {
                        "name": cname,
                        "type": column["type"],
                        "nullable": column["nullable"],
                        "semantic_type": ov.get("semantic_type") or inferred,
                        "description": ov.get("description") or self._generate_description(cname),
                        "is_primary_key": cname.lower() in {"id", "pk", "primary_key"},
                        "is_foreign_key": cname.lower().endswith("_id") and cname.lower() != "id",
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
        self, column_name: str, sql_type: str, sample_data: list[dict[str, Any]]
    ) -> str:
        low = column_name.lower()
        t_up = (sql_type or "").upper()
        if any(dt in t_up for dt in _DATE_TYPES) or any(
            k in low for k in ("date", "time", "created", "updated", "timestamp", "year")
        ):
            return "datetime"
        if low in {"id", "pk"} or low.endswith("_id") or low.endswith("_key") or low.endswith("_code"):
            return "identifier"
        if "email" in low or "mail" in low:
            return "email"
        if "phone" in low or "mobile" in low or low.endswith("_tel"):
            return "phone"
        if any(k in low for k in ("address", "street", "city", "country", "zip", "postal", "region")):
            return "address"
        if any(nt in t_up for nt in _NUMERIC_TYPES) or any(
            k in low for k in ("amount", "price", "cost", "salary", "revenue", "total", "qty", "quantity", "score", "age", "rate", "confidence")
        ):
            return "numeric"
        if any(k in low for k in ("status", "type", "category", "department", "dept", "state", "class", "tier", "grade", "group")):
            return "categorical"
        if any(k in low for k in ("name", "title", "label", "description", "notes", "comment", "message")):
            return "text"
        vals = [row.get(column_name) for row in sample_data if row.get(column_name) is not None]
        if vals and all(isinstance(v, bool) for v in vals):
            return "categorical"
        return "general"

    def _generate_description(self, column_name: str) -> str:
        return " ".join(p.capitalize() for p in re.split(r"[_-]+", column_name) if p)

    def _generate_suggested_queries(
        self,
        table_name: str,
        columns: list[dict[str, Any]],
        relationships: list[dict[str, Any]],
    ) -> list[str]:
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

    def _prepare_schema_context(
        self, schema: dict[str, Any], relationships: list[dict[str, Any]] | None = None
    ) -> str:
        lines: list[str] = []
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
                for r in relationships[:8]
            ]
            lines.append("RELATIONSHIPS: " + "; ".join(rel_lines))
        return "\n".join(lines)

    # ------------------------------------------------------------------
    # NL2SQL Entry Point (Configured Provider + EXPLAIN Retry + Rules Fallback)
    # ------------------------------------------------------------------
    def generate_sql_detailed(
        self,
        schema: dict[str, Any],
        natural_language_query: str,
        relationships: list[dict[str, Any]] | None = None,
        connection: duckdb.DuckDBPyConnection | None = None,
        validator: Callable[[str], tuple[bool, str | None]] | None = None,
    ) -> GenerationResult:
        if not schema:
            raise ValueError("No data loaded. Please upload a CSV or Excel file first.")

        relationships = relationships or []
        warnings: list[str] = []

        if self.config.provider != "rules" and self.config.base_url and self.config.model:
            llm_res = self._try_llm_with_retry(
                schema, natural_language_query, relationships, validator
            )
            if llm_res is not None:
                return llm_res
            warnings.append(
                f"Provider '{self.config.provider}' ({self.config.model}) failed or returned invalid SQL; fell back to built-in DuckDB rules."
            )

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

    def _call_provider(self, prompt: str) -> str:
        cfg = self.config
        headers = _auth_headers(cfg.api_key)

        if cfg.provider == "ollama":
            url = f"{cfg.base_url.rstrip('/')}/api/generate"
            resp = requests.post(
                url,
                headers=headers,
                json={
                    "model": cfg.model,
                    "prompt": prompt,
                    "stream": False,
                    "options": {"temperature": cfg.temperature, "num_predict": 320},
                },
                timeout=cfg.timeout_s,
            )
            resp.raise_for_status()
            return str(resp.json().get("response", ""))

        # llama.cpp, vLLM, and any OpenAI-compatible server
        v1_url = _normalize_openai_v1_url(cfg.base_url)
        url = f"{v1_url}/chat/completions"
        resp = requests.post(
            url,
            headers=headers,
            json={
                "model": cfg.model,
                "messages": [
                    {
                        "role": "system",
                        "content": (
                            "You are a DuckDB SQL expert. Output ONLY a single valid read-only "
                            "DuckDB SELECT/WITH query with double-quoted identifiers. No explanation."
                        ),
                    },
                    {"role": "user", "content": prompt},
                ],
                "temperature": cfg.temperature,
                "max_tokens": 320,
            },
            timeout=cfg.timeout_s,
        )
        resp.raise_for_status()
        choices = resp.json().get("choices", [])
        if not choices:
            return ""
        return str(choices[0].get("message", {}).get("content", ""))

    def _try_llm_with_retry(
        self,
        schema: dict[str, Any],
        question: str,
        relationships: list[dict[str, Any]],
        validator: Callable[[str], tuple[bool, str | None]] | None,
    ) -> GenerationResult | None:
        schema_ctx = self._prepare_schema_context(schema, relationships)
        last_sql: str | None = None
        last_error: str | None = None
        provider_tag = f"{self.config.provider}:{self.config.model}"

        for attempt in range(2):
            if attempt == 0:
                prompt = (
                    "Given this DuckDB schema, write a single read-only DuckDB SELECT query "
                    "answering the question. Double-quote all table and column names. "
                    "Return ONLY the SQL query.\n\n"
                    f"SCHEMA:\n{schema_ctx}\n\n"
                    f"QUESTION: {question}\nSQL:"
                )
            else:
                prompt = (
                    "The previous DuckDB SQL query failed validation. Fix it and return ONLY a "
                    "single valid read-only DuckDB SELECT query.\n\n"
                    f"SCHEMA:\n{schema_ctx}\n\n"
                    f"QUESTION: {question}\n"
                    f"PREVIOUS SQL: {last_sql}\n"
                    f"DUCKDB ERROR: {last_error}\nFIXED SQL:"
                )

            try:
                raw = self._call_provider(prompt)
                sql = _extract_sql_from_text(raw)
                if not sql:
                    return None
                if validator is None:
                    return GenerationResult(
                        sql=sql,
                        provider=provider_tag,
                        explanation=f"Generated by {provider_tag}.",
                        warnings=[],
                    )
                ok, err = validator(sql)
                if ok:
                    note = (
                        f"Generated by {provider_tag} (repaired on DuckDB validation retry)."
                        if attempt > 0
                        else f"Generated by {provider_tag}."
                    )
                    return GenerationResult(
                        sql=sql,
                        provider=provider_tag,
                        explanation=note,
                        warnings=[],
                    )
                last_sql, last_error = sql, err
            except Exception as exc:
                logger.warning("LLM provider %s failed: %s", provider_tag, exc)
                return None

        return None

    # ------------------------------------------------------------------
    # Built-in Zero-Dependency Schema-Aware DuckDB Rule Engine
    # ------------------------------------------------------------------
    def _select_target_table(self, schema: dict[str, Any], query_lower: str) -> str:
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
        schema: dict[str, Any],
        query_lower: str,
        relationships: list[dict[str, Any]],
    ) -> dict[str, Any] | None:
        if len(schema) < 2 or not relationships:
            return None
        mentioned = [
            t for t in schema.keys()
            if t.lower() in query_lower or t.lower().rstrip("s") in query_lower
        ]
        wants_join = any(w in query_lower for w in ("join", "combine", "across"))
        if len(mentioned) >= 2 or wants_join:
            for rel in relationships:
                if rel["left_table"] in mentioned and rel["right_table"] in mentioned:
                    return rel
            if wants_join:
                return relationships[0]
        return None

    def _is_numeric_col(self, col: dict[str, Any]) -> bool:
        return any(nt in (col.get("type") or "").upper() for nt in _NUMERIC_TYPES)

    def _is_date_col(self, col: dict[str, Any]) -> bool:
        t_up = (col.get("type") or "").upper()
        n_low = col["name"].lower()
        return any(dt in t_up for dt in _DATE_TYPES) or "date" in n_low or "time" in n_low

    def _is_text_col(self, col: dict[str, Any]) -> bool:
        t_up = (col.get("type") or "").upper()
        return any(k in t_up for k in ("CHAR", "TEXT", "STRING"))

    def _match_columns(self, table_info: dict[str, Any], query_lower: str) -> list[dict[str, Any]]:
        q_tokens = set(re.findall(r"[a-z0-9]+", query_lower)) - _STOPWORDS
        scored: list[tuple[int, dict[str, Any]]] = []
        for col in table_info.get("columns", []):
            low = col["name"].lower()
            spaced = low.replace("_", " ")
            score = 0
            if spaced in query_lower or low in query_lower:
                score += 10
            c_tokens = set(re.findall(r"[a-z0-9]+", low))
            score += 3 * len(q_tokens & c_tokens)
            if any(w in q_tokens for w in ("pay", "paid", "compensation", "wage")) and "salary" in low:
                score += 4
            if any(w in q_tokens for w in ("cost", "spend", "price", "revenue", "sales", "amount")) and any(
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
        table_info: dict[str, Any],
        query: str,
        connection: duckdb.DuckDBPyConnection | None,
    ) -> list[str]:
        clauses: list[str] = []
        q_low = query.lower()
        cols = table_info.get("columns", [])

        m = re.search(r"([a-z_][a-z0-9_]*)\s*(>=|<=|!=|>|<|=)\s*(-?\d+(?:\.\d+)?)", q_low)
        if m:
            raw_col, op, val = m.group(1), m.group(2), m.group(3)
            matched = next((c for c in cols if raw_col in c["name"].lower() and self._is_numeric_col(c)), None)
            if matched:
                clauses.append(f"{_quote_ident(matched['name'])} {op} {val}")
        else:
            num_cols = [c for c in self._match_columns(table_info, q_low) if self._is_numeric_col(c)]
            if not num_cols:
                num_cols = [c for c in cols if self._is_numeric_col(c)]
            for pat, op in (
                (r"(?:greater than|more than|above|over|exceeds?)\s*(-?\d+(?:\.\d+)?)", ">"),
                (r"(?:less than|fewer than|below|under)\s*(-?\d+(?:\.\d+)?)", "<"),
                (r"(?:at least)\s*(-?\d+(?:\.\d+)?)", ">="),
                (r"(?:at most)\s*(-?\d+(?:\.\d+)?)", "<="),
            ):
                m2 = re.search(pat, q_low)
                if m2 and num_cols:
                    clauses.append(f"{_quote_ident(num_cols[0]['name'])} {op} {m2.group(1)}")
                    break

        bm = re.search(r"between\s+(-?\d+(?:\.\d+)?)\s+and\s+(-?\d+(?:\.\d+)?)", q_low)
        if bm:
            num_cols = [c for c in self._match_columns(table_info, q_low) if self._is_numeric_col(c)]
            if num_cols:
                clauses.append(f"{_quote_ident(num_cols[0]['name'])} BETWEEN {bm.group(1)} AND {bm.group(2)}")

        date_cols = [c for c in cols if self._is_date_col(c)]
        if date_cols:
            dc = _quote_ident(date_cols[0]["name"])
            if ym := re.search(r"\b(after|since)\s+(\d{4})\b", q_low):
                clauses.append(f"TRY_CAST({dc} AS DATE) >= DATE '{ym.group(2)}-01-01'")
            elif ym := re.search(r"\bbefore\s+(\d{4})\b", q_low):
                clauses.append(f"TRY_CAST({dc} AS DATE) < DATE '{ym.group(1)}-01-01'")
            elif ym := re.search(r"\bin\s+(20\d{2}|19\d{2})\b", q_low):
                clauses.append(f"YEAR(TRY_CAST({dc} AS DATE)) = {ym.group(1)}")

        if connection is not None and not clauses:
            q_table = _quote_ident(table_name)
            for col in [c for c in cols if self._is_text_col(c)][:6]:
                qc = _quote_ident(col["name"])
                try:
                    rows = connection.execute(
                        f"SELECT DISTINCT {qc} FROM {q_table} WHERE {qc} IS NOT NULL LIMIT 30"
                    ).fetchall()
                except Exception:
                    continue
                for (val,) in rows:
                    sval = str(val).strip()
                    if 2 <= len(sval) <= 40 and re.search(rf"\b{re.escape(sval.lower())}\b", q_low):
                        safe_val = sval.replace("'", "''")
                        clauses.append(f"LOWER({qc}) = LOWER('{safe_val}')")
                        break
                if clauses:
                    break

        return clauses

    def _rule_based_nl2sql(
        self,
        schema: dict[str, Any],
        query: str,
        relationships: list[dict[str, Any]],
        connection: duckdb.DuckDBPyConnection | None,
    ) -> tuple[str, str]:
        q_low = query.lower().strip()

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

        agg_fn, agg_label = None, None
        if any(w in q_low for w in ("average", "avg", "mean")):
            agg_fn, agg_label = "AVG", "avg"
        elif "median" in q_low:
            agg_fn, agg_label = "MEDIAN", "median"
        elif any(w in q_low for w in ("sum", "total")):
            agg_fn, agg_label = "SUM", "total"
        elif any(w in q_low for w in ("count", "how many", "number of")):
            agg_fn, agg_label = "COUNT", "count"

        group_col = None
        gm = re.search(r"\b(?:grouped by|group by|by|per)\s+([a-z0-9_ ]+)", q_low)
        if gm:
            gc = self._match_columns(tinfo, gm.group(1).strip())
            if gc:
                group_col = gc[0]

        if any(w in q_low for w in ("distinct", "unique")) and matched:
            mc = _quote_ident(matched[0]["name"])
            return (
                f"SELECT DISTINCT {mc} FROM {q_table}{where_sql} ORDER BY {mc} LIMIT 100",
                f"Listed distinct values of {matched[0]['name']} from {table_name}.",
            )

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

        if any(w in q_low for w in ("maximum", "max", "minimum", "min")):
            fn = "MIN" if any(w in q_low for w in ("minimum", "min")) else "MAX"
            target_num = numeric_matched[0] if numeric_matched else (all_numeric[0] if all_numeric else None)
            if target_num:
                qn = _quote_ident(target_num["name"])
                return (
                    f"SELECT {fn}({qn}) AS {_quote_ident(fn.lower() + '_' + target_num['name'])} FROM {q_table}{where_sql}",
                    f"Computed {fn}({target_num['name']}) on {table_name}.",
                )

        if matched and not where_clauses and not any(w in q_low for w in ("show all", "all rows", "everything", "preview")):
            proj = ", ".join(_quote_ident(c["name"]) for c in matched[:6])
            return (
                f"SELECT {proj} FROM {q_table} LIMIT 100",
                f"Selected matching column(s) from {table_name}.",
            )

        if where_clauses:
            return (
                f"SELECT * FROM {q_table}{where_sql} LIMIT 100",
                f"Filtered {table_name} using detected condition(s).",
            )
        return (
            f"SELECT * FROM {q_table} LIMIT 100",
            f"Previewed first 100 rows from {table_name}.",
        )
