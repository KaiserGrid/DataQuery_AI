"""
DataQuery AI — Pure Python Flask Application (v0.3.0)
Zero npm, zero Node, zero hardcoded ML models.
Serves the Liquid Glass UI and REST API over local DuckDB with configurable AI providers.
"""

from __future__ import annotations

import atexit
import logging
import os
import tempfile
import uuid
from pathlib import Path
from typing import Any

from flask import Flask, jsonify, render_template, request
from werkzeug.utils import secure_filename

from ai_engine import AIEngine
from data_manager import DataManager, SessionNotFoundError, TableNotFoundError

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

ALLOWED_EXTENSIONS = {".csv", ".xlsx", ".xls"}


def create_app(
    storage_path: str | Path | None = None,
    provider_config_path: str | Path | None = None,
) -> Flask:
    app = Flask(__name__, template_folder="templates", static_folder="static")
    app.config["MAX_CONTENT_LENGTH"] = 100 * 1024 * 1024  # 100 MB upload cap

    sessions_dir = Path(storage_path or os.getenv("DATAQUERY_SESSIONS_DIR", "sessions"))
    cfg_path = Path(
        provider_config_path or os.getenv("DATAQUERY_PROVIDER_CONFIG", "config/provider.json")
    )

    dm = DataManager(sessions_dir)
    ai = AIEngine(cfg_path)
    app.extensions["data_manager"] = dm
    app.extensions["ai_engine"] = ai

    atexit.register(dm.cleanup_all_sessions)

    # ------------------------------------------------------------------
    # UI Route
    # ------------------------------------------------------------------
    @app.get("/")
    def index():
        return render_template("index.html")

    # ------------------------------------------------------------------
    # Health & Universal AI Provider Configuration API
    # ------------------------------------------------------------------
    @app.get("/health")
    def health():
        status = ai.get_status()
        return jsonify(
            {
                "status": "ok",
                "version": "0.3.0",
                "message": "DataQuery AI is running",
                "provider": status["active_provider"],
            }
        )

    @app.get("/api/provider")
    def get_provider():
        return jsonify({"success": True, **ai.get_status()})

    @app.put("/api/provider")
    def update_provider():
        body = request.get_json(silent=True) or {}
        try:
            ai.save_config(body)
            return jsonify({"success": True, **ai.get_status()})
        except ValueError as exc:
            return jsonify({"success": False, "error": str(exc)}), 400

    @app.post("/api/provider/test")
    def test_provider():
        body = request.get_json(silent=True) or {}
        result = ai.test_connection(
            provider=str(body.get("provider", ai.config.provider)),
            base_url=str(body.get("base_url", ai.config.base_url)),
            model=str(body.get("model", ai.config.model)),
            api_key=str(body.get("api_key", "")),
        )
        return jsonify(result)

    @app.post("/api/provider/models")
    def list_provider_models():
        body = request.get_json(silent=True) or {}
        try:
            models = ai.list_models(
                provider=str(body.get("provider", ai.config.provider)),
                base_url=str(body.get("base_url", ai.config.base_url)),
                api_key=str(body.get("api_key", "")),
            )
            return jsonify({"success": True, "models": models})
        except Exception as exc:
            return jsonify({"success": False, "models": [], "error": str(exc)}), 400

    # ------------------------------------------------------------------
    # Session & Data API
    # ------------------------------------------------------------------
    @app.post("/api/sessions")
    def create_session():
        sid = dm.create_session()
        return jsonify({"success": True, "session_id": sid})

    @app.delete("/api/sessions/<session_id>")
    def delete_session(session_id: str):
        dm.close_session(session_id)
        return jsonify({"success": True, "message": "Session deleted"})

    @app.post("/api/sessions/<session_id>/upload")
    def upload_files(session_id: str):
        try:
            dm.get_connection(session_id)
        except SessionNotFoundError as exc:
            return jsonify({"success": False, "error": str(exc)}), 404

        files = request.files.getlist("files") or request.files.getlist("file")
        if not files:
            return jsonify({"success": False, "error": "No files provided"}), 400

        replace = request.args.get("replace", "false").lower() == "true"
        loaded_tables: dict[str, Any] = {}

        with tempfile.TemporaryDirectory() as tmp_dir:
            for f in files:
                raw_name = f.filename or ""
                safe_name = secure_filename(raw_name) or f"upload_{uuid.uuid4().hex[:6]}.csv"
                ext = Path(safe_name).suffix.lower()
                if ext not in ALLOWED_EXTENSIONS:
                    return (
                        jsonify(
                            {
                                "success": False,
                                "error": f"Unsupported file '{raw_name}'. Use .csv, .xlsx, or .xls.",
                            }
                        ),
                        400,
                    )
                tmp_path = Path(tmp_dir) / f"{uuid.uuid4().hex[:8]}_{safe_name}"
                f.save(tmp_path)
                try:
                    info = dm.load_file_from_path(
                        session_id, tmp_path, raw_name or safe_name, replace=replace
                    )
                    loaded_tables.update(info)
                except Exception as exc:
                    logger.error("Upload failed for %s: %s", raw_name, exc)
                    return jsonify({"success": False, "error": str(exc)}), 500

        return jsonify(
            {
                "success": True,
                "message": f"Loaded {len(loaded_tables)} table(s) into DuckDB",
                "tables": loaded_tables,
                "uploaded_files": dm.get_uploaded_files(session_id),
            }
        )

    @app.get("/api/sessions/<session_id>/schema")
    def get_schema(session_id: str):
        try:
            basic = dm.get_schema(session_id)
            relationships = dm.detect_relationships(basic)
            overrides = dm.get_schema_overrides(session_id)
            enhanced = ai.infer_schema(basic, relationships, overrides)
            return jsonify(
                {
                    "success": True,
                    "schema": enhanced,
                    "relationships": relationships,
                    "uploaded_files": dm.get_uploaded_files(session_id),
                }
            )
        except SessionNotFoundError as exc:
            return jsonify({"success": False, "error": str(exc)}), 404
        except Exception as exc:
            logger.error("Schema fetch failed: %s", exc)
            return jsonify({"success": False, "error": str(exc)}), 500

    @app.put("/api/sessions/<session_id>/schema")
    def update_schema(session_id: str):
        body = request.get_json(silent=True) or {}
        try:
            dm.save_schema_overrides(session_id, body.get("schema_overrides", {}))
            return jsonify({"success": True, "message": "Schema metadata saved"})
        except SessionNotFoundError as exc:
            return jsonify({"success": False, "error": str(exc)}), 404

    @app.delete("/api/sessions/<session_id>/tables/<table_name>")
    def delete_table(session_id: str, table_name: str):
        try:
            dm.delete_table(session_id, table_name)
            return jsonify({"success": True, "message": f"Table '{table_name}' deleted"})
        except (SessionNotFoundError, TableNotFoundError) as exc:
            return jsonify({"success": False, "error": str(exc)}), 404

    @app.post("/api/sessions/<session_id>/query")
    def execute_query(session_id: str):
        body = request.get_json(silent=True) or {}
        query_text = str(body.get("query", "")).strip()
        sql_override = body.get("sql_override")

        try:
            if sql_override:
                data, columns, elapsed_ms, safe_sql = dm.execute_query_detailed(
                    session_id, str(sql_override)
                )
                return jsonify(
                    {
                        "success": True,
                        "data": data,
                        "columns": columns,
                        "sql_query": safe_sql,
                        "provider": "sql-edit",
                        "explanation": "Executed edited SQL directly against DuckDB (read-only).",
                        "warnings": [],
                        "execution_ms": elapsed_ms,
                        "row_count": len(data),
                    }
                )

            if not query_text:
                return jsonify({"success": False, "error": "Query text is required."}), 400

            schema = dm.get_schema(session_id)
            relationships = dm.detect_relationships(schema)
            conn = dm.get_connection(session_id)

            gen = ai.generate_sql_detailed(
                schema=schema,
                natural_language_query=query_text,
                relationships=relationships,
                connection=conn,
                validator=lambda sql: dm.explain_sql(session_id, sql),
            )
            data, columns, elapsed_ms, safe_sql = dm.execute_query_detailed(
                session_id, gen.sql
            )
            return jsonify(
                {
                    "success": True,
                    "data": data,
                    "columns": columns,
                    "sql_query": safe_sql,
                    "provider": gen.provider,
                    "explanation": gen.explanation,
                    "warnings": gen.warnings,
                    "execution_ms": elapsed_ms,
                    "row_count": len(data),
                }
            )
        except SessionNotFoundError as exc:
            return jsonify({"success": False, "error": str(exc)}), 404
        except ValueError as exc:
            return jsonify({"success": False, "error": str(exc)}), 400
        except Exception as exc:
            logger.error("Query execution failed: %s", exc)
            return jsonify({"success": False, "error": str(exc)}), 400

    @app.post("/api/sessions/<session_id>/sql")
    def execute_sql_direct(session_id: str):
        body = request.get_json(silent=True) or {}
        sql = str(body.get("sql", "")).strip()
        try:
            data, columns, elapsed_ms, safe_sql = dm.execute_query_detailed(session_id, sql)
            return jsonify(
                {
                    "success": True,
                    "data": data,
                    "columns": columns,
                    "sql_query": safe_sql,
                    "provider": "direct-sql",
                    "explanation": "Executed directly against DuckDB (read-only).",
                    "warnings": [],
                    "execution_ms": elapsed_ms,
                    "row_count": len(data),
                }
            )
        except SessionNotFoundError as exc:
            return jsonify({"success": False, "error": str(exc)}), 404
        except Exception as exc:
            return jsonify({"success": False, "sql_query": sql, "error": str(exc)}), 400

    return app


app = create_app()

if __name__ == "__main__":
    host = os.getenv("DATAQUERY_HOST", "127.0.0.1")
    port = int(os.getenv("DATAQUERY_PORT", "5000"))
    debug = os.getenv("DATAQUERY_DEBUG", "false").lower() == "true"
    print(f"DataQuery AI v0.3.0 (Flask + DuckDB) -> http://{host}:{port}")
    app.run(host=host, port=port, debug=debug)
