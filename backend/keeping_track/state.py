"""The forest's app state: the settings file and the per-forest entries.

The state is disposable, per-machine view state — the current forest, each
forest's last position and remote, its starred stems, its view preferences,
and its map session state. It lives in one gitignored settings.json shared
with the kt launcher's instance token, never in the forest's own files.

`ForestState` is a mixin: `Store` supplies `nodes` and `settings_file` in
__init__. The platform spellings of a path and the OS file manager — the other
half of "where the forest lives" — are `ForestLocations` in locations.py.
"""
from __future__ import annotations

import json
import math

from . import forest


# the per-forest preferences and their defaults: the view toggles on
# unless the user has turned one off by hand, the verbose merge off
# unless turned on, automatic syncs on unless turned off
PREFERENCE_DEFAULTS = {
    "hide_archived": True,
    "capture_todo": True,
    "verbose_merge": False,
    "child_panel_always_open": False,
    "tree_view": False,
    "pin_dragged_nodes": False,
    "auto_sync": True,
    "follow_layout": True,
}

# The focus slider's five stops: the untouched forest at 0, the recede
# curve at 0.25 and 0.5, the kin with the rest of the forest as bubbles at
# 0.75, and the kin alone at 1. The stored value is always one of them, so
# the map never sits at an in-between strength — the default is 0.25:
# every card, at a medium recede.
TREE_EMPHASIS_STEP = 0.25
TREE_EMPHASIS_DEFAULT = 0.25

# The tree map's surface texture: the CC0 material scans the settings
# switch paints under the forest. One home for the valid set — a value
# outside it falls back to the default, so a hand-edited file never
# breaks the map. The default is the pale cotton rag.
MAP_TEXTURES = ("none", "paper", "kraft")
MAP_TEXTURE_DEFAULT = "paper"

# The map's session state: whether the selected node's box was open, and
# where the camera looked. Disposable like the rest of settings.json, but
# restored when the app opens again; the browser flushes it at a sync and
# when the tab goes away.
VIEW_STATE_DEFAULT = {"tree_expanded": False, "camera": None}


def snap_emphasis(value: float) -> float:
    """The nearest slider stop: a quarter between 0 (off) and 1 (the full
    curve). A hand-edited state file snaps too, never breaks the map."""
    stops = TREE_EMPHASIS_STEP
    return min(1.0, max(0.0, round(value / stops) * stops))


