"""The FastAPI app: REST over the flat forest, WebSocket push, the built
Vue bundle served from one process (DESIGN.md §4), and the quiet
automatic syncs — settle, close, and shutdown — all gated by the
per-forest auto_sync toggle."""
from __future__ import annotations

import asyncio
import json
import os
from contextlib import asynccontextmanager
from datetime import datetime
from pathlib import Path
from fastapi import FastAPI, HTTPException, Request, WebSocket, WebSocketDisconnect
from fastapi.responses import JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
from watchfiles import awatch

from . import forest, git_sync
from .store import Store, SnapshotStore

STATUS_VOCAB = forest.STATUS_VOCABULARY

# the per-forest toggles the API may flip
PREFERENCE_KEYS = (
    "hide_archived",
    "capture_todo",
    "verbose_merge",
    "child_panel_always_open",
    "tree_view",
    "pin_dragged_nodes",
    "auto_sync",
)

# the automatic syncs, all quiet and all gated by the per-forest
# auto_sync toggle: a settle sync runs SETTLE_DELAY after the last edit
# (one push per editing burst), a close sync CLOSE_GRACE after the last
# browser tab leaves (long enough to ride out a page reload)
SETTLE_DELAY = 240
CLOSE_GRACE = 15

# a read-only fetch now and then keeps the behind count honest; it never
# pulls, commits, or pushes. KT_FETCH_SECONDS exists for tuning and tests.
FETCH_SECONDS = max(30, int(os.environ.get("KT_FETCH_SECONDS", "300")))


# request bodies — module-level so FastAPI can resolve the annotations
class ProseBody(BaseModel):
    prose: str


class StatusBody(BaseModel):
    status: str | None = None


class CaptureBody(BaseModel):
    parent: str | None = None
    name: str
    status: str | None = None


class MoveBody(BaseModel):
    parent: str | None = None


class PreferenceBody(BaseModel):
    active: bool


class StateBody(BaseModel):
    last_position: str | None = None


class TreeRootPositionsBody(BaseModel):
    positions: dict


class TreeEmphasisBody(BaseModel):
    amount: float


class NodesDirBody(BaseModel):
    dir: str


class RemoteBody(BaseModel):
    remote: str | None = None


class CredentialBody(BaseModel):
    username: str
    password: str


class RenameBody(BaseModel):
    name: str


class OrphanBody(BaseModel):
    name: str


class PinnedOrderBody(BaseModel):
    order: list[str]


def default_nodes_dir() -> Path:
    env = os.environ.get("KEEPING_TRACK_NODES")
    if env:
        return Path(env)
    return Path(__file__).resolve().parents[2] / "nodes"


def default_settings_file() -> Path:
    # a FIXED place, independent of where the forest lives
    return Path(__file__).resolve().parents[2] / "settings.json"


