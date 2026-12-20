<div align="center">

# DataQuery AI

**Privacy-first, zero-npm Flask + DuckDB analytics with any AI provider**

*Upload CSV / Excel files · Auto-detect cross-table relationships · Connect Ollama, llama.cpp, vLLM, or any OpenAI-compatible API · Offline interactive SVG charts · 100% managed with `uv`*

[![Version](https://img.shields.io/badge/Version-0.3.0-0A84FF?style=for-the-badge)](pyproject.toml)
[![License: BSL-1.0](https://img.shields.io/badge/License-BSL--1.0-30D158?style=for-the-badge)](LICENSE)
[![Python 3.10+](https://img.shields.io/badge/Python-3.10%2B-3776AB?style=for-the-badge&logo=python&logoColor=white)](pyproject.toml)
[![uv](https://img.shields.io/badge/Managed%20with-uv-DE5FE9?style=for-the-badge)](https://docs.astral.sh/uv/)
[![Flask](https://img.shields.io/badge/Web-Flask-111827?style=for-the-badge&logo=flask&logoColor=white)](https://flask.palletsprojects.com/)
[![DuckDB](https://img.shields.io/badge/Engine-DuckDB-FFF000?style=for-the-badge&logo=duckdb&logoColor=black)](https://duckdb.org/)

</div>

---

## Screenshots

### Data Schema & Auto-Detected Cross-Table Relationships
![DataQuery AI Schema and Relationships](docs/screenshots/schema-relationships.jpg)

### Natural Language to DuckDB SQL & Table Results
![DataQuery AI Query and Table Results](docs/screenshots/query-table-results.jpg)

### Interactive Charts & Exports
![DataQuery AI Chart View](docs/screenshots/query-plotly-chart.jpg)

---

## Why v0.3.0?

- **Zero npm / Zero Node / Zero Electron:** Pure Python **Flask** serves the entire Liquid Glass Dark/Light UI and offline interactive SVG chart engine (zero external CDNs, zero build step).
- **Zero Hardcoded ML Models:** No bundled PyTorch/Transformers downloads. Open the **AI Provider** tab in the app to plug in whichever backend you already have:
  - **Built-in Rules** — zero-setup DuckDB NL2SQL engine (always available offline)
  - **Ollama** — `http://127.0.0.1:11434` (`/api/tags` & `/api/generate`)
  - **llama.cpp** — `http://127.0.0.1:8080/v1` (OpenAI-compatible `llama-server`)
  - **vLLM** — `http://127.0.0.1:8001/v1` (OpenAI-compatible)
  - **Custom OpenAI-Compatible** — LM Studio, LocalAI, OpenRouter, Groq, Together, OpenAI, etc.
  - Optional **API key** (saved locally in gitignored `config/provider.json`, always masked in API responses), live **Fetch Models**, and **Test Connection** with latency readout.
- **1-Shot DuckDB Self-Repair:** Every LLM-generated query is validated with `EXPLAIN`; if DuckDB reports an error, the error is fed back to the provider for one automatic repair pass before falling back safely.
- **Materialized DuckDB Tables & Read-Only Guard:** Uploaded CSV/XLSX/multi-sheet XLS files become real `BASE TABLE` objects with collision-safe names and strict read-only SQL validation (blocks DDL/DML/`ATTACH`/`COPY`/`PRAGMA`/multi-statement injection).

---

## Project Structure

```text
DataQuery_AI/
├── app.py                  # Flask server (:5000), UI & REST API
├── data_manager.py         # Materialized DuckDB sessions, SQL guard, FK detection
├── ai_engine.py            # Universal AI provider config + DuckDB NL2SQL engine
├── templates/
│   └── index.html          # Liquid Glass Dark/Light single-page UI
├── static/
│   ├── css/style.css       # Adaptive dark obsidian / light blueprint design system
│   └── js/
│       ├── charts.js       # 100% offline interactive SVG charts (Bar, Line, Scatter, Donut)
│       └── app.js          # Upload, SchemaEditor, SQL Editor, AI Provider UI, CSV/JSON export
├── tests/
│   └── test_dataquery.py   # Pytest suite (SQL guard, DuckDB, providers, Flask E2E)
├── docs/screenshots/       # README UI screenshots
├── pyproject.toml          # Single source of truth for dependencies (uv)
└── requirements.txt        # Synced core dependencies
```

---

## Quick Start (`uv`)

```bash
# 1. Install dependencies (creates .venv automatically)
uv sync --extra dev

# 2. Launch Flask app
uv run python app.py
```

Open **`http://127.0.0.1:5000`** in your browser.

### Optional Environment Variables

```bash
DATAQUERY_HOST=127.0.0.1
DATAQUERY_PORT=5000
DATAQUERY_PROVIDER=ollama          # rules | ollama | llamacpp | vllm | openai_compatible
DATAQUERY_BASE_URL=http://127.0.0.1:11434
DATAQUERY_MODEL=qwen2.5-coder:7b
DATAQUERY_API_KEY=                 # optional; never committed to git
```

### Run Tests

```bash
uv run pytest -v
```

---

## REST API Overview

| Method | Endpoint | Description |
| :--- | :--- | :--- |
| `GET` | `/health` | Health check & active provider |
| `GET` | `/api/provider` | Current provider config (API key masked) & presets |
| `PUT` | `/api/provider` | Save & activate provider configuration |
| `POST` | `/api/provider/test` | Test connectivity and report latency + available models |
| `POST` | `/api/provider/models` | Fetch available models from the selected provider |
| `POST` | `/api/sessions` | Create an isolated DuckDB session |
| `DELETE` | `/api/sessions/<id>` | Close session and delete its DuckDB directory |
| `POST` | `/api/sessions/<id>/upload` | Upload CSV / XLSX / XLS (materializes DuckDB tables) |
| `GET` | `/api/sessions/<id>/schema` | Schema, row counts, sample rows & FK relationships |
| `PUT` | `/api/sessions/<id>/schema` | Persist user-edited column semantic types & descriptions |
| `DELETE` | `/api/sessions/<id>/tables/<name>` | Drop a table from the active session |
| `POST` | `/api/sessions/<id>/query` | Run NL2SQL (or direct `sql_override`) |
| `POST` | `/api/sessions/<id>/sql` | Execute read-only DuckDB SQL directly |

---

## License

Licensed under the **Boost Software License - Version 1.0 (BSL-1.0)** — see [LICENSE](LICENSE).

> Copyright © 2025–2026 **Rokala Krishna** ([KaiserGrid](https://github.com/KaiserGrid))
