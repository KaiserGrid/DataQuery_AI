"""
AI Engine Module
Handles schema inference and natural language to SQL conversion using local AI models.
"""

import os
import re
import json
import logging
from typing import Dict, List, Any, Optional
import duckdb
from transformers import AutoTokenizer, AutoModel
import torch
import numpy as np

logger = logging.getLogger(__name__)


class AIEngine:
    """AI-powered schema inference and NL2SQL engine"""
    
    def __init__(self):
        """Initialize the AI engine with local models"""
        self.device = "cuda" if torch.cuda.is_available() else "cpu"
        logger.info(f"Initializing AI Engine on device: {self.device}")
        
        # Initialize models (using lightweight alternatives for local processing)
        self._init_models()
        
        # SQL keywords and patterns for fallback
        self.sql_keywords = {
            'select': ['show', 'display', 'list', 'get', 'find', 'what'],
            'count': ['count', 'number', 'how many', 'total'],
            'sum': ['sum', 'total', 'add up'],
            'avg': ['average', 'mean', 'avg'],
            'max': ['maximum', 'max', 'highest', 'largest'],
            'min': ['minimum', 'min', 'lowest', 'smallest'],
            'group by': ['group by', 'grouped by', 'by', 'per'],
            'order by': ['sort', 'order', 'arrange'],
            'where': ['where', 'filter', 'with', 'having']
        }
    
    def _init_models(self):
        """Initialize the AI models for schema inference and NL2SQL"""
        try:
            # For now, we'll use a simple approach without heavy models
            # In production, you'd load quantized ONNX models here
            self.tokenizer = None
            self.model = None
            logger.info("AI models initialized (using rule-based fallback)")
        except Exception as e:
            logger.warning(f"Failed to load AI models, using fallback: {str(e)}")
            self.tokenizer = None
            self.model = None
    
    def infer_schema(self, connection: duckdb.DuckDBPyConnection, basic_schema: Dict[str, Any]) -> Dict[str, Any]:
        """Infer enhanced schema information using AI analysis"""
        enhanced_schema = {}
        
        for table_name, table_info in basic_schema.items():
            enhanced_table = {
                'name': table_name,
                'columns': [],
                'relationships': [],
                'suggested_queries': []
            }
            
            for column in table_info['columns']:
                enhanced_column = {
                    'name': column['name'],
                    'type': column['type'],
                    'nullable': column['nullable'],
                    'semantic_type': self._infer_semantic_type(column['name'], table_info.get('sample_data', [])),
                    'description': self._generate_column_description(column['name']),
                    'is_primary_key': self._is_likely_primary_key(column['name']),
                    'is_foreign_key': self._is_likely_foreign_key(column['name'])
                }
                enhanced_table['columns'].append(enhanced_column)
            
            # Generate suggested queries for this table
            enhanced_table['suggested_queries'] = self._generate_suggested_queries(table_name, enhanced_table['columns'])
            
            enhanced_schema[table_name] = enhanced_table
        
        return enhanced_schema
    
    def _infer_semantic_type(self, column_name: str, sample_data: List[Dict]) -> str:
        """Infer the semantic type of a column based on name and sample data"""
        column_lower = column_name.lower()
        
        # Date/Time patterns
        if any(keyword in column_lower for keyword in ['date', 'time', 'created', 'updated', 'timestamp']):
            return 'datetime'
        
        # ID patterns
        if any(keyword in column_lower for keyword in ['id', '_id', 'key', 'pk']):
            return 'identifier'
        
        # Name patterns
        if any(keyword in column_lower for keyword in ['name', 'title', 'label', 'description']):
            return 'text'
        
        # Numeric patterns
        if any(keyword in column_lower for keyword in ['amount', 'price', 'cost', 'value', 'total', 'count', 'number']):
            return 'numeric'
        
        # Category patterns
        if any(keyword in column_lower for keyword in ['type', 'category', 'status', 'state', 'class']):
            return 'categorical'
        
        # Email pattern
        if 'email' in column_lower or 'mail' in column_lower:
            return 'email'
        
        # Phone pattern
        if 'phone' in column_lower or 'tel' in column_lower:
            return 'phone'
        
        # Address pattern
        if any(keyword in column_lower for keyword in ['address', 'street', 'city', 'state', 'zip', 'postal']):
            return 'address'
        
        return 'general'
    
    def _generate_column_description(self, column_name: str) -> str:
        """Generate a human-readable description for a column"""
        # Simple description generation based on column name
        name_parts = column_name.replace('_', ' ').replace('-', ' ').split()
        return ' '.join(word.capitalize() for word in name_parts)
    
    def _is_likely_primary_key(self, column_name: str) -> bool:
        """Determine if a column is likely a primary key"""
        column_lower = column_name.lower()
        return column_lower in ['id', 'pk', 'primary_key'] or column_lower.endswith('_id')
    
    def _is_likely_foreign_key(self, column_name: str) -> bool:
        """Determine if a column is likely a foreign key"""
        column_lower = column_name.lower()
        return column_lower.endswith('_id') and column_lower != 'id'
    
    def _generate_suggested_queries(self, table_name: str, columns: List[Dict]) -> List[str]:
        """Generate suggested natural language queries for a table"""
        suggestions = []
        
        # Basic queries
        suggestions.append(f"Show all data from {table_name}")
        suggestions.append(f"Count the number of rows in {table_name}")
        
        # Find numeric columns for aggregation suggestions
        numeric_columns = [col for col in columns if col['semantic_type'] == 'numeric']
        for col in numeric_columns[:2]:  # Limit to first 2 numeric columns
            suggestions.append(f"What is the average {col['description'].lower()}?")
            suggestions.append(f"What is the total {col['description'].lower()}?")
        
        # Find categorical columns for grouping suggestions
        categorical_columns = [col for col in columns if col['semantic_type'] == 'categorical']
        for col in categorical_columns[:2]:  # Limit to first 2 categorical columns
            suggestions.append(f"Group data by {col['description'].lower()}")
        
        return suggestions[:5]  # Limit to 5 suggestions
    
    def generate_sql(self, schema: Dict[str, Any], natural_language_query: str) -> str:
        """Generate SQL query from natural language using AI or fallback logic"""
        try:
            # For now, use rule-based approach (fallback)
            # In production, this would use a fine-tuned NL2SQL model
            return self._fallback_nl2sql(schema, natural_language_query)
        except Exception as e:
            logger.error(f"Failed to generate SQL: {str(e)}")
            raise Exception(f"Could not understand the query: {str(e)}")
    
    def _fallback_nl2sql(self, schema: Dict[str, Any], query: str) -> str:
        """Rule-based fallback for NL2SQL conversion"""
        query_lower = query.lower().strip()
        
        # Get the first table (assuming single table for now)
        if not schema:
            raise Exception("No data loaded. Please upload a file first.")
        
        table_name = list(schema.keys())[0]
        table_info = schema[table_name]
        columns = [col['name'] for col in table_info['columns']]
        
        # Basic patterns
        if any(word in query_lower for word in ['show all', 'display all', 'list all', 'get all']):
            return f'SELECT * FROM "{table_name}" LIMIT 100'
        
        if any(word in query_lower for word in ['count', 'how many', 'number of']):
            return f'SELECT COUNT(*) as count FROM "{table_name}"'
        
        # Look for column names in the query (check both cleaned and semantic names)
        mentioned_columns = []
        for col in columns:
            # Check if the cleaned column name is mentioned
            if col.lower() in query_lower:
                mentioned_columns.append(col)
            # Also check for common patterns that might match this column
            elif 'age' in query_lower and 'age' in col.lower():
                mentioned_columns.append(col)
            elif 'active' in query_lower and 'active' in col.lower():
                mentioned_columns.append(col)
            elif 'name' in query_lower and 'name' in col.lower():
                mentioned_columns.append(col)
            elif 'email' in query_lower and 'email' in col.lower():
                mentioned_columns.append(col)
            elif 'id' in query_lower and 'id' in col.lower():
                mentioned_columns.append(col)
        
        # Aggregation queries
        if 'average' in query_lower or 'avg' in query_lower:
            numeric_cols = [col for col in mentioned_columns if self._is_numeric_column(table_info, col)]
            if numeric_cols:
                return f'SELECT AVG("{numeric_cols[0]}") as average_{numeric_cols[0]} FROM "{table_name}"'
        
        if 'sum' in query_lower or 'total' in query_lower:
            numeric_cols = [col for col in mentioned_columns if self._is_numeric_column(table_info, col)]
            if numeric_cols:
                return f'SELECT SUM("{numeric_cols[0]}") as total_{numeric_cols[0]} FROM "{table_name}"'
        
        if 'maximum' in query_lower or 'max' in query_lower or 'highest' in query_lower:
            numeric_cols = [col for col in mentioned_columns if self._is_numeric_column(table_info, col)]
            if numeric_cols:
                return f'SELECT MAX("{numeric_cols[0]}") as max_{numeric_cols[0]} FROM "{table_name}"'
        
        if 'minimum' in query_lower or 'min' in query_lower or 'lowest' in query_lower:
            numeric_cols = [col for col in mentioned_columns if self._is_numeric_column(table_info, col)]
            if numeric_cols:
                return f'SELECT MIN("{numeric_cols[0]}") as min_{numeric_cols[0]} FROM "{table_name}"'
        
        # Group by queries
        if 'group by' in query_lower or 'grouped by' in query_lower:
            categorical_cols = [col for col in mentioned_columns if self._is_categorical_column(table_info, col)]
            if categorical_cols:
                return f'SELECT "{categorical_cols[0]}", COUNT(*) as count FROM "{table_name}" GROUP BY "{categorical_cols[0]}"'
        
        # Filter queries (simple WHERE clauses)
        if 'where' in query_lower or 'with' in query_lower or 'filter' in query_lower:
            # This is a simplified approach - in production, you'd need more sophisticated parsing
            if mentioned_columns:
                return f'SELECT * FROM "{table_name}" WHERE "{mentioned_columns[0]}" IS NOT NULL LIMIT 100'
        
        # Default: show specific columns if mentioned, otherwise show all
        if mentioned_columns:
            cols_str = ', '.join([f'"{col}"' for col in mentioned_columns])
            return f'SELECT {cols_str} FROM "{table_name}" LIMIT 100'
        
        # Fallback to showing all data
        return f'SELECT * FROM "{table_name}" LIMIT 100'
    
    def _is_numeric_column(self, table_info: Dict, column_name: str) -> bool:
        """Check if a column is numeric"""
        for col in table_info['columns']:
            if col['name'] == column_name:
                return col['type'].upper() in ['INTEGER', 'BIGINT', 'DOUBLE', 'FLOAT', 'DECIMAL', 'NUMERIC']
        return False
    
    def _is_categorical_column(self, table_info: Dict, column_name: str) -> bool:
        """Check if a column is categorical"""
        for col in table_info['columns']:
            if col['name'] == column_name:
                return col['type'].upper() in ['VARCHAR', 'TEXT', 'STRING'] or col.get('semantic_type') == 'categorical'
        return False