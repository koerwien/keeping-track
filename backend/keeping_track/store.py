"""Filesystem operations over the flat forest. All I/O lives here.

The app writes files only in the sanctioned ways (DESIGN.md §4.1):
set/remove the status line, capture (append a dash line + create the
derived file), delete (remove the file + scratch the dash line), merge
(rewrite the parent's prose, delete the file, cascade the children),
and save the prose block exactly as the user typed it — following
dash-line edits, since a changed line is a rename.
"""
from __future__ import annotations

import difflib
import io
import json
import math
import os
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

from . import forest


# one direct child as the shared walk yields it: display name, stem, the
# file's raw text (None for a ghost), its status and its prose
ChildRow = tuple[str, str, str | None, str | None, str]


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
}

# the focus slider's five stops: off, then quarters up to the full curve.
# The stored value is always one of them, so the map never sits at an
# in-between strength — the default is the middle stop.
TREE_EMPHASIS_STEP = 0.25
TREE_EMPHASIS_DEFAULT = 0.5


def snap_emphasis(value: float) -> float:
    """The nearest slider stop: a quarter between 0 (off) and 1 (the full
    curve). A hand-edited state file snaps too, never breaks the map."""
    stops = TREE_EMPHASIS_STEP
    return min(1.0, max(0.0, round(value / stops) * stops))


