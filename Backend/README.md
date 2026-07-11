# Feavibe Backend

FastAPI service that analyzes a local Git repository and serves the results to the
Feavibe dashboard. Uses SQLite for metadata and an embedded Qdrant store for
semantic search. Optional business-feature discovery via the Cursor Python SDK.

## Setup

```bash
python -m venv .venv
.venv\Scripts\activate        # Windows
# source .venv/bin/activate   # macOS/Linux
pip install -r requirements.txt
uvicorn app.main:app --host 127.0.0.1 --port 8000
```

SQLite (`data/feavibe.db`) and Qdrant (`data/qdrant/`) are created automatically.
The embedding model is downloaded and cached on first analysis.

## Configuration (all optional)

Copy `.env.example` to `.env`:

- `CURSOR_API_KEY` — enable Cursor SDK business-feature discovery (blank = heuristic-only mode)
- `CURSOR_SDK_MODEL` — agent model (default `composer-2.5`)
- `CURSOR_SDK_TIMEOUT` — per-run timeout in seconds (default `600`)
- `EMBEDDING_MODEL` — local fastembed model (default `BAAI/bge-small-en-v1.5`)

## API (prefix `/api/v1`)

- `GET  /health`
- `GET  /fs/list?path=` — browse folders for project selection
- `POST /projects` — create/select a project by folder path
- `GET  /projects` / `GET /projects/{id}` / `DELETE /projects/{id}`
- `POST /projects/{id}/analyze` — start background analysis
- `GET  /projects/{id}/status` — analysis progress
- `GET  /projects/{id}/dashboard`
- `GET  /projects/{id}/features` / `GET /projects/{id}/features/{slug}`
- `GET  /projects/{id}/search?q=`
- `GET/PUT /projects/{id}/settings`

Interactive docs: http://localhost:8000/docs

## Architecture

`app/analysis/` holds the pipeline: `scanner` → language `analyzers` (registered in
`registry.py`) → `tech_detector`, `cursor_feature_extractor` (or `feature_detector`
fallback), `stats` → `search_index` (fastembed + Qdrant), all driven by `orchestrator.py`.

To add a language, implement `LanguageAnalyzer` (`app/analysis/base.py`) and
register it in `app/analysis/registry.py`.

## Note on `--reload`

Analysis writes to `data/`. If you run uvicorn with `--reload`, exclude the data
directory (`--reload-dir app`) so the file watcher doesn't restart mid-analysis.