def create_app(
    nodes_dir: Path | None = None, settings_file: Path | None = None
) -> FastAPI:
    store = Store(
        nodes_dir or default_nodes_dir(), settings_file or default_settings_file()
    )
    if nodes_dir is None:
        # the forest's location is a setting, remembered in the state;
        # make sure the current forest is an entry of the forests list
        store.set_nodes_dir(store.get_state()["nodes_dir"])
    # instance token: minted by the kt launcher at every start, so a
    # zombie from a deleted clone can be told apart from this one
    instance = os.environ.get("KT_INSTANCE", "")
    clients: set[WebSocket] = set()
    # the last automatic sync's result — surfaced in the sync status,
    # never alerted; a restart forgets it (the startup pull happens anyway)
    auto_sync_result: dict = {}
    # fire-and-forget jobs: the set keeps each task alive until it is
    # done (an unreferenced task can be collected mid-flight)
    background_jobs: set[asyncio.Task] = set()
    # one git sync at a time: the quiet automatic ones must never race
    # an explicit sync or reset for the index
    sync_lock = asyncio.Lock()
    settle_task: asyncio.Task | None = None
    close_task: asyncio.Task | None = None

    @asynccontextmanager
    async def lifespan(_: FastAPI):
        app.state.watcher_task = asyncio.create_task(watch_loop())
        app.state.pull_task = asyncio.create_task(startup_pull())
        app.state.fetch_task = asyncio.create_task(fetch_loop())
        yield
        for task in (app.state.watcher_task, app.state.pull_task, app.state.fetch_task):
            task.cancel()
        # the machine is going down, or the launcher is stopping us: one
        # last quiet sync, bounded by how long the OS gives us
        if settle_task is not None:
            settle_task.cancel()
        cancel_close_sync()
        await run_auto_sync("shutdown")

    app = FastAPI(title="keeping-track", lifespan=lifespan)
    app.state.store = store

    @app.exception_handler(ValueError)
    async def value_error_to_400(_: Request, exc: ValueError) -> JSONResponse:
        """The store raises ValueError for user-input errors; one handler
        turns that into a 400, so no endpoint repeats the try/except."""
        return JSONResponse(status_code=400, content={"detail": str(exc)})

    @app.exception_handler(git_sync.SyncError)
    async def sync_error_to_400(_: Request, exc: git_sync.SyncError) -> JSONResponse:
        """Git failures travel to the UI as loud 400s, never silent skips."""
        return JSONResponse(status_code=400, content={"detail": str(exc)})

    async def broadcast(message: dict) -> None:
        for ws in list(clients):
            try:
                await ws.send_json(message)
            except Exception:
                clients.discard(ws)

    def run_in_background(coro) -> None:
        """Fire-and-forget, off the request: the response returns now."""
        job = asyncio.create_task(coro)
        background_jobs.add(job)
        job.add_done_callback(background_jobs.discard)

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
            schedule_settle_sync()

    async def startup_pull() -> None:
        """Pull the current forest on launch, off the event loop. A pull
        that brings changes tells the open views to re-read."""
        try:
            result = await asyncio.to_thread(git_sync.startup_pull, store)
        except Exception:
            return  # a bad remote must not stop the app from starting
        if result.get("pulled"):
            await broadcast({"type": "changed", "stems": []})

    async def fetch_loop() -> None:
        """Refresh the remote-tracking refs now and then, so settings can
        say how far the forest is behind. Fetch only: nothing is pulled,
        committed, or pushed behind the user's back."""
        last_behind = 0
        while True:
            await asyncio.sleep(FETCH_SECONDS)
            try:
                state = await asyncio.to_thread(git_sync.fetch, store)
            except Exception:
                continue  # an unreachable remote stays quiet until asked
            behind = int(state.get("behind") or 0)
            if behind != last_behind:
                last_behind = behind
                await broadcast({"type": "sync", "behind": behind})

    async def run_auto_sync(trigger: str, target: Store | None = None) -> None:
        """One quiet automatic sync: silent on failure, its result recorded
        for the settings page — a conflict waits for the user, never
        guesses. Gated by the target store's auto_sync toggle; a snapshot
        target keeps a left forest's own settings in charge."""
        sync_target = target or store
        if not sync_target.get_state()["auto_sync"]:
            return
        try:
            async with sync_lock:
                result = await asyncio.to_thread(git_sync.sync, sync_target)
        except Exception as exc:
            auto_sync_result.clear()
            auto_sync_result.update(trigger=trigger, status="error", message=str(exc))
            return
        auto_sync_result.clear()
        auto_sync_result.update(
            trigger=trigger, status=result["status"], message=result["message"]
        )
        if result.get("pulled"):
            await broadcast({"type": "changed", "stems": []})

    def schedule_settle_sync() -> None:
        """One settle sync SETTLE_DELAY after the last edit — every edit
        pushes the timer back, so a burst of edits makes one sync."""
        nonlocal settle_task
        if settle_task is not None:
            settle_task.cancel()
        settle_task = asyncio.create_task(settle_sync_later())

    async def settle_sync_later() -> None:
        await asyncio.sleep(SETTLE_DELAY)
        await run_auto_sync("settle")

    def schedule_close_sync() -> None:
        """The last tab left: one close sync after CLOSE_GRACE."""
        nonlocal close_task
        if close_task is not None:
            close_task.cancel()
        close_task = asyncio.create_task(close_sync_later())

    def cancel_close_sync() -> None:
        """A tab came back before the grace ran out: not a close after all."""
        nonlocal close_task
        if close_task is not None:
            close_task.cancel()
            close_task = None

    async def close_sync_later() -> None:
        await asyncio.sleep(CLOSE_GRACE)
        await run_auto_sync("close")

    # --- routes ---

    @app.get("/api/home")
    async def home():
        return {
            "roots": store.roots(),
            "nodes_dir": str(store.nodes),
            "instance": instance,
        }

    @app.get("/api/forest")
    async def forest_view():
        """The tree view's whole forest: the roots and every node the
        dash lines reach, ghosts included — one read for the map."""
        return store.forest_payload()

    @app.post("/api/nodes-dir")
    async def set_nodes_dir(body: NodesDirBody):
        # leaving the forest: the pending batch syncs in the background
        # against a snapshot of the old forest, so the switch itself
        # stays instant and the next startup pull there starts clean
        # instead of being skipped for dirtiness
        snapshot = SnapshotStore(store.nodes, store.settings_file)
        resolved = store.set_nodes_dir(body.dir)
        run_in_background(run_auto_sync("leave", snapshot))
        # the file watcher watches the old folder — restart it on the new
        # one; the settle timer belonged to the old forest as well
        app.state.watcher_task.cancel()
        app.state.watcher_task = asyncio.create_task(watch_loop())
        if settle_task is not None:
            settle_task.cancel()
        auto_sync_result.clear()
        await broadcast({"type": "changed", "stems": []})
        return {"dir": resolved}

    @app.delete("/api/nodes-dir")
    async def remove_forest(body: NodesDirBody):
        # forgets the list entry only — the files on disk stay untouched
        store.remove_forest(body.dir)
        return {"ok": True}

    @app.post("/api/open-dir")
    async def open_dir(body: NodesDirBody):
        path = store.open_dir(body.dir)
        return {"dir": path}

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
        return store.read_node(stem)

    @app.get("/api/pinned")
    async def pinned():
        return {"pinned": store.pinned()}

    @app.post("/api/node/{stem}/resolve")
    async def resolve_node(stem: str, body: StatusBody | None = None):
        node = store.resolve(stem, body.status if body else None)
        if body is not None and body.status is not None:
            # the chip's write: the node and the parent showing it change
            stems = [s for s in (stem, node["parent"]) if s]
            await broadcast({"type": "changed", "stems": stems})
        return node

    @app.post("/api/node/{stem}/rename")
    async def rename_node(stem: str, body: RenameBody):
        new_stem = store.rename(stem, body.name)
        await broadcast({"type": "changed", "stems": [stem, new_stem]})
        return {"stem": new_stem}

    @app.post("/api/node/{stem}/preview-diff")
    async def preview_diff(stem: str, body: ProseBody):
        raw = store.read_raw(stem)
        status, old_prose = forest.split_content(raw)
        plan = store.diff_dash_lines(stem, old_prose, body.prose)
        plan["exists"] = raw is not None
        return plan

    @app.get("/api/node/{stem}/size")
    async def node_size(stem: str):
        return {"size": store.subtree_size(stem)}

    @app.put("/api/node/{stem}")
    async def put_node(stem: str, body: ProseBody):
        store.write_prose(stem, body.prose)
        await broadcast({"type": "changed", "stems": [stem]})
        return store.read_node(stem)

    @app.patch("/api/node/{stem}")
    async def patch_node(stem: str, body: StatusBody):
        if body.status is not None and body.status not in STATUS_VOCAB:
            raise HTTPException(status_code=400, detail="unknown status")
        store.set_status(stem, body.status)
        await broadcast({"type": "changed", "stems": [stem]})
        return store.read_node(stem)

    @app.post("/api/node/{stem}/pin")
    async def pin_node(stem: str):
        pinned = store.toggle_pin(stem)
        await broadcast({"type": "changed", "stems": [stem]})
        return {"pinned": pinned}

    @app.post("/api/pinned/order")
    async def pinned_order(body: PinnedOrderBody):
        ordered = store.set_pinned_order(body.order)
        await broadcast({"type": "changed", "stems": []})
        return {"order": ordered, "pinned": store.pinned()}

    @app.post("/api/node/{stem}/archive-done")
    async def archive_done(stem: str):
        stems = store.archive_done_children(stem)
        if stems:
            await broadcast({"type": "changed", "stems": [stem, *stems]})
        return {"stems": stems}

    @app.post("/api/node/{stem}/delete-archived")
    async def delete_archived(stem: str):
        count = store.delete_archived_children(stem)
        await broadcast({"type": "changed", "stems": [stem]})
        return {"deleted": count}

    @app.get("/api/node/{stem}/archived")
    async def archived_children(stem: str):
        """The archived direct children, regardless of the view
        preference — the delete-archived confirm's source."""
        return store.archived_children(stem)

    @app.put("/api/preferences/{key}")
    async def put_preference(key: str, body: PreferenceBody):
        if key not in PREFERENCE_KEYS:
            raise HTTPException(status_code=404, detail="unknown preference")
        store.set_preference(key, body.active)
        # the payloads change shape: every view re-renders
        await broadcast({"type": "changed", "stems": []})
        return {"active": body.active}

    @app.post("/api/capture")
    async def capture(body: CaptureBody):
        stem, created = store.capture(body.parent, body.name, body.status)
        stems = [s for s in (body.parent, stem) if s]
        await broadcast({"type": "changed", "stems": stems})
        return {"stem": stem, "created": created}

    @app.post("/api/node/{stem}/move")
    async def move_node(stem: str, body: MoveBody):
        new_stem = store.move(stem, body.parent)
        await broadcast({"type": "changed", "stems": [stem, new_stem]})
        return {"stem": new_stem}

    @app.post("/api/node/{stem}/merge")
    async def merge_node(stem: str):
        parent = store.merge(stem)
        await broadcast({"type": "changed", "stems": [stem, parent]})
        return {"parent": parent}

    @app.delete("/api/node/{stem}")
    async def delete_node(stem: str):
        count = store.delete(stem)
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
        new_stem = store.promote_orphan(body.name)
        await broadcast({"type": "changed", "stems": []})
        return {"stem": new_stem}

    @app.get("/api/state")
    async def get_state():
        return store.get_state()

    @app.put("/api/state")
    async def put_state(body: StateBody):
        lp = body.last_position
        if lp is not None and not forest.valid_name(lp):
            raise HTTPException(status_code=400, detail="invalid stem")
        store.set_state(lp)
        return store.get_state()

    @app.put("/api/tree-root-positions")
    async def put_tree_root_positions(body: TreeRootPositionsBody):
        positions = store.set_tree_root_positions(body.positions)
        return {"positions": positions}

    @app.put("/api/tree-emphasis")
    async def put_tree_emphasis(body: TreeEmphasisBody):
        try:
            amount = store.set_tree_emphasis(body.amount)
        except ValueError:
            raise HTTPException(status_code=400, detail="invalid emphasis")
        return {"amount": amount}

    # --- per-forest git sync (explicit push, pull on startup) ---

    @app.get("/api/sync/status")
    async def sync_status():
        result = await asyncio.to_thread(git_sync.status, store)
        if auto_sync_result:
            result["auto"] = dict(auto_sync_result)
        return result

    @app.post("/api/sync/remote")
    async def set_sync_remote(body: RemoteBody):
        remote = store.set_remote(body.remote)
        result = await asyncio.to_thread(git_sync.configure, store)
        await broadcast({"type": "changed", "stems": []})
        return {**result, "remote": remote}

    @app.post("/api/sync")
    async def sync_now():
        async with sync_lock:
            result = await asyncio.to_thread(git_sync.sync, store)
        await broadcast({"type": "changed", "stems": []})
        return result

    @app.post("/api/sync/credential")
    async def save_sync_credential(body: CredentialBody):
        """Store the token in the OS keychain via git's helper; the
        frontend then re-runs the sync with it. The body is never logged."""
        return await asyncio.to_thread(
            git_sync.save_credential, store, body.username, body.password
        )

    @app.post("/api/sync/reset")
    async def reset_notes():
        """Discard local changes and match the remote. The UI confirms
        first; the broadcast re-reads the rewritten notes everywhere."""
        async with sync_lock:
            result = await asyncio.to_thread(git_sync.reset, store)
        await broadcast({"type": "changed", "stems": []})
        return result

    @app.get("/api/zip")
    async def zip_notes():
        """The whole corpus as one zip download: every note in the
        current forest — a backup copy, or a corpus to share."""
        stamp = datetime.now().strftime("%Y-%m-%d")
        name = f"keeping-track-notes-{stamp}.zip"
        return Response(
            content=store.zip_archive(),
            media_type="application/zip",
            headers={"Content-Disposition": f'attachment; filename="{name}"'},
        )

    @app.websocket("/api/ws")
    async def websocket_endpoint(ws: WebSocket):
        await ws.accept()
        clients.add(ws)
        cancel_close_sync()  # a tab is back: the close sync is not due
        try:
            while True:
                try:
                    message = json.loads(await ws.receive_text())
                except json.JSONDecodeError:
                    continue  # a stray message: hold the connection
                # tabs announce their navigation; everyone follows — a
                # tab mid-edit flushes its prose first, nothing is lost
                if isinstance(message, dict) and message.get("type") == "navigated":
                    await broadcast({"type": "navigated", "stem": message.get("stem")})
        except WebSocketDisconnect:
            pass
        finally:
            clients.discard(ws)
            if not clients:
                schedule_close_sync()

    # serve the built SPA from this same process, localhost only
    dist = Path(__file__).resolve().parents[2] / "frontend" / "dist"
    if dist.is_dir():
        app.mount("/", StaticFiles(directory=dist, html=True), name="static")

    return app


app = create_app()
