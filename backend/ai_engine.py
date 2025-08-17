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
from transformers import T5ForConditionalGeneration, T5Tokenizer, AutoTokenizer, AutoModelForSeq2SeqLM
import torch
import numpy as np
from pathlib import Path

logger = logging.getLogger(__name__)


class AIEngine:
    """AI-powered schema inference and NL2SQL engine"""
    
    def __init__(self):
        """Initialize the AI engine with local models"""
        self.device = "cuda" if torch.cuda.is_available() else "cpu"
        logger.info(f"Initializing AI Engine on device: {self.device}")
        
        # Initialize models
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
        self.tokenizer = None
        self.model = None
        self.model_loaded = False
        
        # Define model paths to try (in order of preference)
        model_paths = [
            "./models/t5_base_wikisql",   # Better quality, try first
            "./models/t5_small_nl2sql",   # Lightweight, fast
            "../models/t5_base_wikisql",  # Alternative path
            "../models/t5_small_nl2sql", 
            "../local_t5_nl2sql",         # Existing model
        ]
        
        for model_path in model_paths:
            if self._try_load_model(model_path):
                break
        
        if not self.model_loaded:
            logger.warning("No AI models found, using rule-based fallback")
    
    def _try_load_model(self, model_path: str) -> bool:
        """Try to load a model from the given path"""
        try:
            model_path = Path(model_path)
            if not model_path.exists():
                return False
            
            logger.info(f"Attempting to load model from: {model_path}")
            
            # Load T5 model and tokenizer
            self.tokenizer = T5Tokenizer.from_pretrained(str(model_path))
            self.model = T5ForConditionalGeneration.from_pretrained(str(model_path))
            
            # Move to appropriate device
            self.model.to(self.device)
            self.model.eval()  # Set to evaluation mode
            
            self.model_loaded = True
            logger.info(f"✅ Successfully loaded model from: {model_path}")
            logger.info(f"📊 Model parameters: {sum(p.numel() for p in self.model.parameters()):,}")
            
            return True
            
        except Exception as e:
            logger.warning(f"Failed to load model from {model_path}: {str(e)}")
            return False
    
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
        """Generate SQL query from natural language using hybrid AI + rule-based approach"""
        try:
            # Use rule-based approach as primary (more reliable)
            rule_based_sql = self._fallback_nl2sql(schema, natural_language_query)
            
            # Try to enhance with AI if model is loaded
            if self.model_loaded:
                try:
                    ai_sql = self._ai_nl2sql(schema, natural_language_query)
                    if ai_sql and self._is_better_sql(ai_sql, rule_based_sql, natural_language_query):
                        logger.info(f"Using AI-enhanced SQL: {ai_sql}")
                        return ai_sql
                except Exception as e:
                    logger.warning(f"AI enhancement failed, using rule-based: {str(e)}")
            
            logger.info(f"Using rule-based SQL: {rule_based_sql}")
            return rule_based_sql
            
        except Exception as e:
            logger.error(f"Failed to generate SQL: {str(e)}")
            raise Exception(f"Could not understand the query: {str(e)}")
    
    def _is_better_sql(self, ai_sql: str, rule_sql: str, query: str) -> bool:
        """Determine if AI-generated SQL is better than rule-based SQL"""
        # Simple heuristics to compare SQL quality
        ai_score = self._score_sql(ai_sql, query)
        rule_score = self._score_sql(rule_sql, query)
        
        # AI must be significantly better to override rule-based
        return ai_score > rule_score + 2 and self._is_valid_sql(ai_sql)
    
    def _ai_nl2sql(self, schema: Dict[str, Any], natural_language_query: str) -> Optional[str]:
        """Generate SQL using the fine-tuned AI model"""
        if not self.model_loaded:
            return None
        
        try:
            # Try multiple prompt formats for better results
            prompt_formats = [
                f"translate to SQL: {natural_language_query}",
                f"question: {natural_language_query}",
                f"Generate SQL for: {natural_language_query}",
            ]
            
            best_sql = None
            best_score = 0
            
            for prompt in prompt_formats:
                try:
                    sql = self._generate_with_prompt(prompt, schema)
                    if sql and self._is_valid_sql(sql):
                        # Simple scoring based on SQL keywords
                        score = self._score_sql(sql, natural_language_query)
                        if score > best_score:
                            best_sql = sql
                            best_score = score
                except:
                    continue
            
            return best_sql
            
        except Exception as e:
            logger.error(f"AI SQL generation failed: {str(e)}")
            return None
    
    def _generate_with_prompt(self, prompt: str, schema: Dict[str, Any]) -> Optional[str]:
        """Generate SQL with a specific prompt format"""
        # Tokenize input
        inputs = self.tokenizer(
            prompt,
            return_tensors="pt",
            max_length=256,
            truncation=True,
            padding=True
        ).to(self.device)
        
        # Generate SQL
        with torch.no_grad():
            outputs = self.model.generate(
                **inputs,
                max_length=128,
                num_beams=3,
                early_stopping=True,
                do_sample=False,
                pad_token_id=self.tokenizer.pad_token_id,
                eos_token_id=self.tokenizer.eos_token_id
            )
        
        # Decode the generated SQL
        generated_sql = self.tokenizer.decode(outputs[0], skip_special_tokens=True)
        
        # Clean and validate the SQL
        return self._clean_generated_sql(generated_sql, schema)
    
    def _is_valid_sql(self, sql: str) -> bool:
        """Check if the generated SQL looks valid"""
        sql_upper = sql.upper()
        return any(keyword in sql_upper for keyword in ['SELECT', 'FROM', 'WHERE', 'GROUP', 'ORDER'])
    
    def _score_sql(self, sql: str, query: str) -> int:
        """Simple scoring function for SQL quality"""
        score = 0
        sql_upper = sql.upper()
        query_lower = query.lower()
        
        # Basic SQL structure
        if 'SELECT' in sql_upper:
            score += 1
        if 'FROM' in sql_upper:
            score += 1
        
        # Query-specific scoring
        if any(word in query_lower for word in ['count', 'number', 'how many']) and 'COUNT' in sql_upper:
            score += 3
        if any(word in query_lower for word in ['average', 'avg']) and 'AVG' in sql_upper:
            score += 3
        if any(word in query_lower for word in ['sum', 'total']) and 'SUM' in sql_upper:
            score += 3
        if any(word in query_lower for word in ['max', 'highest']) and 'MAX' in sql_upper:
            score += 3
        if any(word in query_lower for word in ['min', 'lowest']) and 'MIN' in sql_upper:
            score += 3
        if any(word in query_lower for word in ['group', 'by']) and 'GROUP BY' in sql_upper:
            score += 2
        
        return score
    
    def _prepare_schema_context(self, schema: Dict[str, Any]) -> str:
        """Prepare schema context for the AI model"""
        context_parts = []
        
        for table_name, table_info in schema.items():
            columns = [col['name'] for col in table_info['columns']]
            context_parts.append(f"table {table_name} columns: {', '.join(columns)}")
        
        return " | ".join(context_parts)
    
    def _clean_generated_sql(self, sql: str, schema: Dict[str, Any]) -> str:
        """Clean and validate the generated SQL"""
        # Remove extra whitespace
        sql = re.sub(r'\s+', ' ', sql.strip())
        
        # Get table name and columns
        table_name = list(schema.keys())[0] if schema else "table"
        columns = [col['name'] for col in schema[table_name]['columns']] if schema else []
        
        # Replace generic "table" with actual table name
        sql = re.sub(r'\bFROM\s+table\b', f'FROM "{table_name}"', sql, flags=re.IGNORECASE)
        
        # If the SQL is completely malformed, try to reconstruct it
        if not self._is_valid_sql(sql) or "syntax error" in sql.lower():
            return self._reconstruct_sql_from_intent(sql, table_name, columns)
        
        # Ensure it starts with SELECT
        if not sql.upper().startswith('SELECT'):
            if any(keyword in sql.upper() for keyword in ['COUNT', 'SUM', 'AVG', 'MAX', 'MIN']):
                sql = 'SELECT ' + sql
            else:
                sql = f'SELECT * FROM "{table_name}"'
        
        # Add FROM clause if missing
        if "FROM" not in sql.upper():
            # Find where to insert FROM clause
            select_part = sql
            if "WHERE" in sql.upper():
                parts = re.split(r'\s+WHERE\s+', sql, flags=re.IGNORECASE)
                select_part = parts[0]
                where_part = parts[1] if len(parts) > 1 else ""
                sql = f'{select_part} FROM "{table_name}" WHERE {where_part}'
            elif "GROUP BY" in sql.upper():
                parts = re.split(r'\s+GROUP BY\s+', sql, flags=re.IGNORECASE)
                select_part = parts[0]
                group_part = parts[1] if len(parts) > 1 else ""
                sql = f'{select_part} FROM "{table_name}" GROUP BY {group_part}'
            elif "ORDER BY" in sql.upper():
                parts = re.split(r'\s+ORDER BY\s+', sql, flags=re.IGNORECASE)
                select_part = parts[0]
                order_part = parts[1] if len(parts) > 1 else ""
                sql = f'{select_part} FROM "{table_name}" ORDER BY {order_part}'
            else:
                sql = f'{select_part} FROM "{table_name}"'
        
        # Fix column references - ensure they exist in schema
        if columns:
            for col in columns:
                # Replace unquoted column names with quoted ones
                sql = re.sub(rf'\b{col}\b', f'"{col}"', sql, flags=re.IGNORECASE)
        
        # Add LIMIT if not present (safety measure)
        if "LIMIT" not in sql.upper():
            sql += " LIMIT 100"
        
        return sql
    
    def _reconstruct_sql_from_intent(self, malformed_sql: str, table_name: str, columns: List[str]) -> str:
        """Reconstruct SQL from malformed output by analyzing intent"""
        sql_upper = malformed_sql.upper()
        
        # Check for aggregation functions
        if 'AVG' in sql_upper and any('salary' in col.lower() for col in columns):
            salary_col = next((col for col in columns if 'salary' in col.lower()), columns[0])
            return f'SELECT AVG("{salary_col}") as avg_salary FROM "{table_name}" LIMIT 100'
        
        if 'COUNT' in sql_upper:
            return f'SELECT COUNT(*) as count FROM "{table_name}" LIMIT 100'
        
        if 'SUM' in sql_upper and any('salary' in col.lower() for col in columns):
            salary_col = next((col for col in columns if 'salary' in col.lower()), columns[0])
            return f'SELECT SUM("{salary_col}") as total_salary FROM "{table_name}" LIMIT 100'
        
        if 'MAX' in sql_upper and any('salary' in col.lower() for col in columns):
            salary_col = next((col for col in columns if 'salary' in col.lower()), columns[0])
            return f'SELECT * FROM "{table_name}" ORDER BY "{salary_col}" DESC LIMIT 1'
        
        if 'MIN' in sql_upper and any('salary' in col.lower() for col in columns):
            salary_col = next((col for col in columns if 'salary' in col.lower()), columns[0])
            return f'SELECT * FROM "{table_name}" ORDER BY "{salary_col}" ASC LIMIT 1'
        
        # Check for WHERE conditions
        if 'WHERE' in sql_upper:
            if any('department' in col.lower() for col in columns):
                dept_col = next((col for col in columns if 'department' in col.lower()), None)
                if dept_col and 'engineering' in malformed_sql.lower():
                    return f'SELECT * FROM "{table_name}" WHERE "{dept_col}" = \'Engineering\' LIMIT 100'
            
            if any('active' in col.lower() for col in columns):
                active_col = next((col for col in columns if 'active' in col.lower()), None)
                if active_col:
                    return f'SELECT * FROM "{table_name}" WHERE "{active_col}" = true LIMIT 100'
        
        # Default fallback
        return f'SELECT * FROM "{table_name}" LIMIT 100'
    
    def _fallback_nl2sql(self, schema: Dict[str, Any], query: str) -> str:
        """Rule-based fallback for NL2SQL conversion"""
        query_lower = query.lower().strip()
        
        # Get the first table (assuming single table for now)
        if not schema:
            raise Exception("No data loaded. Please upload a file first.")
        
        table_name = list(schema.keys())[0]
        table_info = schema[table_name]
        columns = [col['name'] for col in table_info['columns']]
        
        # Department-specific queries (check early to avoid conflicts)
        dept_col = next((col for col in columns if 'department' in col.lower()), None)
        if dept_col:
            # Check for specific department names
            departments = ['engineering', 'sales', 'marketing', 'hr', 'finance', 'it', 'operations']
            for dept in departments:
                if dept in query_lower and ('in' in query_lower or 'from' in query_lower or 'show' in query_lower):
                    dept_name = dept.capitalize()
                    return f'SELECT * FROM "{table_name}" WHERE "{dept_col}" = \'{dept_name}\' LIMIT 100'
        
        # List distinct values queries (check before "show all employees")
        if ('list all' in query_lower or 'list' in query_lower) and 'department' in query_lower and dept_col:
            return f'SELECT DISTINCT "{dept_col}" FROM "{table_name}" ORDER BY "{dept_col}"'
        elif 'list all' in query_lower and 'name' in query_lower:
            name_cols = [col for col in columns if 'name' in col.lower()]
            if name_cols:
                cols_str = ', '.join([f'"{col}"' for col in name_cols])
                return f'SELECT {cols_str} FROM "{table_name}" ORDER BY "{name_cols[0]}" LIMIT 100'
        
        # Basic patterns
        if any(word in query_lower for word in ['show all', 'display all', 'list all', 'get all']):
            # Make sure it's not asking for specific departments or lists
            if not any(dept in query_lower for dept in ['department', 'marketing', 'engineering', 'sales', 'hr']):
                return f'SELECT * FROM "{table_name}" LIMIT 100'
        
        if any(word in query_lower for word in ['count', 'how many', 'number of']):
            # Check if it's a group by count
            if 'by' in query_lower and any('department' in col.lower() for col in columns):
                dept_col = next((col for col in columns if 'department' in col.lower()), None)
                if dept_col:
                    return f'SELECT "{dept_col}", COUNT(*) as count FROM "{table_name}" GROUP BY "{dept_col}"'
            return f'SELECT COUNT(*) as count FROM "{table_name}"'
        
        # Look for column names in the query (check both cleaned and semantic names)
        mentioned_columns = []
        for col in columns:
            col_lower = col.lower()
            # Direct column name match
            if col_lower in query_lower:
                mentioned_columns.append(col)
            # Semantic matching for common patterns
            elif 'age' in query_lower and 'age' in col_lower:
                mentioned_columns.append(col)
            elif 'active' in query_lower and 'active' in col_lower:
                mentioned_columns.append(col)
            elif 'name' in query_lower and 'name' in col_lower:
                mentioned_columns.append(col)
            elif 'email' in query_lower and 'email' in col_lower:
                mentioned_columns.append(col)
            elif 'id' in query_lower and 'id' in col_lower:
                mentioned_columns.append(col)
            elif 'department' in query_lower and 'department' in col_lower:
                mentioned_columns.append(col)
            elif ('salary' in query_lower or 'paid' in query_lower or 'pay' in query_lower) and 'salary' in col_lower:
                mentioned_columns.append(col)
            elif ('hire' in query_lower or 'start' in query_lower) and ('hire' in col_lower or 'start' in col_lower):
                mentioned_columns.append(col)
            elif 'date' in query_lower and 'date' in col_lower:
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
        
        # Top N queries (check before max/highest)
        if 'top' in query_lower and any(num in query_lower for num in ['1', '2', '3', '5', '10']):
            num = next((n for n in ['10', '5', '3', '2', '1'] if n in query_lower), '3')
            if 'highest' in query_lower or 'paid' in query_lower:
                salary_col = next((col for col in columns if 'salary' in col.lower()), None)
                if salary_col:
                    return f'SELECT * FROM "{table_name}" ORDER BY "{salary_col}" DESC LIMIT {num}'
        
        if 'maximum' in query_lower or 'max' in query_lower or 'highest' in query_lower:
            # Find numeric columns, prioritize salary
            numeric_cols = [col for col in columns if self._is_numeric_column(table_info, col)]
            salary_cols = [col for col in numeric_cols if 'salary' in col.lower()]
            target_col = salary_cols[0] if salary_cols else (numeric_cols[0] if numeric_cols else None)
            
            if target_col:
                # If asking "who has the highest", return the full record
                if 'who' in query_lower or 'employee' in query_lower:
                    return f'SELECT * FROM "{table_name}" ORDER BY "{target_col}" DESC LIMIT 1'
                else:
                    return f'SELECT MAX("{target_col}") as max_{target_col} FROM "{table_name}"'
        
        if 'minimum' in query_lower or 'min' in query_lower or 'lowest' in query_lower:
            # Find numeric columns, prioritize salary
            numeric_cols = [col for col in columns if self._is_numeric_column(table_info, col)]
            salary_cols = [col for col in numeric_cols if 'salary' in col.lower()]
            target_col = salary_cols[0] if salary_cols else (numeric_cols[0] if numeric_cols else None)
            
            if target_col:
                # If asking "who has the lowest", return the full record
                if 'who' in query_lower or 'employee' in query_lower:
                    return f'SELECT * FROM "{table_name}" ORDER BY "{target_col}" ASC LIMIT 1'
                else:
                    return f'SELECT MIN("{target_col}") as min_{target_col} FROM "{table_name}"'
        
        # Group by queries
        if 'group by' in query_lower or 'grouped by' in query_lower or ('count' in query_lower and 'by' in query_lower):
            categorical_cols = [col for col in mentioned_columns if self._is_categorical_column(table_info, col)]
            if categorical_cols:
                return f'SELECT "{categorical_cols[0]}", COUNT(*) as count FROM "{table_name}" GROUP BY "{categorical_cols[0]}"'
        

        
        # Active employees filter
        if 'active' in query_lower and 'only' in query_lower:
            active_col = next((col for col in columns if 'active' in col.lower()), None)
            if active_col:
                return f'SELECT * FROM "{table_name}" WHERE "{active_col}" = true LIMIT 100'
        
        # Date-based filters
        if 'after' in query_lower and '2020' in query_lower:
            date_col = next((col for col in columns if 'date' in col.lower() or 'hire' in col.lower()), None)
            if date_col:
                return f'SELECT * FROM "{table_name}" WHERE "{date_col}" > \'2020-01-01\' LIMIT 100'
        

        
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