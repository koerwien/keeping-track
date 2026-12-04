"""The quiet automatic syncs: settle, close, leave, and shutdown.

They are all silent on failure and all gated by the per-forest auto_sync
toggle; the periodic fetch is read-only, so it needs no gate. This module
owns their timers, the one-at-a-time lock shared with the explicit routes,
and the last result the settings page reads. main.py keeps the store's
routes and hands the store and the WebSocket push in.
"""
from __future__ import annotations

import asyncio
import os
from collections.abc import Awaitable, Callable
from pathlib import Path

from . import git_sync
from .store import SnapshotStore, Store

# a settle sync runs SETTLE_DELAY after the last edit (one push per
# editing burst), a close sync CLOSE_GRACE after the last browser tab
# leaves (long enough to ride out a page reload)
SETTLE_DELAY = 240
CLOSE_GRACE = 15

# a read-only fetch now and then keeps the behind count honest; it never
# pulls, commits, or pushes. KT_FETCH_SECONDS exists for tuning and tests.
FETCH_SECONDS = max(30, int(os.environ.get("KT_FETCH_SECONDS", "300")))


class AutoSync:
    """The four quiet syncs and the fetch that keeps the behind count
    honest. One home for their timers, their lock and their last result;
    the app calls a trigger, this class decides when the sync runs."""

    def __init__(
        self, store: Store, broadcast: Callable[[dict], Awaitable[None]]
    ):
        self.store = store
        self.broadcast = broadcast
        # one git sync at a time: the quiet automatic ones must never race
        # an explicit sync or reset for the index
        self.lock = asyncio.Lock()
        # the last automatic sync's result — surfaced in the sync status,
        # never alerted; a restart forgets it (the startup pull happens anyway)
        self.result: dict = {}
        self._settle_task: asyncio.Task | None = None
        self._close_task: asyncio.Task | None = None
        # fire-and-forget jobs: the set keeps each task alive until it is
        # done (an unreferenced task can be collected mid-flight)
        self._jobs: set[asyncio.Task] = set()

    # --- the app's lifetime -------------------------------------------

    def start(self) -> tuple[asyncio.Task, asyncio.Task]:
        """The launch jobs: one pull now, then the periodic fetch. The
        caller keeps the tasks — cancelling them is its shutdown."""
        return (
            asyncio.create_task(self._startup_pull()),
            asyncio.create_task(self._fetch_loop()),
        )

    async def stop(self) -> None:
        """Shutdown: no more timers, then one last sync — the machine is
        going down, or the launcher is stopping us."""
        self.cancel_settle()
        self.cancel_close()
        await self.run("shutdown")

    # --- the triggers -------------------------------------------------

    def schedule_settle(self) -> None:
        """One settle sync after the last edit — every edit pushes the
        timer back, so a burst of edits makes one sync."""
        if self._settle_task is not None:
            self._settle_task.cancel()
        self._settle_task = asyncio.create_task(self._settle_later())

    def cancel_settle(self) -> None:
        """The timer belonged to the forest being left: drop it."""
        if self._settle_task is not None:
            self._settle_task.cancel()
            self._settle_task = None

    async def _settle_later(self) -> None:
        await asyncio.sleep(SETTLE_DELAY)
        await self.run("settle")

    def schedule_close(self) -> None:
        """The last tab left: one close sync after CLOSE_GRACE."""
        if self._close_task is not None:
            self._close_task.cancel()
        self._close_task = asyncio.create_task(self._close_later())

    def cancel_close(self) -> None:
        """A tab came back before the grace ran out: not a close after all."""
        if self._close_task is not None:
            self._close_task.cancel()
            self._close_task = None

    async def _close_later(self) -> None:
        await asyncio.sleep(CLOSE_GRACE)
        await self.run("close")

    def leave(self, settings_file: Path) -> None:
        """Switching forests: sync the one being left, off the request and
        against a snapshot, so the switch stays instant and the next startup
        pull there starts clean instead of being skipped for dirtiness."""
        self._background(
            self.run("leave", SnapshotStore(self.store.nodes, settings_file))
        )

    def forget_result(self) -> None:
        """Forget the last result — a forest switch starts clean."""
        self.result.clear()

    async def run(self, trigger: str, target: Store | None = None) -> None:
        """One quiet automatic sync: silent on failure, its result recorded
        for the settings page — a conflict waits for the user, never
        guesses. Gated by the target store's auto_sync toggle; a snapshot
        target keeps a left forest's own settings in charge."""
        sync_target = target or self.store
        if not sync_target.get_state()["auto_sync"]:
            return
        try:
            async with self.lock:
                result = await asyncio.to_thread(git_sync.sync, sync_target)
        except Exception as exc:
            self.result.clear()
            self.result.update(trigger=trigger, status="error", message=str(exc))
            return
        self.result.clear()
        self.result.update(
            trigger=trigger, status=result["status"], message=result["message"]
        )
        if result.get("pulled"):
            await self.broadcast({"type": "changed", "stems": []})

    # --- the launch jobs ----------------------------------------------

    async def _startup_pull(self) -> None:
        """Pull the current forest on launch, off the event loop. A pull
        that brings changes tells the open views to re-read."""
        try:
            result = await asyncio.to_thread(git_sync.startup_pull, self.store)
        except Exception:
            return  # a bad remote must not stop the app from starting
        if result.get("pulled"):
            await self.broadcast({"type": "changed", "stems": []})

    async def _fetch_loop(self) -> None:
        """Refresh the remote-tracking refs now and then, so settings can
        say how far the forest is behind. Fetch only: nothing is pulled,
        committed, or pushed behind the user's back."""
        last_behind = 0
        while True:
            await asyncio.sleep(FETCH_SECONDS)
            try:
                state = await asyncio.to_thread(git_sync.fetch, self.store)
            except Exception:
                continue  # an unreachable remote stays quiet until asked
            behind = int(state.get("behind") or 0)
            if behind != last_behind:
                last_behind = behind
                await self.broadcast({"type": "sync", "behind": behind})

    # --- one fire-and-forget job --------------------------------------

    def _background(self, coro) -> None:
        """Fire-and-forget, off the request: the response returns now."""
        job = asyncio.create_task(coro)
        self._jobs.add(job)
        job.add_done_callback(self._jobs.discard)
