# DataQuery AI Backend

The backend engine for DataQuery AI, built with FastAPI and designed for local data processing.

## Features

- **FastAPI REST API** for frontend communication
- **DuckDB** for fast local data processing
- **AI-powered schema inference** using local models
- **Natural language to SQL** conversion
- **Session-based data isolation**
- **Privacy-first design** - no data leaves your machine

## Development Setup

### Prerequisites

- Python 3.10 or higher
- pip or poetry for package management

### Installation

1. Install dependencies:
```bash
pip install -e .
```

2. Run the development server:
```bash
python main.py
```

The API will be available at `http://127.0.0.1:8000`

### API Documentation

Once running, visit:
- Interactive docs: `http://127.0.0.1:8000/docs`
- ReDoc: `http://127.0.0.1:8000/redoc`

## Building for Production

### Create Standalone Executable

```bash
# Install PyInstaller
pip install pyinstaller

# Build the executable
python build.py
```

This creates a standalone executable in the `dist/` directory that includes:
- Python runtime
- All dependencies
- AI models (when added)

### Build Configuration

The build process is configured in:
- `build.spec` - PyInstaller specification
- `build.py` - Build automation script

## API Endpoints

### Health Check
- `GET /health` - Check if the backend is running

### Session Management
- `POST /sessions` - Create a new data session
- `DELETE /sessions/{session_id}` - Delete a session

### Data Operations
- `POST /sessions/{session_id}/upload` - Upload CSV/XLSX file
- `GET /sessions/{session_id}/schema` - Get inferred data schema
- `POST /sessions/{session_id}/query` - Execute natural language query

## Architecture

```
backend/
├── main.py              # FastAPI application entry point
├── data_manager.py      # Data ingestion and DuckDB management
├── ai_engine.py         # AI-powered schema inference and NL2SQL
├── build.py            # Build automation script
├── build.spec          # PyInstaller configuration
└── pyproject.toml      # Python project configuration
```

## Data Flow

1. **Session Creation**: Each user interaction creates an isolated session
2. **File Upload**: CSV/XLSX files are parsed and loaded into DuckDB
3. **Schema Inference**: AI analyzes data structure and suggests types
4. **Query Processing**: Natural language queries are converted to SQL
5. **Result Delivery**: Query results are returned as JSON

## Security & Privacy

- All data processing happens locally
- No external API calls for data processing
- Session isolation prevents data leakage
- Automatic cleanup of temporary files
- No persistent storage of user data

## Performance

- **DuckDB**: Optimized for analytical queries
- **Local Processing**: No network latency
- **Memory Efficient**: Streaming data processing
- **Fast Startup**: Lightweight AI models

## Troubleshooting

### Common Issues

1. **Port 8000 already in use**
   ```bash
   # Change port in main.py or kill existing process
   lsof -ti:8000 | xargs kill -9
   ```

2. **Missing dependencies**
   ```bash
   pip install -e .
   ```

3. **Build failures**
   ```bash
   # Clean and rebuild
   rm -rf build/ dist/
   python build.py
   ```

### Logs

The backend logs to stdout. In production, redirect to a file:
```bash
./dataquery-ai-backend > backend.log 2>&1
```