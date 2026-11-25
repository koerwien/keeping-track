# keeping-track

A localhost-only, single-user web app for tracking tasks and projects.

The data is plain text, nothing else: **one flat `nodes/` folder of
`.txt` files — the filesystem is the database, the prose is the tree.**
A node's lines starting with `- ` declare its children, in order; a
child's filename carries its whole ancestry (`learn-rust_build a CLI.txt`
hangs below `learn-rust.txt`). A `_` in a name is doubled in its
filename; stems without an unescaped `_` are roots, and there may be
any number of them. No folders, no indexes, no formats beyond that. The app is just a lens over it.

The repo holds the app; `nodes/` is gitignored — the data lives on
disk, unversioned.

Status: **V1 implemented** — the model lives in [DESIGN.md](DESIGN.md).

## Run

Backend (Python 3.10+):

    cd backend
    python3 -m venv .venv
    .venv/bin/pip install -e '.[dev]'
    .venv/bin/pytest                    # tests — pure filesystem logic
    .venv/bin/python -m keeping_track   # http://127.0.0.1:8000

Frontend (Node 18+):

    cd frontend
    npm install
    npm run dev                         # http://localhost:5173, proxies /api
    npm run build                       # dist/ → served by the backend

The built app is one uvicorn process on http://127.0.0.1:8000 serving the
SPA, the REST API, and the WebSocket push — localhost only, no auth.
App state (last position) sits in `.keeping-track/`: gitignored,
disposable, per-machine.
