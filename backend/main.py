"""
DataQuery AI Backend
Main FastAPI application serving as the engine for the Electron desktop app.
"""

import os
import logging
from contextlib import asynccontextmanager
from fastapi import FastAPI, HTTPException, UploadFile, File, Depends
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from typing import Dict, List, Any, Optional
import uvicorn

from data_manager import DataManager
from ai_engine import AIEngine

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Global instances
data_manager: Optional[DataManager] = None
ai_engine: Optional[AIEngine] = None


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application lifespan manager"""
    global data_manager, ai_engine
    
    # Startup
    logger.info("Starting DataQuery AI Backend...")
    
    # Initialize storage directory
    storage_path = os.path.join(os.getcwd(), "sessions")
    os.makedirs(storage_path, exist_ok=True)
    
    # Initialize managers
    data_manager = DataManager(storage_path)
    ai_engine = AIEngine()
    
    logger.info("Backend initialized successfully")
    yield
    
    # Shutdown
    logger.info("Shutting down DataQuery AI Backend...")
    if data_manager:
        data_manager.cleanup_all_sessions()


# Initialize FastAPI app
app = FastAPI(
    title="DataQuery AI Backend",
    description="Privacy-first data analysis engine",
    version="0.1.0",
    lifespan=lifespan
)

# Configure CORS for Electron frontend
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:3000",    # React dev server
        "http://localhost:5173",    # Vite dev server
        "http://127.0.0.1:3000",    # Alternative localhost
        "http://127.0.0.1:5173",    # Alternative localhost
        "file://",                  # Electron file protocol
        "app://",                   # Electron app protocol
        "*"                         # Allow all origins for development
    ],
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "DELETE", "OPTIONS"],
    allow_headers=["*"],
)


# Pydantic models
class SessionResponse(BaseModel):
    session_id: str
    message: str


class QueryRequest(BaseModel):
    session_id: str
    query: str


class QueryResponse(BaseModel):
    success: bool
    data: Optional[List[Dict[str, Any]]] = None
    sql_query: Optional[str] = None
    error: Optional[str] = None
    row_count: Optional[int] = None


class SchemaResponse(BaseModel):
    success: bool
    data_schema: Optional[Dict[str, Any]] = None
    error: Optional[str] = None


# Dependency to get managers
def get_data_manager() -> DataManager:
    if data_manager is None:
        raise HTTPException(status_code=500, detail="Data manager not initialized")
    return data_manager


def get_ai_engine() -> AIEngine:
    if ai_engine is None:
        raise HTTPException(status_code=500, detail="AI engine not initialized")
    return ai_engine


# API Endpoints
@app.get("/health")
async def health_check():
    """Health check endpoint"""
    return {"status": "ok", "message": "DataQuery AI Backend is running"}


@app.options("/{path:path}")
async def options_handler(path: str):
    """Handle preflight OPTIONS requests"""
    return {"message": "OK"}


@app.get("/test-cors")
async def test_cors():
    """Test endpoint to verify CORS is working"""
    return {
        "message": "CORS is working!",
        "timestamp": "2025-01-27T10:00:00Z",
        "backend_status": "running"
    }


@app.post("/sessions", response_model=SessionResponse)
async def create_session(dm: DataManager = Depends(get_data_manager)):
    """Create a new data analysis session"""
    try:
        session_id = dm.create_session()
        logger.info(f"Created new session: {session_id}")
        return SessionResponse(
            session_id=session_id,
            message="Session created successfully"
        )
    except Exception as e:
        logger.error(f"Failed to create session: {str(e)}")
        raise HTTPException(status_code=500, detail=f"Failed to create session: {str(e)}")


@app.post("/sessions/{session_id}/upload")
async def upload_file(
    session_id: str,
    file: UploadFile = File(...),
    dm: DataManager = Depends(get_data_manager)
):
    """Upload and process a CSV or XLSX file"""
    try:
        # Validate file type
        if not file.filename.lower().endswith(('.csv', '.xlsx', '.xls')):
            raise HTTPException(
                status_code=400,
                detail="Only CSV and XLSX files are supported"
            )
        
        # Load file into session
        table_info = await dm.load_file(session_id, file)
        logger.info(f"File uploaded to session {session_id}: {file.filename}")
        
        return {
            "success": True,
            "message": "File uploaded successfully",
            "tables": table_info
        }
    except Exception as e:
        logger.error(f"Failed to upload file: {str(e)}")
        raise HTTPException(status_code=500, detail=f"Failed to upload file: {str(e)}")


@app.get("/sessions/{session_id}/schema", response_model=SchemaResponse)
async def get_schema(
    session_id: str,
    dm: DataManager = Depends(get_data_manager),
    ai: AIEngine = Depends(get_ai_engine)
):
    """Get the inferred schema for the session's data"""
    try:
        # Get basic schema from data manager
        basic_schema = dm.get_schema(session_id)
        
        # Enhance with AI inference
        connection = dm.get_connection(session_id)
        enhanced_schema = ai.infer_schema(connection, basic_schema)
        
        return SchemaResponse(
            success=True,
            data_schema=enhanced_schema
        )
    except Exception as e:
        logger.error(f"Failed to get schema: {str(e)}")
        return SchemaResponse(
            success=False,
            error=str(e)
        )


@app.post("/sessions/{session_id}/query", response_model=QueryResponse)
async def execute_query(
    session_id: str,
    request: QueryRequest,
    dm: DataManager = Depends(get_data_manager),
    ai: AIEngine = Depends(get_ai_engine)
):
    """Execute a natural language query against the session's data"""
    try:
        # Get schema for context
        schema = dm.get_schema(session_id)
        
        # Generate SQL from natural language
        sql_query = ai.generate_sql(schema, request.query)
        logger.info(f"Generated SQL: {sql_query}")
        
        # Execute the query
        results = dm.execute_query(session_id, sql_query)
        
        return QueryResponse(
            success=True,
            data=results,
            sql_query=sql_query,
            row_count=len(results) if results else 0
        )
    except Exception as e:
        logger.error(f"Failed to execute query: {str(e)}")
        return QueryResponse(
            success=False,
            error=str(e)
        )


@app.delete("/sessions/{session_id}")
async def delete_session(
    session_id: str,
    dm: DataManager = Depends(get_data_manager)
):
    """Delete a session and clean up its data"""
    try:
        dm.close_session(session_id)
        logger.info(f"Session deleted: {session_id}")
        return {"success": True, "message": "Session deleted successfully"}
    except Exception as e:
        logger.error(f"Failed to delete session: {str(e)}")
        raise HTTPException(status_code=500, detail=f"Failed to delete session: {str(e)}")


if __name__ == "__main__":
    uvicorn.run(
        app,
        host="127.0.0.1",
        port=8000,
        reload=False,
        log_level="info"
    )