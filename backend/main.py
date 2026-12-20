"""
DataQuery AI Backend
FastAPI engine powering the privacy-first Electron desktop app.
"""

from __future__ import annotations

import logging
import os
from contextlib import asynccontextmanager
from typing import Any, Dict, List, Optional

import uvicorn
from fastapi import Depends, FastAPI, File, HTTPException, Query, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

from ai_engine import AIEngine
from data_manager import DataManager

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

data_manager: Optional[DataManager] = None
ai_engine: Optional[AIEngine] = None


@asynccontextmanager
async def lifespan(app: FastAPI):
    global data_manager, ai_engine
    logger.info("Starting DataQuery AI Backend...")
    storage_path = os.path.join(os.getcwd(), "sessions")
    os.makedirs(storage_path, exist_ok=True)

    data_manager = DataManager(storage_path)
    ai_engine = AIEngine()
    logger.info("Backend initialized. Active NL2SQL provider: %s", ai_engine.get_status()["active_provider"])
    yield
    logger.info("Shutting down DataQuery AI Backend...")
    if data_manager:
        data_manager.cleanup_all_sessions()


app = FastAPI(
    title="DataQuery AI Backend",
    description="Privacy-first local DuckDB & NL2SQL data analysis engine",
    version="0.2.0",
    lifespan=lifespan,
)

# Strict CORS origins (never combine "*" with allow_credentials=True)
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:3000",
        "http://127.0.0.1:3000",
        "http://localhost:5173",
        "http://127.0.0.1:5173",
    ],
    allow_origin_regex=r"^(file|app)://.*$",
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "DELETE", "OPTIONS"],
    allow_headers=["*"],
)


class SessionResponse(BaseModel):
    session_id: str
    message: str


class QueryRequest(BaseModel):
    session_id: str
    query: str
    sql_override: Optional[str] = None


class DirectSQLRequest(BaseModel):
    sql: str


class QueryResponse(BaseModel):
    success: bool
    data: Optional[List[Dict[str, Any]]] = None
    columns: Optional[List[str]] = None
    sql_query: Optional[str] = None
    provider: Optional[str] = None
    explanation: Optional[str] = None
    warnings: List[str] = []
    execution_ms: Optional[float] = None
    error: Optional[str] = None
    row_count: Optional[int] = None


class SchemaResponse(BaseModel):
    success: bool
    data_schema: Optional[Dict[str, Any]] = None
    relationships: List[Dict[str, Any]] = []
    error: Optional[str] = None


class SchemaOverrideRequest(BaseModel):
    schema_overrides: Dict[str, Dict[str, Any]]


def get_data_manager() -> DataManager:
    if data_manager is None:
        raise HTTPException(status_code=500, detail="Data manager not initialized")
    return data_manager


def get_ai_engine() -> AIEngine:
    if ai_engine is None:
        raise HTTPException(status_code=500, detail="AI engine not initialized")
    return ai_engine


@app.get("/health")
async def health_check(ai: AIEngine = Depends(get_ai_engine)):
    return {
        "status": "ok",
        "version": "0.2.0",
        "message": "DataQuery AI Backend is running",
        "provider": ai.get_status()["active_provider"],
    }


@app.get("/engine/status")
async def engine_status(ai: AIEngine = Depends(get_ai_engine)):
    return {"success": True, **ai.get_status()}


@app.post("/sessions", response_model=SessionResponse)
async def create_session(dm: DataManager = Depends(get_data_manager)):
    session_id = dm.create_session()
    return SessionResponse(session_id=session_id, message="Session created successfully")


@app.post("/sessions/{session_id}/upload")
async def upload_file(
    session_id: str,
    file: UploadFile = File(...),
    replace: bool = Query(False),
    dm: DataManager = Depends(get_data_manager),
):
    filename = file.filename or ""
    if not filename.lower().endswith((".csv", ".xlsx", ".xls")):
        raise HTTPException(
            status_code=400, detail="Only CSV, XLSX, and XLS files are supported"
        )
    table_info = await dm.load_file(session_id, file, replace=replace)
    return {
        "success": True,
        "message": "File uploaded and materialized into DuckDB",
        "tables": table_info,
    }


