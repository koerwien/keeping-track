"""The FastAPI app: REST over the flat forest, WebSocket push, and the
built Vue bundle served from one process (DESIGN.md §4)."""
from __future__ import annotations

import asyncio
import os
from contextlib import asynccontextmanager
from pathlib import Path
from fastapi import FastAPI, HTTPException, WebSocket, WebSocketDisconnect
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
from watchfiles import awatch

from . import forest
from .store import Store

STATUS_VOCAB = forest.STATUS_VOCABULARY


# request bodies — module-level so FastAPI can resolve the annotations
class ProseBody(BaseModel):
    prose: str


class StatusBody(BaseModel):
    status: str | None = None


class CaptureBody(BaseModel):
    parent: str | None = None
    name: str


class MoveBody(BaseModel):
    parent: str | None = None


class StateBody(BaseModel):
    last_position: str | None = None


class NodesDirBody(BaseModel):
    dir: str


class RenameBody(BaseModel):
    name: str


class OrphanBody(BaseModel):
    name: str


def default_nodes_dir() -> Path:
    env = os.environ.get("KEEPING_TRACK_NODES")
    if env:
        return Path(env)
    return Path(__file__).resolve().parents[2] / "nodes"


def default_state_dir() -> Path:
    # a FIXED place, independent of where the forest lives
    return Path(__file__).resolve().parents[2] / ".keeping-track"