class ForestState:
    def _read_state(self) -> dict:
        """The whole settings file: the state's keys plus any owned
        elsewhere (the kt launcher's instance token). Callers mutate the
        dict and write it back whole, so each writer preserves the
        other's keys."""
        if not self.settings_file.exists():
            return {}
        try:
            state = json.loads(self.settings_file.read_text(encoding="utf-8"))
        except Exception:
            return {}  # disposable state: a broken file is a default
        if "forests" not in state:
            # one-time migration: the flat state becomes the forests
            # list, each forest carrying its own last position
            nodes_dir = state.pop("nodes_dir", None) or str(
                self.settings_file.parent / "nodes"
            )
            last = state.pop("last_position", None)
            state["current"] = nodes_dir
            state["forests"] = [
                {
                    "nodes_dir": nodes_dir,
                    "visit_history": {
                        "stems": [last] if last else [],
                        "cursor": 0,
                    },
                }
            ]
            self._write_state(state)
        # one-time rename: a per-forest `pinned_stems` list is the starred
        # stems; read it forward so existing stars are not lost
        migrated = False
        forests = state.get("forests", [])
        if isinstance(forests, list):
            for entry in forests:
                if not isinstance(entry, dict):
                    continue
                if "pinned_stems" in entry:
                    legacy = entry.pop("pinned_stems")
                    if "starred_stems" not in entry:
                        entry["starred_stems"] = legacy
                    migrated = True
                # one-time rename: a per-forest `last_position` becomes the
                # visit trail — a stop list with a cursor on the current
                # stop, seeded from the position it replaces
                if "last_position" in entry:
                    legacy = entry.pop("last_position")
                    if "visit_history" not in entry:
                        entry["visit_history"] = {
                            "stems": [legacy] if legacy else [],
                            "cursor": 0,
                        }
                    migrated = True
            if migrated:
                self._write_state(state)
        return state

    def _write_state(self, state: dict) -> None:
        self.settings_file.write_text(json.dumps(state), encoding="utf-8")

    def _current(self, state: dict) -> str:
        """The current forest's path: the recorded one, or the store's own
        nodes dir when nothing is recorded yet."""
        return state.get("current") or str(self.nodes)

    def _dir_key(self, dir_str: str) -> str:
        """The identity of a forest path. Settings files travel between
        WSL and Windows, so the same folder can be spelled two ways; both
        spellings must address one list entry."""
        return str(self.resolve_dir(dir_str))

    def _ensure_entry(
        self, forests: list[dict], current: str
    ) -> tuple[list[dict], dict]:
        """The forests list with an entry for the current forest — added
        on first sight, persisted only if the caller writes the state —
        and that entry. An entry remembered under another spelling of the
        same path is adopted, not duplicated."""
        key = self._dir_key(current)
        for f in forests:
            if f.get("nodes_dir") and self._dir_key(f["nodes_dir"]) == key:
                # keep the spelling the user picked: settings.json travels
                # between WSL and Windows, where either spelling is useful
                return forests, f
        entry = {
            "nodes_dir": current,
            "visit_history": {"stems": [], "cursor": 0},
        }
        return forests + [entry], entry

    def get_state(self) -> dict:
        """The API's view: the current forest's path and visit trail,
        plus the list of every forest ever chosen, and its per-forest
        preferences."""
        state = self._read_state()
        current = self._current(state)
        forests, entry = self._ensure_entry(state.get("forests", []), current)
        return {
            "visit_history": self._visit_history(entry),
            "nodes_dir": current,
            "forests": forests,
            # the remote is a local setting: the forest's git repo holds the
            # notes, this gitignored file remembers where to push them
            "remote": entry.get("remote"),
            # pinned notes are per-forest, local view state — never in notes
            "starred_stems": [s for s in entry.get("starred_stems", []) if isinstance(s, str)],
            # deliberate card placements on the map, keyed by stem, saved
            # per forest — restored when pin_dragged_nodes is on; distinct
            # from starred_stems, the starred list
            "pinned_positions": self._pinned_positions(entry),
            # the tree map's focus slider: how strongly cards recede from
            # the selected node (0 = none, 1 = the full curve)
            "tree_emphasis": self._tree_emphasis(entry),
            # the tree map's surface texture: the material scan the
            # settings switch paints under the forest
            "map_texture": self._map_texture(entry),
            # the map's session state: the open box and its camera
            "state": self._view_state(entry),
            **{
                key: bool(entry.get(key, default))
                for key, default in PREFERENCE_DEFAULTS.items()
            },
        }

    def set_state(self, visit_history: dict) -> None:
        """Record the visit trail — for the CURRENT forest only. Every
        forest in the list carries its own. A trail-less write (an older
        client's partial save) is a no-op, never a wipe."""
        if visit_history is None:
            return
        state = self._read_state()
        current = self._current(state)
        forests, entry = self._ensure_entry(state.get("forests", []), current)
        entry["visit_history"] = visit_history
        state["current"] = current
        state["forests"] = forests
        self._write_state(state)

    def _visit_history(self, entry: dict) -> dict:
        """The trail as stored: strings and home stops (None) only, the
        cursor clamped to the list."""
        history = entry.get("visit_history")
        stems = history.get("stems") if isinstance(history, dict) else None
        if not isinstance(stems, list):
            stems = []
        stems = [s if isinstance(s, str) else None for s in stems]
        try:
            cursor = int(history.get("cursor", 0)) if isinstance(history, dict) else 0
        except (TypeError, ValueError):
            cursor = 0
        cursor = min(max(cursor, 0), max(len(stems) - 1, 0))
        return {"stems": stems, "cursor": cursor}

    def set_tree_emphasis(self, amount: float) -> float:
        """Persist the tree map's focus strength for this forest. The
        slider's five stops are quarters of the full curve; anything else
        snaps to the nearest, a non-number is refused."""
        try:
            value = float(amount)
        except (TypeError, ValueError):
            raise ValueError("invalid emphasis") from None
        if not math.isfinite(value):
            raise ValueError("invalid emphasis")
        value = snap_emphasis(value)
        state = self._read_state()
        current = self._current(state)
        forests, entry = self._ensure_entry(state.get("forests", []), current)
        entry["tree_emphasis"] = value
        state["current"] = current
        state["forests"] = forests
        self._write_state(state)
        return value

    def _tree_emphasis(self, entry: dict) -> float:
        """The saved focus strength, snapped to a stop; a missing or
        hand-edited value falls back to the default."""
        try:
            value = float(entry.get("tree_emphasis", TREE_EMPHASIS_DEFAULT))
        except (TypeError, ValueError):
            return TREE_EMPHASIS_DEFAULT
        if not math.isfinite(value):
            return TREE_EMPHASIS_DEFAULT
        return snap_emphasis(value)

    def set_map_texture(self, texture: str) -> str:
        """Persist the tree map's surface texture for this forest. A value
        outside the known set is refused."""
        if texture not in MAP_TEXTURES:
            raise ValueError("unknown map texture")
        state = self._read_state()
        current = self._current(state)
        forests, entry = self._ensure_entry(state.get("forests", []), current)
        entry["map_texture"] = texture
        state["current"] = current
        state["forests"] = forests
        self._write_state(state)
        return texture

    def _map_texture(self, entry: dict) -> str:
        """The saved surface texture; a missing or unknown value falls
        back to the default — a hand-edited file never breaks the map."""
        value = entry.get("map_texture", MAP_TEXTURE_DEFAULT)
        return value if value in MAP_TEXTURES else MAP_TEXTURE_DEFAULT

    def set_view_state(self, tree_expanded: bool, camera: dict | None) -> dict:
        """Persist the map's session state for this forest. A camera that
        is missing or not three finite numbers (with a positive zoom) is
        stored as None, so a hand-edited file never breaks the map."""
        state = self._read_state()
        current = self._current(state)
        forests, entry = self._ensure_entry(state.get("forests", []), current)
        entry["state"] = self._clean_view_state(tree_expanded, camera)
        state["current"] = current
        state["forests"] = forests
        self._write_state(state)
        return entry["state"]

    def _view_state(self, entry: dict) -> dict:
        """The saved session state; a missing or malformed value falls back
        to a new map with no box open and no restored camera."""
        raw = entry.get("state")
        if not isinstance(raw, dict):
            return dict(VIEW_STATE_DEFAULT)
        return self._clean_view_state(raw.get("tree_expanded", False), raw.get("camera"))

    @staticmethod
    def _clean_view_state(tree_expanded, camera) -> dict:
        clean_camera = None
        if isinstance(camera, dict):
            try:
                x = float(camera["x"])
                y = float(camera["y"])
                k = float(camera["k"])
            except (KeyError, TypeError, ValueError):
                pass
            else:
                if math.isfinite(x) and math.isfinite(y) and math.isfinite(k) and k > 0:
                    clean_camera = {"x": x, "y": y, "k": k}
        return {"tree_expanded": bool(tree_expanded), "camera": clean_camera}

    def set_pinned_positions(self, positions: dict) -> dict:
        """Replace the current forest's saved card placements. The map
        sends the whole (small) map back on each kept drop, so a stem no
        longer placed falls out; a malformed entry is dropped, not
        stored. Spatial pins on the map — not `starred_stems`, the starred
        list."""
        clean = self._clean_positions(positions)
        state = self._read_state()
        current = self._current(state)
        forests, entry = self._ensure_entry(state.get("forests", []), current)
        entry["pinned_positions"] = clean
        state["current"] = current
        state["forests"] = forests
        self._write_state(state)
        return clean

    def _pinned_positions(self, entry: dict) -> dict:
        """The saved card placements for this forest; a missing or
        malformed value reads as none — a hand-edited file never breaks
        the map."""
        return self._clean_positions(entry.get("pinned_positions"))

    @staticmethod
    def _clean_positions(raw) -> dict:
        clean: dict[str, dict] = {}
        if not isinstance(raw, dict):
            return clean
        for stem, pos in raw.items():
            if not isinstance(stem, str) or not forest.valid_name(stem):
                continue
            if not isinstance(pos, dict):
                continue
            try:
                x = float(pos.get("x"))
                y = float(pos.get("y"))
            except (TypeError, ValueError):
                continue
            if math.isfinite(x) and math.isfinite(y):
                clean[stem] = {"x": x, "y": y}
        return clean

    def set_preference(self, key: str, active: bool) -> None:
        """Record a per-forest view preference — the whole file is
        written back, so the kt launcher's keys survive."""
        state = self._read_state()
        current = self._current(state)
        forests, entry = self._ensure_entry(state.get("forests", []), current)
        entry[key] = active
        state["current"] = current
        state["forests"] = forests
        self._write_state(state)

    def get_remote(self) -> str | None:
        """The current forest's git remote, remembered locally — never
        stored in the forest's own files."""
        state = self._read_state()
        _, entry = self._ensure_entry(state.get("forests", []), self._current(state))
        return entry.get("remote") or None

    def set_remote(self, remote: str | None) -> str | None:
        """Remember (or forget) the current forest's remote. The whole
        state file is rewritten, so the launcher's keys survive."""
        if remote is not None:
            remote = remote.strip()
            if not remote or "\n" in remote or "\r" in remote:
                raise ValueError("invalid remote")
        state = self._read_state()
        current = self._current(state)
        forests, entry = self._ensure_entry(state.get("forests", []), current)
        if remote:
            entry["remote"] = remote
        else:
            entry.pop("remote", None)
        state["current"] = current
        state["forests"] = forests
        self._write_state(state)
        return remote or None

    def _preference(self, key: str) -> bool:
        """A per-forest view preference: the current forest's entry, or
        the default when nothing is recorded."""
        state = self._read_state()
        current = self._dir_key(self._current(state))
        entry = next(
            (
                f
                for f in state.get("forests", [])
                if f.get("nodes_dir") and self._dir_key(f["nodes_dir"]) == current
            ),
            None,
        )
        if entry is None:
            return PREFERENCE_DEFAULTS[key]
        return bool(entry.get(key, PREFERENCE_DEFAULTS[key]))

    def set_nodes_dir(self, dir_str: str) -> str:
        """Switch the forest: resolve the path (expanduser; relative paths
        against the repo root), create it if missing, and make it the
        current entry of the forests list — added on first sight. Every
        forest keeps its own last position: switching back to one
        restores it, a fresh one starts without."""
        path = self.resolve_dir(dir_str)
        self.nodes = path
        self.nodes.mkdir(parents=True, exist_ok=True)
        current = dir_str  # remember the spelling as chosen, not a translated one
        state = self._read_state()
        forests, _ = self._ensure_entry(state.get("forests", []), current)
        state["current"] = current
        state["forests"] = forests
        self._write_state(state)
        return str(path)

    def remove_forest(self, dir_str: str) -> None:
        """Forget a forest: drop its entry from the list. The files on
        disk stay untouched — the list only remembers. The forest in use
        cannot be forgotten; switch to another one first."""
        path = self._dir_key(dir_str)
        state = self._read_state()
        current = self._current(state)
        if path == self._dir_key(current):
            raise ValueError(
                "the forest in use cannot be forgotten — switch to another one first"
            )
        state["current"] = current
        state["forests"] = [
            f
            for f in state.get("forests", [])
            if not f.get("nodes_dir") or self._dir_key(f["nodes_dir"]) != path
        ]
        self._write_state(state)