@app.get("/sessions/{session_id}/schema", response_model=SchemaResponse)
async def get_schema(
    session_id: str,
    dm: DataManager = Depends(get_data_manager),
    ai: AIEngine = Depends(get_ai_engine),
):
    try:
        basic_schema = dm.get_schema(session_id)
        relationships = dm.detect_relationships(session_id, basic_schema)
        overrides = dm.get_schema_overrides(session_id)
        connection = dm.get_connection(session_id)
        enhanced = ai.infer_schema(connection, basic_schema, relationships, overrides)
        return SchemaResponse(
            success=True,
            data_schema=enhanced,
            relationships=relationships,
        )
    except HTTPException:
        raise
    except Exception as e:
        logger.error("Failed to get schema: %s", e)
        return SchemaResponse(success=False, error=str(e))


@app.put("/sessions/{session_id}/schema")
async def update_schema(
    session_id: str,
    request: SchemaOverrideRequest,
    dm: DataManager = Depends(get_data_manager),
):
    dm.save_schema_overrides(session_id, request.schema_overrides)
    return {"success": True, "message": "Schema metadata saved"}


@app.delete("/sessions/{session_id}/tables/{table_name}")
async def delete_table(
    session_id: str,
    table_name: str,
    dm: DataManager = Depends(get_data_manager),
):
    dm.delete_table(session_id, table_name)
    return {"success": True, "message": f"Table '{table_name}' deleted"}


@app.post("/sessions/{session_id}/sql", response_model=QueryResponse)
async def execute_sql_direct(
    session_id: str,
    request: DirectSQLRequest,
    dm: DataManager = Depends(get_data_manager),
):
    try:
        data, columns, elapsed_ms, safe_sql = dm.execute_query_detailed(
            session_id, request.sql
        )
        return QueryResponse(
            success=True,
            data=data,
            columns=columns,
            sql_query=safe_sql,
            provider="direct-sql",
            explanation="Executed directly against DuckDB (read-only).",
            execution_ms=elapsed_ms,
            row_count=len(data),
        )
    except HTTPException as e:
        return QueryResponse(success=False, sql_query=request.sql, error=str(e.detail))
    except Exception as e:
        return QueryResponse(success=False, sql_query=request.sql, error=str(e))


@app.post("/sessions/{session_id}/query", response_model=QueryResponse)
async def execute_query(
    session_id: str,
    request: QueryRequest,
    dm: DataManager = Depends(get_data_manager),
    ai: AIEngine = Depends(get_ai_engine),
):
    try:
        if request.sql_override:
            data, columns, elapsed_ms, safe_sql = dm.execute_query_detailed(
                session_id, request.sql_override
            )
            return QueryResponse(
                success=True,
                data=data,
                columns=columns,
                sql_query=safe_sql,
                provider="sql-edit",
                explanation="Executed edited SQL directly against DuckDB (read-only).",
                execution_ms=elapsed_ms,
                row_count=len(data),
            )

        schema = dm.get_schema(session_id)
        relationships = dm.detect_relationships(session_id, schema)
        connection = dm.get_connection(session_id)

        gen = ai.generate_sql_detailed(
            schema=schema,
            natural_language_query=request.query,
            relationships=relationships,
            connection=connection,
            validator=lambda sql: dm.explain_sql(session_id, sql),
        )
        data, columns, elapsed_ms, safe_sql = dm.execute_query_detailed(
            session_id, gen.sql
        )
        return QueryResponse(
            success=True,
            data=data,
            columns=columns,
            sql_query=safe_sql,
            provider=gen.provider,
            explanation=gen.explanation,
            warnings=gen.warnings,
            execution_ms=elapsed_ms,
            row_count=len(data),
        )
    except HTTPException as e:
        return QueryResponse(success=False, error=str(e.detail))
    except Exception as e:
        logger.error("Failed to execute query: %s", e)
        return QueryResponse(success=False, error=str(e))


@app.delete("/sessions/{session_id}")
async def delete_session(
    session_id: str,
    dm: DataManager = Depends(get_data_manager),
):
    dm.close_session(session_id)
    return {"success": True, "message": "Session deleted successfully"}


if __name__ == "__main__":
    uvicorn.run(app, host="127.0.0.1", port=8000, reload=False, log_level="info")