def create_app(nodes_dir: Path | None = None, state_dir: Path | None = None) -> FastAPI:
    store = Store(nodes_dir or default_nodes_dir(), state_dir or default_state_dir())
    if nodes_dir is None:
        # the forest's location is a setting, remembered in the state;
        # make sure the current forest is an entry of the forests list
        store.set_nodes_dir(store.get_state()["nodes_dir"])
    # instance token: minted by the kt launcher at every start, so a
    # zombie from a deleted clone can be told apart from this one
    instance = os.environ.get("KT_INSTANCE", "")
    clients: set[WebSocket] = set()

    @asynccontextmanager
    async def lifespan(_: FastAPI):
        app.state.watcher_task = asyncio.create_task(watch_loop())
        yield
        app.state.watcher_task.cancel()

    app = FastAPI(title="keeping-track", lifespan=lifespan)
    app.state.store = store

    async def broadcast(message: dict) -> None:
        for ws in list(clients):
            try:
                await ws.send_json(message)
            except Exception:
                clients.discard(ws)

    async def watch_loop() -> None:
        """External edits become events; the SPA re-renders. One author,
        one machine: last write wins, git is the backstop."""
        async for changes in awatch(store.nodes):
            stems = sorted({
                Path(p).stem
                for _, p in changes
                if Path(p).suffix == ".txt" and Path(p).parent == store.nodes
            })
            if stems:
                await broadcast({"type": "changed", "stems": stems})

    # --- routes ---

    @app.get("/api/home")
    async def home():
        return {
            "roots": store.roots(),
            "nodes_dir": str(store.nodes),
            "instance": instance,
        }

    @app.post("/api/nodes-dir")
    async def set_nodes_dir(body: NodesDirBody):
        resolved = store.set_nodes_dir(body.dir)
        # the file watcher watches the old forest — restart it on the new one
        app.state.watcher_task.cancel()
        app.state.watcher_task = asyncio.create_task(watch_loop())
        await broadcast({"type": "changed", "stems": []})
        return {"dir": resolved}

    @app.delete("/api/nodes-dir")
    async def remove_forest(body: NodesDirBody):
        # forgets the list entry only — the files on disk stay untouched
        try:
            store.remove_forest(body.dir)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc))
        return {"ok": True}

    @app.get("/api/browse")
    async def browse(dir: str | None = None):
        """List the subdirectories of a path — the backend's eyes for the
        settings page's folder navigation. Browsers never reveal absolute
        paths, so the filesystem walk happens here. Absolute paths walk
        anywhere; relative ones resolve against the repo root."""
        if dir:
            path = store.resolve_dir(dir)
        else:
            path = store.nodes  # start in the current forest
        if not path.is_dir():
            raise HTTPException(status_code=400, detail=f"not a directory: {path}")
        try:
            dirs = sorted(e.name for e in path.iterdir() if e.is_dir())
        except OSError:
            dirs = []  # unreadable here; up-navigation still works
        parent = str(path.parent) if path.parent != path else None
        return {"dir": str(path), "parent": parent, "dirs": dirs}

    @app.get("/api/node/{stem}")
    async def get_node(stem: str):
        try:
            return store.read_node(stem)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc))

    @app.post("/api/node/{stem}/resolve")
    async def resolve_node(stem: str):
        try:
            return store.resolve(stem)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc))

    @app.post("/api/node/{stem}/rename")
    async def rename_node(stem: str, body: RenameBody):
        try:
            new_stem = store.rename(stem, body.name)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc))
        await broadcast({"type": "changed", "stems": [stem, new_stem]})
        return {"stem": new_stem}

    @app.post("/api/node/{stem}/preview-diff")
    async def preview_diff(stem: str, body: ProseBody):
        try:
            raw = store.read_raw(stem)
            status, old_prose = (
                forest.split_content(raw) if raw is not None else (None, "")
            )
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc))
        return store.diff_dash_lines(stem, old_prose, body.prose)

    @app.get("/api/node/{stem}/size")
    async def node_size(stem: str):
        try:
            return {"size": store.subtree_size(stem)}
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc))

    @app.put("/api/node/{stem}")
    async def put_node(stem: str, body: ProseBody):
        try:
            store.write_prose(stem, body.prose)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc))
        await broadcast({"type": "changed", "stems": [stem]})
        return store.read_node(stem)

    @app.patch("/api/node/{stem}")
    async def patch_node(stem: str, body: StatusBody):
        if body.status is not None and body.status not in STATUS_VOCAB:
            raise HTTPException(status_code=400, detail="unknown status")
        try:
            store.set_status(stem, body.status)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc))
        await broadcast({"type": "changed", "stems": [stem]})
        return store.read_node(stem)

    @app.post("/api/capture")
    async def capture(body: CaptureBody):
        if not body.name or "/" in body.name or "\\" in body.name:
            raise HTTPException(status_code=400, detail="invalid name")
        try:
            stem, created = store.capture(body.parent, body.name)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc))
        stems = [s for s in (body.parent, stem) if s]
        await broadcast({"type": "changed", "stems": stems})
        return {"stem": stem, "created": created}

    @app.post("/api/node/{stem}/move")
    async def move_node(stem: str, body: MoveBody):
        try:
            new_stem = store.move(stem, body.parent)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc))
        await broadcast({"type": "changed", "stems": [stem, new_stem]})
        return {"stem": new_stem}

    @app.delete("/api/node/{stem}")
    async def delete_node(stem: str):
        try:
            count = store.delete(stem)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc))
        parent = forest.parent_stem(stem)
        stems = [s for s in (parent, stem) if s]
        await broadcast({"type": "changed", "stems": stems})
        return {"ok": True, "deleted": count}

    @app.get("/api/orphans")
    async def get_orphans():
        return {"orphans": store.orphans()}

    @app.post("/api/orphans/sweep")
    async def sweep_orphans():
        count = store.sweep()
        await broadcast({"type": "changed", "stems": []})
        return {"swept": count}

    @app.post("/api/orphans/promote")
    async def promote_orphan(body: OrphanBody):
        try:
            new_stem = store.promote_orphan(body.name)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc))
        await broadcast({"type": "changed", "stems": []})
        return {"stem": new_stem}

    @app.get("/api/state")
    async def get_state():
        return store.get_state()

    @app.put("/api/state")
    async def put_state(body: StateBody):
        lp = body.last_position
        if lp is not None and (not lp or "/" in lp or "\\" in lp):
            raise HTTPException(status_code=400, detail="invalid stem")
        store.set_state(lp)
        return store.get_state()

    @app.websocket("/api/ws")
    async def websocket_endpoint(ws: WebSocket):
        await ws.accept()
        clients.add(ws)
        try:
            while True:
                await ws.receive_text()  # ignored; just hold the connection
        except WebSocketDisconnect:
            pass
        finally:
            clients.discard(ws)

    # serve the built SPA from this same process, localhost only
    dist = Path(__file__).resolve().parents[2] / "frontend" / "dist"
    if dist.is_dir():
        app.mount("/", StaticFiles(directory=dist, html=True), name="static")

    return app


app = create_app()
