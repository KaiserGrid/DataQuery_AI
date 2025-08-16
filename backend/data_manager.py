"""
Data Manager Module
Handles data ingestion, session management, and database operations using DuckDB.
"""

import os
import uuid
import shutil
import tempfile
import logging
from pathlib import Path
from typing import Dict, List, Any, Optional
import pandas as pd
import duckdb
from fastapi import UploadFile, HTTPException

logger = logging.getLogger(__name__)


class DataManager:
    """Manages data sessions with isolated DuckDB instances"""
    
    def __init__(self, base_storage_path: str):
        """Initialize the data manager with a base storage path"""
        self.base_storage_path = Path(base_storage_path)
        self.base_storage_path.mkdir(exist_ok=True)
        self.active_sessions: Dict[str, duckdb.DuckDBPyConnection] = {}
        logger.info(f"DataManager initialized with storage path: {base_storage_path}")
    
    def _clean_column_name(self, column_name: str) -> str:
        """Clean column names to be SQL-safe"""
        import re
        # Convert to string and strip whitespace
        clean_name = str(column_name).strip()
        # Replace spaces and special characters with underscores
        clean_name = re.sub(r'[^a-zA-Z0-9_]', '_', clean_name)
        # Convert to lowercase
        clean_name = clean_name.lower()
        # Remove multiple consecutive underscores
        clean_name = re.sub(r'_+', '_', clean_name)
        # Remove leading/trailing underscores
        clean_name = clean_name.strip('_')
        # Ensure it doesn't start with a number
        if clean_name and clean_name[0].isdigit():
            clean_name = 'col_' + clean_name
        # Ensure it's not empty
        if not clean_name:
            clean_name = 'unnamed_column'
        return clean_name
    
    def _clean_table_name(self, table_name: str) -> str:
        """Clean table names to be SQL-safe"""
        import re
        # Convert to string and strip whitespace
        clean_name = str(table_name).strip()
        # Replace spaces and special characters with underscores
        clean_name = re.sub(r'[^a-zA-Z0-9_]', '_', clean_name)
        # Convert to lowercase
        clean_name = clean_name.lower()
        # Remove multiple consecutive underscores
        clean_name = re.sub(r'_+', '_', clean_name)
        # Remove leading/trailing underscores
        clean_name = clean_name.strip('_')
        # Ensure it doesn't start with a number
        if clean_name and clean_name[0].isdigit():
            clean_name = 'table_' + clean_name
        # Ensure it's not empty
        if not clean_name:
            clean_name = 'unnamed_table'
        return clean_name
    
    def create_session(self) -> str:
        """Create a new isolated session with its own DuckDB instance"""
        session_id = str(uuid.uuid4())
        session_dir = self.base_storage_path / session_id
        session_dir.mkdir(exist_ok=True)
        
        # Create DuckDB database file
        db_path = session_dir / "data.duckdb"
        connection = duckdb.connect(str(db_path))
        
        # Store the connection
        self.active_sessions[session_id] = connection
        
        logger.info(f"Created session {session_id} with database at {db_path}")
        return session_id
    
    def get_connection(self, session_id: str) -> duckdb.DuckDBPyConnection:
        """Get the DuckDB connection for a session"""
        if session_id not in self.active_sessions:
            raise HTTPException(status_code=404, detail=f"Session {session_id} not found")
        return self.active_sessions[session_id]
    
    async def load_file(self, session_id: str, file: UploadFile) -> Dict[str, Any]:
        """Load a CSV or XLSX file into the session's DuckDB instance"""
        logger.info(f"Loading file {file.filename} for session {session_id}")
        
        if session_id not in self.active_sessions:
            raise HTTPException(status_code=404, detail=f"Session {session_id} not found")
        
        connection = self.active_sessions[session_id]
        session_dir = self.base_storage_path / session_id
        
        # Save uploaded file temporarily
        file_extension = Path(file.filename).suffix.lower()
        temp_file_path = session_dir / f"uploaded_file{file_extension}"
        
        logger.info(f"Saving file to: {temp_file_path}")
        
        try:
            # Write uploaded file to disk
            content = await file.read()
            logger.info(f"Read {len(content)} bytes from uploaded file")
            
            with open(temp_file_path, "wb") as f:
                f.write(content)
            
            logger.info(f"File saved successfully to {temp_file_path}")
            
            tables_info = {}
            
            if file_extension == '.csv':
                # Load CSV file
                df = pd.read_csv(temp_file_path)
                table_name = self._clean_table_name(Path(file.filename).stem)
                
                # Clean column names - remove special characters that cause SQL issues
                original_columns = list(df.columns)
                df.columns = [self._clean_column_name(col) for col in df.columns]
                logger.info(f"Original columns: {original_columns}")
                logger.info(f"Cleaned columns: {list(df.columns)}")
                logger.info(f"DataFrame shape: {df.shape}")
                
                # Register DataFrame with DuckDB
                connection.register(table_name, df)
                logger.info(f"Registered table '{table_name}' with DuckDB")
                
                tables_info[table_name] = {
                    'rows': len(df),
                    'columns': list(df.columns),
                    'dtypes': {col: str(dtype) for col, dtype in df.dtypes.to_dict().items()}
                }
                
                logger.info(f"Loaded CSV file as table '{table_name}' with {len(df)} rows")
            
            elif file_extension in ['.xlsx', '.xls']:
                # Load Excel file (potentially multiple sheets)
                excel_file = pd.ExcelFile(temp_file_path)
                
                for sheet_name in excel_file.sheet_names:
                    df = pd.read_excel(temp_file_path, sheet_name=sheet_name)
                    table_name = self._clean_table_name(sheet_name)
                    
                    # Clean column names - remove special characters that cause SQL issues
                    original_columns = list(df.columns)
                    df.columns = [self._clean_column_name(col) for col in df.columns]
                    logger.info(f"Sheet '{sheet_name}' - Original columns: {original_columns}")
                    logger.info(f"Sheet '{sheet_name}' - Cleaned columns: {list(df.columns)}")
                    logger.info(f"Sheet '{sheet_name}' - DataFrame shape: {df.shape}")
                    
                    # Register DataFrame with DuckDB
                    connection.register(table_name, df)
                    logger.info(f"Registered table '{table_name}' with DuckDB")
                    
                    tables_info[table_name] = {
                        'rows': len(df),
                        'columns': list(df.columns),
                        'dtypes': {col: str(dtype) for col, dtype in df.dtypes.to_dict().items()}
                    }
                    
                    logger.info(f"Loaded Excel sheet '{sheet_name}' as table '{table_name}' with {len(df)} rows")
            
            return tables_info
            
        except Exception as e:
            logger.error(f"Failed to load file {file.filename}: {str(e)}")
            raise HTTPException(status_code=500, detail=f"Failed to process file: {str(e)}")
        
        finally:
            # Clean up temporary file
            if temp_file_path.exists():
                temp_file_path.unlink()
    
    def execute_query(self, session_id: str, sql_query: str) -> List[Dict[str, Any]]:
        """Execute a SQL query on the session's DuckDB instance"""
        if session_id not in self.active_sessions:
            raise HTTPException(status_code=404, detail=f"Session {session_id} not found")
        
        connection = self.active_sessions[session_id]
        
        try:
            # Execute query and fetch results
            result = connection.execute(sql_query).fetchall()
            columns = [desc[0] for desc in connection.description]
            
            # Convert to list of dictionaries
            data = []
            for row in result:
                row_dict = {}
                for i, value in enumerate(row):
                    # Handle different data types
                    if pd.isna(value):
                        row_dict[columns[i]] = None
                    elif isinstance(value, (pd.Timestamp, pd.DatetimeIndex)):
                        row_dict[columns[i]] = value.isoformat()
                    else:
                        row_dict[columns[i]] = value
                data.append(row_dict)
            
            logger.info(f"Query executed successfully, returned {len(data)} rows")
            return data
            
        except Exception as e:
            logger.error(f"Failed to execute query: {sql_query}. Error: {str(e)}")
            raise HTTPException(status_code=400, detail=f"Query execution failed: {str(e)}")
    
    def get_schema(self, session_id: str) -> Dict[str, Any]:
        """Get the schema information for all tables in the session"""
        if session_id not in self.active_sessions:
            raise HTTPException(status_code=404, detail=f"Session {session_id} not found")
        
        connection = self.active_sessions[session_id]
        
        try:
            # Get all tables
            tables_query = "SELECT table_name FROM information_schema.tables WHERE table_schema = 'main'"
            tables_result = connection.execute(tables_query).fetchall()
            logger.info(f"Found {len(tables_result)} tables in session {session_id}")
            
            schema = {}
            for (table_name,) in tables_result:
                logger.info(f"Processing table: {table_name}")
                # Get column information for each table
                columns_query = f"""
                SELECT column_name, data_type, is_nullable
                FROM information_schema.columns 
                WHERE table_name = '{table_name}' AND table_schema = 'main'
                ORDER BY ordinal_position
                """
                logger.info(f"Executing columns query: {columns_query}")
                columns_result = connection.execute(columns_query).fetchall()
                logger.info(f"Found {len(columns_result)} columns for table {table_name}")
                
                # Get sample data for type inference
                sample_query = f'SELECT * FROM "{table_name}" LIMIT 5'
                logger.info(f"Executing sample query: {sample_query}")
                try:
                    sample_result = connection.execute(sample_query).fetchall()
                    sample_columns = [desc[0] for desc in connection.description]
                    logger.info(f"Retrieved {len(sample_result)} sample rows")
                except Exception as sample_error:
                    logger.error(f"Failed to get sample data for table {table_name}: {str(sample_error)}")
                    sample_result = []
                    sample_columns = []
                
                schema[table_name] = {
                    'columns': [
                        {
                            'name': col_name,
                            'type': data_type,
                            'nullable': is_nullable == 'YES'
                        }
                        for col_name, data_type, is_nullable in columns_result
                    ],
                    'sample_data': [
                        dict(zip(sample_columns, row)) for row in sample_result
                    ]
                }
            
            logger.info(f"Successfully retrieved schema for {len(schema)} tables")
            return schema
            
        except Exception as e:
            logger.error(f"Failed to get schema for session {session_id}: {str(e)}")
            logger.error(f"Exception type: {type(e).__name__}")
            import traceback
            logger.error(f"Traceback: {traceback.format_exc()}")
            raise HTTPException(status_code=500, detail=f"Failed to get schema: {str(e)}")
    
    def close_session(self, session_id: str):
        """Close a session and clean up its data"""
        if session_id in self.active_sessions:
            # Close the database connection
            self.active_sessions[session_id].close()
            del self.active_sessions[session_id]
        
        # Remove session directory
        session_dir = self.base_storage_path / session_id
        if session_dir.exists():
            shutil.rmtree(session_dir)
            logger.info(f"Session {session_id} closed and cleaned up")
    
    def cleanup_all_sessions(self):
        """Clean up all active sessions (called on shutdown)"""
        for session_id in list(self.active_sessions.keys()):
            self.close_session(session_id)
        logger.info("All sessions cleaned up")