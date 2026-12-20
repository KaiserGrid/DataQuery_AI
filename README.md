<div align="center">

# DataQuery AI

**Privacy-first, local-only desktop analytics powered by DuckDB & pluggable NL2SQL**

*Upload CSV / Excel files · Auto-detect cross-table relationships · Query in plain English or editable DuckDB SQL · Interactive Plotly charts · Zero cloud dependency*

[![Version](https://img.shields.io/badge/Version-0.2.0-0A84FF?style=for-the-badge)](backend/pyproject.toml)
[![License: BSL-1.0](https://img.shields.io/badge/License-BSL--1.0-30D158?style=for-the-badge)](LICENSE)
[![Python 3.10+](https://img.shields.io/badge/Python-3.10%2B-3776AB?style=for-the-badge&logo=python&logoColor=white)](backend/pyproject.toml)
[![uv](https://img.shields.io/badge/Managed%20with-uv-DE5FE9?style=for-the-badge)](https://docs.astral.sh/uv/)
[![DuckDB](https://img.shields.io/badge/Engine-DuckDB-FFF000?style=for-the-badge&logo=duckdb&logoColor=black)](https://duckdb.org/)
[![Electron + React](https://img.shields.io/badge/Desktop-Electron%20%2B%20React-47848F?style=for-the-badge&logo=electron&logoColor=white)](frontend/package.json)

</div>

---

## Screenshots

### Data Schema & Auto-Detected Cross-Table Relationships
![DataQuery AI Schema and Relationships](docs/screenshots/schema-relationships.jpg)

### Natural Language to DuckDB SQL & Interactive Table Results
![DataQuery AI Query and Table Results](docs/screenshots/query-table-results.jpg)

### Live Plotly Visualization (Bar, Line, Scatter & Donut/Pie)
![DataQuery AI Plotly Chart](docs/screenshots/query-plotly-chart.jpg)

---

## Key Features

- **100% Local & Air-Gapped:** Every file, database, query, and chart stays on your machine inside an isolated per-session DuckDB file (`backend/sessions/<uuid>/data.duckdb`).
- **Materialized DuckDB Tables:** CSV, XLSX, and multi-sheet XLS uploads are persisted as real `BASE TABLE` objects with SQL-safe, deduplicated column names and collision-safe table naming (`_2`, `_3`, ...).
- **Automatic Relationship Detection:** Discovers likely join keys across uploaded tables (shared `id` / `*_id` / `*_key` / `*_code` columns and FK naming conventions) for multi-table `INNER JOIN` queries.
- **Pluggable NL2SQL Engine:**
  1. **Local Ollama (optional):** Auto-detects `http://127.0.0.1:11434`, sends full schema + relationships, and runs a **1-shot DuckDB `EXPLAIN` validation & self-repair retry loop**.
  2. **Local T5 / Transformers (optional `--extra ml`):** Runs schema-aware seq2seq models from `./models/`.
  3. **ONNX Runtime detection hook (optional `--extra onnx`):** Reports detected `*.onnx` models via `/engine/status`.
  4. **Upgraded DuckDB Rule Engine (zero extra deps):** Schema-aware table selection, data-grounded categorical value matching, numeric/date filters, `AVG` / `SUM` / `MEDIAN` / `COUNT` / `MIN` / `MAX` / `GROUP BY` / `DISTINCT` / `TOP N`, and multi-table `INNER JOIN`.
- **Read-Only SQL Safety Guard:** Strips comments and string literals before permitting only single `SELECT`, `WITH`, `EXPLAIN`, `DESCRIBE`, `SHOW`, or `SUMMARIZE` statements; blocks `DROP`, `DELETE`, `INSERT`, `UPDATE`, `ALTER`, `CREATE`, `ATTACH`, `COPY`, `PRAGMA`, and multi-statement `;` injection.
- **Inline SQL Editor & Re-run:** Inspect, tweak, copy, and re-run generated DuckDB SQL directly in the chat view with execution latency (`ms`) and active provider badges.
- **Liquid Glass Dark / Light UI & Plotly Charts:** Adaptive dark obsidian / light blueprint themes, interactive `react-plotly.js` charts (Bar, Line, Scatter, Pie/Donut), and one-click **CSV / JSON** export.

---

## Architecture

```text
DataQuery_AI/
├── backend/
│   ├── main.py              # FastAPI server (:8000), strict CORS, REST API
│   ├── data_manager.py      # Materialized DuckDB sessions, SQL guard, FK detection
│   ├── ai_engine.py         # Pluggable NL2SQL (Ollama / T5 / ONNX / DuckDB rules)
│   ├── pyproject.toml       # Single source of truth for Python deps (uv)
│   ├── requirements.txt     # Synced core runtime deps
│   ├── build.py / build.spec# PyInstaller standalone packaging
│   └── tests/
│       └── test_dataquery.py# 17 pytest unit & FastAPI integration tests
├── frontend/
│   ├── electron/            # Electron main process (/health polling) & preload
│   └── src/
│       ├── components/      # Upload, SchemaEditor, ChatInterface, ResultsDisplay, Sidebar
│       ├── services/api.js  # Axios API client
│       └── store/appStore.js# Zustand state (persisted theme, sidebar, onboarding)
├── docs/screenshots/        # README UI screenshots
└── start_dev.py             # uv-first dev launcher for backend + frontend
```

---

## Quick Start (Recommended: `uv`)

### Prerequisites
- [uv](https://docs.astral.sh/uv/) (manages Python 3.10+ automatically)
- Node.js 18+ and npm

### 1. Install Dependencies

```bash
# Backend (core + pytest/ruff dev tools)
cd backend
uv sync --extra dev

# Optional: enable local T5 / Transformers models
# uv sync --extra dev --extra ml

# Optional: enable ONNX Runtime
# uv sync --extra dev --extra onnx

# Frontend
cd ../frontend
npm install
```

### 2. Run in Development

```bash
# From repo root — starts FastAPI backend (via uv) + Vite frontend
uv run --project backend python start_dev.py
```

- **Backend API:** `http://127.0.0.1:8000` (Swagger UI at `/docs`)
- **Frontend Dev:** `http://localhost:5173`

Or run Electron + Vite together:

```bash
cd frontend
npm run electron:dev
```

*(Note: Electron expects `dataquery-ai-backend.exe` / `dataquery-ai-backend` in `backend/dist/` for packaged production builds.)*

### 3. Run Tests

```bash
cd backend
uv run pytest -v
```

---

## Optional: Local LLM via Ollama

DataQuery AI works out of the box with zero extra downloads using its built-in DuckDB rule engine. To upgrade NL2SQL accuracy completely offline with Ollama:

```bash
ollama serve
ollama pull qwen2.5-coder:7b   # or any local SQL-capable model
```

Restart the backend — it auto-detects Ollama at `http://127.0.0.1:11434` (override with `OLLAMA_BASE_URL` and `OLLAMA_MODEL`).

---

## API Overview

| Method | Endpoint | Description |
| :--- | :--- | :--- |
| `GET` | `/health` | Backend health check & active NL2SQL provider |
| `GET` | `/engine/status` | Detailed availability for Ollama, T5, ONNX, and rules |
| `POST` | `/sessions` | Create an isolated DuckDB session |
| `POST` | `/sessions/{id}/upload` | Upload CSV / XLSX / XLS (materializes DuckDB tables) |
| `GET` | `/sessions/{id}/schema` | Inferred schema, row counts, sample rows & FK relationships |
| `PUT` | `/sessions/{id}/schema` | Persist user-edited column semantic types & descriptions |
| `DELETE` | `/sessions/{id}/tables/{name}` | Drop a table from the active session |
| `POST` | `/sessions/{id}/query` | Execute NL2SQL query (or pass `sql_override`) |
| `POST` | `/sessions/{id}/sql` | Execute read-only DuckDB SQL directly |
| `DELETE` | `/sessions/{id}` | Close session and delete its DuckDB directory |

---

## License

Licensed under the **Boost Software License - Version 1.0 (BSL-1.0)** — see the [LICENSE](LICENSE) file for details.

> Copyright © 2025–2026 **Rokala Krishna** ([KaiserGrid](https://github.com/KaiserGrid))