class Store:
    def __init__(self, nodes_dir: Path, settings_file: Path | None = None):
        self.nodes = Path(nodes_dir)
        self.nodes.mkdir(parents=True, exist_ok=True)
        # app state: disposable, per-machine, gitignored, in a FIXED place —
        # independent of where the forest lives, so switching directories
        # doesn't scatter the state. One file, shared with the kt
        # launcher's instance token (see _read_state).
        self.settings_file = (
            Path(settings_file) if settings_file
            else self.nodes.parent / "settings.json"
        )

    # --- paths ---

    def _path(self, stem: str) -> Path:
        stem = forest.canonical_stem(stem)
        if not forest.valid_name(stem) or stem in (".", ".."):
            raise ValueError(f"invalid stem: {stem!r}")
        name = f"{stem}.txt"
        # the filesystem caps the filename at 255 units; escaping doubles
        # underscores, so long names hit the cap. Fail loudly here — the
        # one home every path goes through — instead of an OSError deep
        # in the OS. UTF-16 units are what APFS and NTFS count, UTF-8
        # bytes what ext4 counts.
        if (
            len(name.encode("utf-16-le", "surrogatepass")) // 2 > 255
            or len(name.encode("utf-8", "surrogatepass")) > 255
        ):
            raise ValueError(f"filename too long: {stem!r}")
        # Names are case-insensitive on every filesystem, not only on NTFS
        # and HFS+: an existing file with the same identity is the file we
        # want, whatever case (or accent spelling) it was created with.
        key = forest.identity(stem)
        for path in self.nodes.glob("*.txt"):
            if forest.identity(path.stem) == key:
                return path
        return self.nodes / name

    def _other_exists(self, stem: str, except_stem: str | None = None) -> bool:
        """Is some *other* node already using this name? A case-only
        spelling change is the same node, not a clash."""
        path = self._path(stem)
        if except_stem is not None and path == self._path(except_stem):
            return False
        return path.exists()

    def _free_name(
        self, parent: str | None, name: str, except_stem: str | None = None
    ) -> str:
        """The name a node can take under `parent`: `name` itself unless a
        different file already holds it, in which case it auto-suffixes
        (x 2, x 3, …) — the one clash policy every move shares. `except_stem`
        is the node doing the moving, so a case-only spelling change is not
        a clash against itself."""
        final = name
        i = 2
        while self._other_exists(forest.child_stem(parent, final), except_stem):
            final = f"{name} {i}"
            i += 1
        return final

    def exists(self, stem: str) -> bool:
        return self._path(stem).exists()

    # --- raw text ---

    def read_raw(self, stem: str) -> str | None:
        path = self._path(stem)
        if not path.exists():
            return None
        return path.read_text(encoding="utf-8")

    def write_raw(self, stem: str, text: str) -> None:
        self._path(stem).write_text(text, encoding="utf-8")

    # --- nodes ---

    def _child_stems(self, stem: str, prose: str) -> list[tuple[str, str]]:
        """The one walk over a node's direct children: every dash line
        names a child, in line order, and a name is one node whatever
        case (or accent spelling) it was typed in — so duplicates collapse
        to the first spelling. Returns `(name, stem)` pairs.

        Every consumer — the node page, the cards, the archived peek, the
        map payload, the subtree counts — builds on this, so all of them
        count and list the same children."""
        out = []
        seen: set[str] = set()
        for name in forest.child_names(prose):
            cstem = forest.child_stem(stem, name)
            key = forest.identity(cstem)
            if key in seen:
                continue
            seen.add(key)
            out.append((name, cstem))
        return out

    def _child_rows(self, stem: str, prose: str) -> list["ChildRow"]:
        """`_child_stems` plus each child's file text, status and prose.
        Ghosts carry raw=None and an empty prose."""
        rows = []
        for name, cstem in self._child_stems(stem, prose):
            craw = self.read_raw(cstem)
            cstatus, cprose = forest.split_content(craw)
            rows.append((name, cstem, craw, cstatus, cprose))
        return rows

    def _child_summary(
        self, stem: str, prose: str, hide: bool
    ) -> tuple[list["ChildRow"], int, int]:
        """The one read of a node's direct children: the rows the view
        shows (archived dropped when the preference hides them), plus the
        preference-blind done/archived counts the bulk actions read — a
        hidden archived child is still deletable from the map."""
        rows = self._child_rows(stem, prose)
        n_done = sum(1 for row in rows if row[3] == "done")
        n_archived = sum(1 for row in rows if row[3] == "archived")
        if hide:
            rows = [row for row in rows if row[3] != "archived"]
        return rows, n_done, n_archived

    def _card(self, row: "ChildRow", hide: bool) -> dict:
        """The one card shape for any materialized node, child or pinned —
        built from a `_child_rows` entry, so its child count and its dots
        always describe the same deduped children."""
        name, cstem, craw, cstatus, cprose = row
        kids, _, _ = self._child_summary(cstem, cprose, hide)
        return {
            "name": name,
            "stem": cstem,
            "status": cstatus,
            "exists": craw is not None,  # False → a ghost child
            "hint": self._hint(cprose),  # subtle content hint
            # direct children, written or not (ghosts count) — the
            # visible ones when archived are hidden
            "n_children": len(kids),
            "statuses": [kid[3] for kid in kids],
        }

    def _card_for_stem(self, cstem: str, name: str, hide: bool) -> dict:
        """The card shape for a stem and its display name (the pinned
        list needs this: no parent walk to borrow a row from)."""
        craw = self.read_raw(cstem)
        cstatus, cprose = forest.split_content(craw)
        return self._card((name, cstem, craw, cstatus, cprose), hide)

    def read_node(self, stem: str) -> dict:
        stem = forest.canonical_stem(stem)
        hide = self._preference("hide_archived")
        raw = self.read_raw(stem)
        status, prose = forest.split_content(raw)
        path = forest.parse(stem)
        children = []
        n_archived = 0
        for row in self._child_rows(stem, prose):
            if row[3] == "archived":
                n_archived += 1
                if hide:
                    continue  # the view preference: hidden from bullets and cards
            children.append(self._card(row, hide))
        return {
            "stem": stem,
            "name": path[-1],
            "path": path,
            "parent": forest.build(path[:-1]) if len(path) > 1 else None,
            "crumbs": [
                {"name": name, "stem": forest.build(path[: i + 1])}
                for i, name in enumerate(path)
            ],
            "status": status,
            "prose": prose,
            "children": children,
            "pinned": self.is_pinned(stem),
            "exists": raw is not None,
            # the true archived count, filter or not — the delete-archived
            # button's signal
            "n_archived": n_archived,
        }

    @staticmethod
    def _hint(prose: str) -> str:
        """A subtle content hint for a card: up to the first three lines of
        prose that aren't child declarations (those declare subnodes)."""
        lines = []
        for line in prose.split("\n"):
            stripped = line.strip()
            if not stripped or stripped.startswith("- "):
                continue
            lines.append(stripped[:100])
            if len(lines) == 3:
                break
        return "\n".join(lines)

    def resolve(self, stem: str, status: str | None = None) -> dict:
        """Open-resolve by name: create the empty file if it doesn't exist.

        One rule, three consequences (DESIGN.md §2.3): ghosts materialize,
        outline-first authoring works, and orphans are adopted — never
        overwritten. A materialized node starts with no status unless one
        is asked for: the unwritten chip writes a ghost as a todo in
        place, and the segmented control decides later otherwise.
        """
        if status is not None and status not in forest.STATUS_VOCABULARY:
            raise ValueError(f"invalid status: {status!r}")
        if not self.exists(stem):
            self.write_raw(stem, forest.join_content(status, ""))
        return self.read_node(stem)

    def write_prose(self, stem: str, prose: str) -> None:
        raw = self.read_raw(stem)
        status, old_prose = forest.split_content(raw)
        plan = self.diff_dash_lines(stem, old_prose, prose)
        # every dash line in the new prose names a file — now, or when
        # the ghost opens — so all of them are validated before
        # anything moves: the whole save is rejected, never a partial
        # cascade
        for name in forest.child_names(prose):
            self._path(forest.child_stem(stem, name))
        # an edited dash line is a rename, and a name clash auto-suffixes
        # (x, x 2, …) as every other move does. The line the user typed
        # follows the final name, so the saved prose and the files always
        # agree — the source is never stranded as an invisible orphan.
        final_prose = prose
        if plan["renames"]:
            final_names = []
            for old, new in plan["renames"]:
                old_stem = forest.child_stem(stem, old)
                final_name = self._free_name(stem, new, old_stem)
                final_names.append(final_name)
                # move before resolving the next one, so a target taken by
                # this very save is seen and suffixed too
                self._cascade_rename_files(
                    old_stem, forest.child_stem(stem, final_name)
                )
            final_prose = self._follow_renamed_lines(
                prose, [new for _, new in plan["renames"]], final_names
            )
        for name in plan["deletions"]:
            # the line is gone from the prose: the node goes with it
            # (the UI confirms this before the save lands)
            self._delete_subtree_files(forest.child_stem(stem, name))
        # with the preference on, a hand-typed dash line is a task too:
        # it materializes as todo — adopted as-is if a file is already
        # there, never overwritten
        if self._preference("capture_todo"):
            for name in plan["insertions"]:
                cstem = forest.child_stem(stem, name)
                if not self.exists(cstem):
                    self.write_raw(cstem, forest.join_content("todo", ""))
        self.write_raw(stem, forest.join_content(status, final_prose))

    @staticmethod
    def _follow_renamed_lines(
        prose: str, typed: list[str], final: list[str]
    ) -> str:
        """Point each renamed dash line at its final name. `typed` and
        `final` are parallel and in line order; a repeated typed name is
        matched to its next occurrence, so an unrelated identical line
        stays exactly as written."""
        names = forest.child_names(prose)
        cursor: dict[str, int] = {}
        replacements: dict[int, str] = {}
        for new, resolved in zip(typed, final):
            start = cursor.get(new, 0)
            try:
                index = names.index(new, start)
            except ValueError:
                continue
            cursor[new] = index + 1
            if resolved != new:
                replacements[index] = resolved
        if not replacements:
            return prose
        return forest.rewrite_dash_lines(prose, replacements)

    def diff_dash_lines(self, stem: str, old_prose: str, new_prose: str) -> dict:
        """Sequence-align the child-name lists and report what a prose save
        would do, read-only: renames cascade silently; deletions take the
        node's subtree (the UI confirms those first)."""
        old_names = forest.child_names(old_prose)
        new_names = forest.child_names(new_prose)
        renames: list[list[str]] = []
        deletions: list[str] = []
        matcher = difflib.SequenceMatcher(a=old_names, b=new_names, autojunk=False)
        for tag, i1, i2, j1, j2 in matcher.get_opcodes():
            if tag == "replace":
                paired = min(i2 - i1, j2 - j1)
                for k in range(paired):
                    old_child = forest.child_stem(stem, old_names[i1 + k])
                    # an occupied target is still a rename: the file moves
                    # and auto-suffixes, never stranded as an orphan
                    if self.exists(old_child):
                        renames.append([old_names[i1 + k], new_names[j1 + k]])
                # a correction can align more old lines than new ones
                # ("testing", "test" → "testing1"): the unpaired names lost
                # their line in this save, so they are deletions — dropping
                # them silently would strand their files as orphans
                for k in range(i1 + paired, i2):
                    if old_names[k] not in new_names:
                        deletions.append(old_names[k])
            elif tag == "delete":
                # careful: the alignment can flag a name "deleted" that still
                # exists elsewhere in the new prose (that's how reorders
                # align) — only names genuinely absent from the new list go
                for k in range(i1, i2):
                    if old_names[k] not in new_names:
                        deletions.append(old_names[k])
        # a new dash line: a name the old prose never declared, and not a
        # rename's target (the renamed child already has its file)
        renamed = {new for _, new in renames}
        insertions = [
            name for name in new_names if name not in old_names and name not in renamed
        ]
        return {"renames": renames, "deletions": deletions, "insertions": insertions}

    def set_status(self, stem: str, status: str | None) -> None:
        raw = self.read_raw(stem)
        _, prose = forest.split_content(raw)
        self.write_raw(stem, forest.join_content(status, prose))

    def archive_done_children(self, stem: str) -> list[str]:
        """Every direct child whose status is done becomes archived — the
        direct children only, no cascade: their own subtrees are
        untouched. Returns the stems that changed."""
        node = self.read_node(stem)
        changed = []
        for child in node["children"]:
            if child["status"] == "done":
                self.set_status(child["stem"], "archived")
                changed.append(child["stem"])
        return changed

    def delete_archived_children(self, stem: str) -> int:
        """Every direct child whose status is archived is deleted — the
        clean two-file delete: its whole subtree goes, its dash line is
        scratched from this node's text. Returns the number of files
        removed. Reads the statuses directly: the view preference may
        hide archived children from the payloads, never from here."""
        raw = self.read_raw(stem)
        if raw is None:
            return 0
        _, prose = forest.split_content(raw)
        count = 0
        for _, cstem, _, cstatus, _ in self._child_rows(stem, prose):
            if cstatus == "archived":
                count += self.delete(cstem)
        return count

    def archived_children(self, stem: str) -> list[dict]:
        """Every direct child whose status is archived — regardless of
        the view preference — in the full card shape, so the family
        panel's peek renders them and the delete-archived confirm reads
        its subtree sizes from the same source."""
        raw = self.read_raw(stem)
        if raw is None:
            return []
        hide = self._preference("hide_archived")
        _, prose = forest.split_content(raw)
        out = []
        for row in self._child_rows(stem, prose):
            if row[3] != "archived":
                continue
            child = self._card(row, hide)
            child["size"] = self.subtree_size(child["stem"])
            out.append(child)
        return out

    # --- pinned notes ---

    def _pinned_key(self, stem: str) -> str:
        return forest.identity(forest.canonical_stem(stem))

    def _pinned_state(self) -> tuple[dict, str, list, dict]:
        state = self._read_state()
        current = self._current(state)
        forests, entry = self._ensure_entry(state.get("forests", []), current)
        return state, current, forests, entry

    def _read_pinned(self) -> list[str]:
        _, _, _, entry = self._pinned_state()
        raw = entry.get("pinned_stems", [])
        return [s for s in raw if isinstance(s, str)]

    def _write_pinned(self, pinned: list[str]) -> None:
        state, current, forests, entry = self._pinned_state()
        entry["pinned_stems"] = pinned
        state["current"] = current
        state["forests"] = forests
        self._write_state(state)

    def _pinned_keys(self) -> set[str]:
        """The pin list as identity keys, for callers that ask about many
        stems from one read (the map's payload)."""
        return {self._pinned_key(s) for s in self._read_pinned()}

    def is_pinned(self, stem: str) -> bool:
        return self._pinned_key(stem) in self._pinned_keys()

    def pinned(self) -> list[dict]:
        """Pinned materialized nodes in pin order; stale entries are dropped."""
        hide = self._preference("hide_archived")
        out: list[dict] = []
        seen: set[str] = set()
        for stem in self._read_pinned():
            canonical = forest.canonical_stem(stem)
            key = self._pinned_key(canonical)
            if key in seen or not self.exists(canonical):
                continue
            seen.add(key)
            out.append(
                self._card_for_stem(canonical, forest.parse(canonical)[-1], hide)
            )
        return out

    def toggle_pin(self, stem: str) -> bool:
        """Pin/unpin a materialized node. Returns whether it is pinned."""
        canonical = forest.canonical_stem(stem)
        if not forest.valid_name(canonical) or not self.exists(canonical):
            raise ValueError(f"no such node: {stem!r}")
        pinned = self._read_pinned()
        key = self._pinned_key(canonical)
        kept = [s for s in pinned if self._pinned_key(s) != key]
        if len(kept) != len(pinned):
            self._write_pinned(kept)
            return False
        self._write_pinned([*pinned, canonical])
        return True

    def _remap_pinned(self, old_stem: str, new_stem: str) -> None:
        old_path = forest.parse(forest.canonical_stem(old_stem))
        new_path = forest.parse(forest.canonical_stem(new_stem))
        old_key = forest.identity(forest.build(old_path))

        def remap(stem: str) -> str:
            path = forest.parse(forest.canonical_stem(stem))
            if (
                len(path) >= len(old_path)
                and forest.identity(forest.build(path[: len(old_path)])) == old_key
            ):
                return forest.build(new_path + path[len(old_path):])
            return stem

        pinned = self._read_pinned()
        remapped = [remap(s) for s in pinned]
        if remapped != pinned:
            self._write_pinned(remapped)

    def _unpin_tree(self, stem: str) -> None:
        path = forest.parse(forest.canonical_stem(stem))
        key = forest.identity(forest.build(path))
        kept = []
        for s in self._read_pinned():
            sp = forest.parse(forest.canonical_stem(s))
            if (
                len(sp) >= len(path)
                and forest.identity(forest.build(sp[: len(path)])) == key
            ):
                continue
            kept.append(s)
        if kept != self._read_pinned():
            self._write_pinned(kept)

    def _unpin_stem(self, stem: str) -> None:
        key = self._pinned_key(stem)
        pinned = self._read_pinned()
        kept = [s for s in pinned if self._pinned_key(s) != key]
        if kept != pinned:
            self._write_pinned(kept)

    def set_pinned_order(self, order: list[str]) -> list[str]:
        """Reorder pinned notes without adding/removing any. Matching is
        canonical and case/accent-insensitive; the order list must contain
        exactly the current pinned set."""
        pinned = self._read_pinned()
        by_key = {self._pinned_key(s): s for s in pinned}
        keys = [self._pinned_key(s) for s in order]
        if len(keys) != len(set(keys)) or set(keys) != set(by_key):
            raise ValueError("pinned order must contain exactly the pinned notes")
        ordered = [by_key[k] for k in keys]
        self._write_pinned(ordered)
        return ordered

    # --- capture & delete ---

    def capture(
        self, parent: str | None, name: str, status: str | None = None
    ) -> tuple[str, bool]:
        """Capture: a child is only the `- <name>` line appended at the end
        of the parent's prose — an unwritten child, exactly like a
        hand-typed dash line; a status materializes it right away as a
        task (⇧⏎ in the UI). A root has no parent prose to live in, so a
        file is created directly (adopted as-is if it exists — never
        overwritten). New nodes start with no status unless one is asked
        for: the segmented control decides later."""
        if status is not None and status not in forest.STATUS_VOCABULARY:
            raise ValueError(f"invalid status: {status!r}")
        if not forest.valid_name(name):
            raise ValueError(f"invalid name: {name!r}")
        stem = forest.child_stem(parent, name)
        if parent is None:
            created = not self.exists(stem)
            if created:
                self.write_raw(stem, forest.join_content(status, ""))
            return stem, created
        if not self.exists(parent):
            # the dash line has to live in the parent's prose: the parent
            # materializes with no status, same rule as resolve
            self.write_raw(parent, "")
        pstatus, prose = forest.split_content(self.read_raw(parent))
        if any(
            existing != name
            and forest.identity(forest.child_stem(parent, existing))
            == forest.identity(stem)
            for existing in forest.child_names(prose)
        ):
            return stem, False  # Foo and foo are one child
        if prose and not prose.endswith("\n"):
            prose += "\n"
        prose += f"- {name}\n"
        self.write_raw(parent, forest.join_content(pstatus, prose))
        # the status makes the child a task, not a note-to-self: it
        # materializes now with that status — adopted as-is if a file is
        # already there, never overwritten
        if status is not None and not self.exists(stem):
            self.write_raw(stem, forest.join_content(status, ""))
        return stem, False

    def delete(self, stem: str) -> int:
        """Delete the node and its whole subtree: the node's file and every
        materialized descendant's file go, and its dash line is scratched
        from the parent's text. Returns the number of files removed."""
        count = self._delete_subtree_files(stem)
        parent = forest.parent_stem(stem)
        if parent is not None and self.exists(parent):
            status, prose = forest.split_content(self.read_raw(parent))
            prose = forest.scratch_dash_line(prose, forest.parse(stem)[-1])
            self.write_raw(parent, forest.join_content(status, prose))
        return count

    def _delete_subtree_files(self, stem: str) -> int:
        self._unpin_tree(stem)  # a deleted node can't stay pinned
        try:
            raw = self.read_raw(stem)
        except ValueError:
            # an illegal or over-long stem never had a file — there is
            # nothing to delete, the line just scratches away
            return 0
        if raw is None:
            return 0
        count = 0
        _, prose = forest.split_content(raw)
        for _, cstem in self._child_stems(stem, prose):
            count += self._delete_subtree_files(cstem)
        self._path(stem).unlink(missing_ok=True)
        return count + 1

    def subtree_size(self, stem: str) -> int:
        """Read-only twin of _delete_subtree_files: how many files a delete
        would take — the node and every materialized descendant referenced
        in prose. Ghosts count as nothing (they have no files)."""
        try:
            raw = self.read_raw(stem)
        except ValueError:
            return 0  # an illegal or over-long stem never had a file
        if raw is None:
            return 0
        count = 0
        _, prose = forest.split_content(raw)
        for _, cstem in self._child_stems(stem, prose):
            count += self.subtree_size(cstem)
        return count + 1

    def move(self, stem: str, new_parent: str | None) -> str:
        """Re-parent a node: scratch its dash line from the old parent's
        prose and reference it in the new parent's (adopting a matching
        ghost line instead of duplicating it) — or, for the root level
        (new_parent=None), leave it bare. The file cascade renames to the
        new lineage. A name clash is not an error: the moved node's name
        auto-renames (x, x 2, x 3, …) to keep names unique. Moving into
        the node's own subtree is still refused — the whole subtree
        follows, so nothing is ever left behind."""
        if not self.exists(stem):
            raise ValueError(f"no such node: {stem!r}")
        name = forest.parse(stem)[-1]
        new_stem = name if new_parent is None else forest.child_stem(new_parent, name)
        if new_parent is not None:
            if not self.exists(new_parent):
                raise ValueError(f"no such node: {new_parent!r}")
            # a node can never move under itself or one of its own descendants
            p = new_parent
            while p is not None:
                if forest.identity(p) == forest.identity(stem):
                    raise ValueError("a node cannot move into its own subtree")
                p = forest.parent_stem(p)
        if forest.identity(new_stem) == forest.identity(stem):
            if new_stem == stem:
                return new_stem  # already there
            # case-only move: fall through and rename the spelling
        final_name = self._free_name(new_parent, name, stem)
        new_stem = forest.child_stem(new_parent, final_name)
        old_parent = forest.parent_stem(stem)
        if old_parent is not None and self.exists(old_parent):
            status, prose = forest.split_content(self.read_raw(old_parent))
            self.write_raw(
                old_parent,
                forest.join_content(status, forest.scratch_dash_line(prose, name)),
            )
        if new_parent is not None:
            pstatus, pprose = forest.split_content(self.read_raw(new_parent))
            if final_name not in forest.child_names(pprose):  # adopt a ghost ref
                if pprose and not pprose.endswith("\n"):
                    pprose += "\n"
                pprose += f"- {final_name}\n"
            self.write_raw(new_parent, forest.join_content(pstatus, pprose))
        self._cascade_rename_files(stem, new_stem)
        self._follow_last_position(stem, new_stem)
        return new_stem

    def _follow_last_position(self, old_stem: str, new_stem: str) -> None:
        """If the saved last position lived in the moved subtree, follow it —
        a stale stem would materialize as a stray on the next open."""
        last = self.get_state().get("last_position")
        if last:
            old_lineage = forest.parse(old_stem)
            last_lineage = forest.parse(last)
            if last_lineage[: len(old_lineage)] == old_lineage:
                rest = last_lineage[len(old_lineage):]
                self.set_state(forest.build(forest.parse(new_stem) + rest))

    def rename(self, stem: str, new_name: str) -> str:
        """Rename a node in place. Filenames carry the lineage, so a rename
        cascades through filenames only: the node's file and every
        materialized descendant's file re-prefix, and (for non-roots) the
        parent's dash line follows. No other text is touched. A name
        clash auto-renames (x, x 2, …), as moves do — the target may be
        an orphan file the tree cannot show."""
        if not forest.valid_name(new_name):
            raise ValueError(f"invalid name: {new_name!r}")
        path = forest.parse(stem)
        parent = forest.build(path[:-1]) if len(path) > 1 else None
        final_name = self._free_name(parent, new_name, stem)
        new_stem = forest.child_stem(parent, final_name)
        if new_stem == stem:
            return new_stem
        # a case-only (or accent-spelling-only) change is the same node:
        # _other_exists's except_stem lets it through so the displayed
        # spelling can be corrected
        if not self.exists(stem):
            raise ValueError(f"no such node: {stem!r}")
        self._cascade_rename_files(stem, new_stem)
        if parent is not None:
            status, prose = forest.split_content(self.read_raw(parent))
            prose = forest.replace_dash_line(prose, path[-1], final_name)
            self.write_raw(parent, forest.join_content(status, prose))
        return new_stem

    def _cascade_rename_files(self, old_stem: str, new_stem: str) -> None:
        """Rename a node's file and every materialized descendant's file
        (matched by parsed lineage, so escaped look-alikes never match).
        Text is untouched."""
        self._path(old_stem).rename(self._path(new_stem))
        old_path = forest.parse(old_stem)
        new_path = forest.parse(new_stem)
        old_key = forest.identity(forest.build(old_path))
        for p in self.nodes.glob("*.txt"):
            desc = forest.parse(forest.canonical_stem(p.stem))
            if forest.identity(forest.build(desc[: len(old_path)])) == old_key:
                p.rename(
                    self.nodes
                    / f"{forest.build(new_path + desc[len(old_path):])}.txt"
                )
        self._remap_pinned(old_stem, new_stem)

    def merge(self, stem: str) -> str:
        """Merge a node into its parent: the node's prose — dash lines and
        all, so its children re-parent to the grandparent — takes the
        place of the node's own dash line in the parent's prose, its
        file is deleted, and its materialized children cascade-rename to
        the new lineage. A name clash auto-renames (x, x 2, …), the dash
        line in the merged prose following — a clash is either a
        sibling of the same name or a file already sitting at the target
        stem. The node's status is dropped: the parent has one status of
        its own. Returns the parent's stem."""
        parent = forest.parent_stem(stem)
        if parent is None:
            raise ValueError("a root has no parent to merge into")
        if not self.exists(stem):
            raise ValueError(f"no such node: {stem!r}")
        _, prose = forest.split_content(self.read_raw(stem))
        pstatus, pprose = forest.split_content(self.read_raw(parent))
        # the children join the parent: a name clash auto-renames, the
        # dash line in the merged prose following. The node's own name is
        # freed — its dash line is the one being replaced.
        taken = {
            forest.identity(forest.child_stem(parent, name))
            for name in forest.child_names(pprose)
        }
        taken.discard(forest.identity(stem))
        moves: list[tuple[str, str]] = []
        for name in forest.child_names(prose):
            final = name
            i = 2
            while (
                forest.identity(forest.child_stem(parent, final)) in taken
                or (
                    # the node's own stem is not a clash: the unlink below
                    # frees it, so a child of the same name takes it over
                    forest.identity(forest.child_stem(parent, final))
                    != forest.identity(stem)
                    and self.exists(forest.child_stem(parent, final))
                )
            ):
                final = f"{name} {i}"
                i += 1
            taken.add(forest.identity(forest.child_stem(parent, final)))
            if final != name:
                prose = forest.replace_dash_line(prose, name, final)
            moves.append((name, final))
        # every merged child must name a legal file on both sides — the
        # old stem it renames from and the new one it renames to — and
        # the check runs before anything is written: the whole merge is
        # rejected, never a partial one
        for name, final in moves:
            self._path(forest.child_stem(stem, name))
            self._path(forest.child_stem(parent, final))
        # the prose block takes the dash line's place; an empty note
        # just scratches the line. The verbose merge leaves the prose
        # as its own labeled block: the node's name, a --- separator,
        # then the prose — set off by blank lines
        prose = prose.rstrip("\n")
        if prose:
            if self._preference("verbose_merge"):
                prose = f"\n{forest.own_name(stem)}:\n---\n{prose}\n"
            pprose = forest.replace_dash_line_with_block(
                pprose, forest.own_name(stem), prose
            )
        else:
            pprose = forest.scratch_dash_line(pprose, forest.own_name(stem))
        self.write_raw(parent, forest.join_content(pstatus, pprose))
        # the note's own file goes BEFORE the cascade: a child named like
        # the node itself renames onto the node's stem, and the unlink
        # must never take the renamed file with it
        self._unpin_stem(stem)  # the merged note itself no longer exists
        self._path(stem).unlink(missing_ok=True)
        # the materialized children follow: files cascade to the new lineage
        for old, new in moves:
            if self.exists(forest.child_stem(stem, old)):
                self._cascade_rename_files(
                    forest.child_stem(stem, old), forest.child_stem(parent, new)
                )
        return parent

    # --- home & app state ---

    def roots(self) -> list[dict]:
        """The forest: stems without an unescaped underscore, alphabetical.

        A stable order on purpose: status edits and prose saves touch the
        files, and the view must not reorder itself under the cursor."""
        out = []
        hide = self._preference("hide_archived")
        seen: set[str] = set()
        for path in self.nodes.glob("*.txt"):
            stem = forest.canonical_stem(path.stem)
            key = forest.identity(stem)
            if key in seen:
                continue
            if not forest.is_root(stem):
                continue
            seen.add(key)
            status, prose = forest.split_content(path.read_text(encoding="utf-8"))
            kids, _, _ = self._child_summary(stem, prose, hide)
            out.append({
                "stem": stem,
                "name": forest.parse(stem)[0],
                "status": status,
                "hint": self._hint(prose),
                # direct children, written or not — the visible ones when
                # archived are hidden
                "n_children": len(kids),
                "statuses": [kid[3] for kid in kids],
            })
        out.sort(key=lambda r: r["name"].lower())
        return out

    def forest_payload(self) -> dict:
        """The tree view's whole forest in one read: the roots in home
        order, and every node reachable from them — ghosts included.

        Light on purpose: the map needs name, parent, status, the ghost
        flag and the card's three-line hint; the full prose and the
        children lists stay behind the node endpoint, fetched only for
        the one expanded node. The walk is the same truth path as home
        and the node page — dash lines declare children, and only
        existing files are descended into — so the map can never
        disagree with the cards."""
        hide = self._preference("hide_archived")
        pinned = self._pinned_keys()
        nodes: list[dict] = []
        seen: set[str] = set()

        def visit(stem: str, name: str, parent: str | None, raw: str | None) -> None:
            status, prose = forest.split_content(raw)
            rows, n_done, n_archived = self._child_summary(stem, prose, hide)
            kids = [(row[0], row[1], row[2]) for row in rows]
            nodes.append({
                "stem": stem,
                "name": name,
                "parent": parent,
                "status": status,
                "ghost": raw is None,
                # the card's three-line excerpt, exactly the classic cards'
                "hint": self._hint(prose),
                # direct children, written or not — the visible ones
                "n_children": len(kids),
                # how many of them are done / archived (all of them, not
                # just the visible): the header's bulk actions act on those
                "n_done": n_done,
                "n_archived": n_archived,
                # the map's yellow star; orthogonal to status
                "pinned": self._pinned_key(stem) in pinned,
            })
            for child_name, cstem, craw in kids:
                visit(cstem, child_name, stem, craw)

        root_stems = []
        for path in self.nodes.glob("*.txt"):
            stem = forest.canonical_stem(path.stem)
            key = forest.identity(stem)
            if key in seen or not forest.is_root(stem):
                continue
            seen.add(key)
            root_stems.append(stem)
        root_stems.sort(key=lambda s: forest.parse(s)[0].lower())
        for stem in root_stems:
            visit(stem, forest.parse(stem)[0], None, self.read_raw(stem))
        return {"roots": root_stems, "nodes": nodes}

    def orphans(self) -> list[str]:
        """Files in nodes/ that nothing in the tree reaches: not roots, and
        not derived from any dash line of any reachable node. These only
        arise from edits made outside the app (which it follows, never
        performs)."""
        by_key: dict[str, str] = {}
        for path in self.nodes.glob("*.txt"):
            stem = forest.canonical_stem(path.stem)
            by_key.setdefault(forest.identity(stem), stem)
        reachable: set[str] = set()
        stack = [stem for stem in by_key.values() if forest.is_root(stem)]
        while stack:
            stem = stack.pop()
            key = forest.identity(stem)
            if key in reachable:
                continue
            reachable.add(key)
            raw = self.read_raw(stem)
            if raw is None:
                continue
            _, prose = forest.split_content(raw)
            for _, cstem in self._child_stems(stem, prose):
                child = forest.identity(cstem)
                if child in by_key and child not in reachable:
                    stack.append(by_key[child])
        return sorted(stem for key, stem in by_key.items() if key not in reachable)

    def sweep(self) -> int:
        """Delete every orphan file. Returns the number removed."""
        count = 0
        for stem in self.orphans():
            try:
                self._path(stem).unlink(missing_ok=True)
            except ValueError:
                # a hand-made file with an illegal name — the app cannot
                # even name it; the fix lives outside the app
                continue
            count += 1
        return count

    def promote_orphan(self, stem: str) -> str:
        """Promote an orphan to a root: every underscore in its filename
        doubles, so the raw text becomes one root name. The file's
        content is untouched. A name clash auto-renames, as moves do."""
        stem = forest.canonical_stem(stem)
        self._path(stem)  # validates the stem
        if stem not in self.orphans():
            raise ValueError(f"not an orphan: {stem!r}")
        final_name = stem
        i = 2
        while self._other_exists(forest.escape(final_name), stem):
            final_name = f"{stem} {i}"
            i += 1
        new_stem = forest.escape(final_name)
        self._path(stem).rename(self._path(new_stem))
        return new_stem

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
            state["forests"] = [{"nodes_dir": nodes_dir, "last_position": last}]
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
        entry = {"nodes_dir": current, "last_position": None}
        return forests + [entry], entry

    def get_state(self) -> dict:
        """The API's view: the current forest's path and last position,
        plus the list of every forest ever chosen, and its per-forest
        preferences."""
        state = self._read_state()
        current = self._current(state)
        forests, entry = self._ensure_entry(state.get("forests", []), current)
        return {
            "last_position": entry.get("last_position"),
            "nodes_dir": current,
            "forests": forests,
            # the remote is a local setting: the forest's git repo holds the
            # notes, this gitignored file remembers where to push them
            "remote": entry.get("remote"),
            # pinned notes are per-forest, local view state — never in notes
            "pinned_stems": [s for s in entry.get("pinned_stems", []) if isinstance(s, str)],
            # tree map layout: only root placements; children re-settle
            "tree_root_positions": entry.get("tree_root_positions", {}),
            # the tree map's focus slider: how strongly cards recede from
            # the selected node (0 = none, 1 = the full curve)
            "tree_emphasis": self._tree_emphasis(entry),
            **{
                key: bool(entry.get(key, default))
                for key, default in PREFERENCE_DEFAULTS.items()
            },
        }

    def set_state(self, last_position: str | None) -> None:
        """Record the last position — for the CURRENT forest only. Every
        forest in the list carries its own."""
        state = self._read_state()
        current = self._current(state)
        forests, entry = self._ensure_entry(state.get("forests", []), current)
        entry["last_position"] = last_position
        state["current"] = current
        state["forests"] = forests
        self._write_state(state)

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

    def set_tree_root_positions(self, positions: dict) -> dict:
        """Persist per-forest root x/y seeds; children are not stored."""
        clean: dict[str, dict] = {}
        for stem, pos in positions.items():
            if not isinstance(stem, str) or not forest.valid_name(stem) or not isinstance(pos, dict):
                continue
            try:
                x = float(pos.get("x"))
                y = float(pos.get("y"))
            except (TypeError, ValueError):
                continue
            if not math.isfinite(x) or not math.isfinite(y):
                continue
            clean[stem] = {"x": x, "y": y}
        state = self._read_state()
        current = self._current(state)
        forests, entry = self._ensure_entry(state.get("forests", []), current)
        entry["tree_root_positions"] = clean
        state["current"] = current
        state["forests"] = forests
        self._write_state(state)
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

    def _wsl_distro(self) -> str:
        return os.environ.get("KEEPING_TRACK_WSL_DISTRO", "Ubuntu")

    def _windows_dir(self, dir_str: str) -> str:
        """The Windows spelling of a folder — Explorer's own view, including
        the \\wsl.localhost view of a Linux folder. Used to open a folder
        from WSL and to read settings written on the POSIX side."""
        text = dir_str.strip()
        if text.startswith(("\\\\", "//")):
            parts = [p for p in text.replace("\\", "/").split("/") if p]
            return "\\\\" + "\\".join(parts)
        if (
            len(text) >= 3
            and text[0].isalpha()
            and text[1] == ":"
            and text[2] in "\\/"
        ):
            return text.replace("/", "\\")
        parts = [p for p in text.replace("\\", "/").split("/") if p]
        if (
            parts[:1] == ["mnt"]
            and len(parts) > 2
            and len(parts[1]) == 1
            and parts[1].isalpha()
        ):
            return parts[1].upper() + ":\\" + "\\".join(parts[2:])
        if text.startswith("/"):
            return "\\\\wsl.localhost\\" + self._wsl_distro() + "\\" + "\\".join(parts)
        return dir_str

    def _plain_dir(self, dir_str: str) -> str:
        """A spelling Path understands on this platform. On POSIX, WSL's UNC
        view (\\\\wsl.localhost\\Ubuntu\\home\\…) is /home/… and a drive path
        is /mnt/<letter>/…; on Windows the reverse holds."""
        if sys.platform.startswith("win"):
            return self._windows_dir(dir_str)
        text = dir_str.strip()
        slashed = text.replace("\\", "/")
        parts = [part for part in slashed.split("/") if part]
        marker = parts[0] if parts else ""
        if (
            text.startswith(("\\\\", "//", "\\wsl", "/wsl"))
            and marker in ("wsl.localhost", "wsl$")
            and len(parts) > 1
        ):
            return "/" + "/".join(parts[2:])  # drop \\wsl.localhost\distro
        if (
            len(text) >= 3
            and text[0].isalpha()
            and text[1] == ":"
            and text[2] in "\\/"
        ):
            rest = text[3:].replace("\\", "/")
            return f"/mnt/{text[0].lower()}/{rest}"
        return dir_str

    def resolve_dir(self, dir_str: str) -> Path:
        """Resolve a directory the way every forest does: ~ expands,
        relative paths anchor at the repo root (the settings file's
        parent), and Windows spellings mean the same folder under WSL."""
        path = Path(self._plain_dir(dir_str)).expanduser()
        if not path.is_absolute():
            return (self.settings_file.parent / path).resolve()
        return path.resolve()

    def _explorer_exe(self) -> str | None:
        """Explorer on PATH, or in the Windows directory on Windows."""
        found = shutil.which("explorer.exe")
        if found:
            return found
        if sys.platform.startswith("win"):
            candidate = Path(os.environ.get("WINDIR", r"C:\Windows")) / "explorer.exe"
            if candidate.is_file():
                return str(candidate)
        return None

    def _powershell_exe(self) -> str | None:
        found = shutil.which("powershell.exe")
        if found:
            return found
        if sys.platform.startswith("win"):
            candidate = (
                Path(os.environ.get("WINDIR", r"C:\Windows"))
                / "System32"
                / "WindowsPowerShell"
                / "v1.0"
                / "powershell.exe"
            )
            if candidate.is_file():
                return str(candidate)
        return None

    def _reveal_in_explorer(self, dir_str: str, explorer: str) -> bool:
        """Open a folder through PowerShell and bring its window forward.
        One home for Windows and WSL: a detached process may not steal
        focus from the browser, so the script finds the exact window and
        grants itself the right to activate it with a brief Alt key."""
        powershell = self._powershell_exe()
        if not powershell:
            return False
        target = self._windows_dir(dir_str).replace("'", "''")
        slashed = target.replace("\\", "/")
        url = (
            "file:" + slashed
            if slashed.startswith("//")
            else "file:///" + slashed.lstrip("/")
        )
        script = f"""
$p = '{target}';
Start-Process explorer.exe -ArgumentList ('"' + $p + '"');
Start-Sleep -Milliseconds 600;
Add-Type @"
using System;
using System.Runtime.InteropServices;
public class KtFocus {{
  [DllImport("user32.dll")] public static extern bool ShowWindow(IntPtr h, int n);
  [DllImport("user32.dll")] public static extern bool SetForegroundWindow(IntPtr h);
  [DllImport("user32.dll")] public static extern void keybd_event(byte vk, byte scan, uint flags, UIntPtr extra);
}}
"@
$leaf = Split-Path $p -Leaf;
$url = '{url}';
$sh = New-Object -ComObject Shell.Application;
$wins = @($sh.Windows() | Where-Object {{ ($_.LocationURL -and $_.LocationURL.StartsWith($url, [System.StringComparison]::OrdinalIgnoreCase)) -or $_.LocationName -eq $leaf }});
if ($wins.Count) {{
  $h = [IntPtr]$wins[-1].HWND;
  [KtFocus]::ShowWindow($h, 9) | Out-Null;
  # a background process may not steal focus until it sees a key event
  [KtFocus]::keybd_event(0x12, 0, 0, [UIntPtr]::Zero);
  [KtFocus]::keybd_event(0x12, 0, 2, [UIntPtr]::Zero);
  [KtFocus]::SetForegroundWindow($h) | Out-Null;
}} else {{
  $ws = New-Object -ComObject WScript.Shell;
  $null = $ws.AppActivate($leaf);
}}
"""
        subprocess.Popen(
            [
                powershell,
                "-NoProfile",
                "-ExecutionPolicy",
                "Bypass",
                "-Command",
                script,
            ],
            cwd=str(Path(explorer).parent),
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            start_new_session=True,
        )
        return True

    def open_dir(self, dir_str: str) -> str:
        """Reveal a directory in the OS file manager (Finder, Explorer,
        …). Resolves the path the way every forest does; it must exist.
        Popen, not run: the file manager stays open when we move on."""
        path = self.resolve_dir(dir_str)
        if not path.is_dir():
            raise ValueError(f"not a directory: {path}")
        if sys.platform == "darwin":
            subprocess.Popen(["open", str(path)])
        else:
            explorer = self._explorer_exe()
            if explorer and self._reveal_in_explorer(dir_str, explorer):
                return str(path)
            if explorer:
                subprocess.Popen([explorer, self._windows_dir(dir_str)])
            else:
                subprocess.Popen(["xdg-open", str(path)])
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

    def zip_archive(self) -> bytes:
        """The whole corpus as one zip: every note in the current forest,
        orphans included — a backup copy, or a corpus to share. Flat at
        the zip root, the stems as names: the forest's own shape."""
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
            for path in sorted(self.nodes.glob("*.txt")):
                z.write(path, path.name)
        return buf.getvalue()


class SnapshotStore(Store):
    """A snapshot view of one forest: current stays the folder the store
    was created with, so a background job keeps resolving that forest's
    remote, preferences, and last position even after the app switches
    to another one. Read-only by convention — the app's own store does
    the writing."""

    def _current(self, state: dict) -> str:
        return str(self.nodes)
