# Feavibe

Open any local Git repository and understand what it does in minutes. Feavibe is
an intelligent dashboard (not an IDE) that automatically analyzes a project and
explains it through business features, architecture, technology stack, statistics,
and natural-language search — without you reading a single line of source code.

- Frontend: React + TypeScript + Tailwind CSS (Vite)
- Backend: FastAPI + Python
- Storage: SQLite (metadata) + embedded Qdrant (semantic search)
- Embeddings: local `fastembed` model (no external service)
- AI (optional): Cursor SDK local agent for business-feature discovery — the app works fully without it

Everything is zero-config: no databases to install, no manual indexing, no setup.
Select a folder and Feavibe analyzes it automatically.

## Prerequisites

- Python 3.11+ (developed on 3.12)
- Node.js 18+

## 1. Start the backend

```bash
cd Backend
python -m venv .venv
# Windows
.venv\Scripts\activate
# macOS/Linux
source .venv/bin/activate

pip install -r requirements.txt
uvicorn app.main:app --host 127.0.0.1 --port 8000
```

The SQLite database and Qdrant store are created automatically under `Backend/data/`.
On the first analysis, the local embedding model is downloaded and cached (one-time).

### Optional: enable AI-powered feature discovery

Copy `Backend/.env.example` to `Backend/.env` and set `CURSOR_API_KEY` from
[Cursor Dashboard → API Keys](https://cursor.com/dashboard/api).
Without a key, Feavibe uses fast built-in heuristics for feature detection.

SDK runs use the same billing as Cursor IDE agents. Large repos may take several minutes.

**Read-only by default:** Cursor agents run in plan (ask-style) mode and cannot create,
edit, or delete files in your project. Feavibe verifies the workspace is unchanged after
each agent turn.

## 2. Start the frontend

```bash
cd frontend
npm install
npm run dev
```

Open the printed URL (e.g. http://localhost:5173). The Vite dev server proxies
`/api` to the backend on port 8000.

## Using Feavibe

1. Click **Open a project** and browse to a local repository (or paste a path).
2. Watch the automatic analysis progress.
3. Explore the **Dashboard** (summary, architecture, features, tech stack, stats),
   browse **Features**, view the **Architecture**, and use natural-language **Search**.
4. Adjust per-project **Settings** (name, ignored folders/files) and re-analyze.

## How it works

```
Repository ──► Scanner ──► Language Analyzers (Python, JS/TS)
                              │
                              ├─► Tech / framework detection
                              ├─► Business feature discovery (Cursor SDK or heuristics)
                              ├─► Statistics
                              └─► Embeddings ──► Qdrant (semantic search)
                                        │
                                     SQLite  ◄── FastAPI ◄── React dashboard
```

## Extending language support

Analyzers are pluggable. To add a language:

1. Create `Backend/app/analysis/analyzers/<lang>_analyzer.py` implementing the
   `LanguageAnalyzer` interface in `app/analysis/base.py`.
2. Register it in `app/analysis/registry.py`.

No other part of the pipeline needs to change.

## Project layout

```
Feavibe/
├── Backend/
│   └── app/
│       ├── analysis/        # scanner, analyzers, detectors, orchestrator, search
│       ├── api/v1/endpoints # projects, fs, analysis, dashboard, features, search, settings
│       ├── core/            # config + SQLite/SQLAlchemy
│       ├── models/          # SQLAlchemy models
│       └── main.py
└── frontend/
    └── src/
        ├── components/      # layout + reusable UI
        ├── pages/           # Dashboard, Features, Architecture, Search, Settings, ...
        └── lib/             # api client + types
```
