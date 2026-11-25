"""Filesystem operations over the flat forest. All I/O lives here.

The app writes files only in the sanctioned ways (DESIGN.md §4.1):
set/remove the status line, capture (append a dash line + create the
derived file), delete (remove the file + scratch the dash line), and save
the prose block exactly as the user typed it — following dash-line edits,
since a changed line is a rename.
"""
from __future__ import annotations

import difflib
import json
from pathlib import Path

from . import forest


class Store:
    def __init__(self, nodes_dir: Path):
        self.nodes = Path(nodes_dir)
        self.nodes.mkdir(parents=True, exist_ok=True)
        # app state: disposable, per-machine, gitignored, outside nodes/
        self.state_dir = self.nodes.parent / ".keeping-track"
        self.state_dir.mkdir(parents=True, exist_ok=True)

    # --- paths ---

    def _path(self, stem: str) -> Path:
        if not stem or "/" in stem or "\\" in stem or stem in (".", ".."):
            raise ValueError(f"invalid stem: {stem!r}")
        return self.nodes / f"{stem}.txt"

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

    def read_node(self, stem: str) -> dict:
        raw = self.read_raw(stem)
        status, prose = forest.split_content(raw) if raw is not None else (None, "")
        path = forest.parse(stem)
        children = []
        for name in forest.child_names(prose):
            cstem = forest.child_stem(stem, name)
            craw = self.read_raw(cstem)
            cstatus, _ = forest.split_content(craw) if craw is not None else (None, "")
            children.append({
                "name": name,
                "stem": cstem,
                "status": cstatus,
                "exists": craw is not None,  # False → a ghost child
            })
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
            "exists": raw is not None,
        }

    def resolve(self, stem: str) -> dict:
        """Open-resolve by name: create the empty file if it doesn't exist.

        One rule, three consequences (DESIGN.md §2.3): ghosts materialize,
        outline-first authoring works, and orphans are adopted — never
        overwritten.
        """
        if not self.exists(stem):
            self.write_raw(stem, "")
        return self.read_node(stem)

    def write_prose(self, stem: str, prose: str) -> None:
        raw = self.read_raw(stem)
        status, old_prose = forest.split_content(raw) if raw is not None else (None, "")
        # A dash line edited in prose is a rename: the child file (and its
        # descendants) follow. Inserts stay ghosts; deletions orphan their
        # files — the outline-first and hidden-orphan flows are untouched.
        old_names = forest.child_names(old_prose)
        new_names = forest.child_names(prose)
        matcher = difflib.SequenceMatcher(a=old_names, b=new_names, autojunk=False)
        for tag, i1, i2, j1, j2 in matcher.get_opcodes():
            if tag != "replace":
                continue
            for k in range(min(i2 - i1, j2 - j1)):
                old_child = forest.child_stem(stem, old_names[i1 + k])
                new_child = forest.child_stem(stem, new_names[j1 + k])
                if self.exists(old_child) and not self.exists(new_child):
                    self._cascade_rename_files(old_child, new_child)
        self.write_raw(stem, forest.join_content(status, prose))

    def set_status(self, stem: str, status: str | None) -> None:
        raw = self.read_raw(stem)
        _, prose = forest.split_content(raw) if raw is not None else (None, "")
        self.write_raw(stem, forest.join_content(status, prose))

    # --- capture & delete ---

    def capture(self, parent: str | None, name: str, status: str | None) -> tuple[str, bool]:
        """The two-part capture: create the derived file (unless it already
        exists — then adopt it as-is, never overwrite) and append the
        `- <name>` line at the end of the parent's prose."""
        if not name or "/" in name or "\\" in name:
            raise ValueError(f"invalid name: {name!r}")
        stem = forest.child_stem(parent, name)
        created = not self.exists(stem)
        if created:
            self.write_raw(stem, forest.join_content(status, ""))
        if parent is not None:
            if not self.exists(parent):
                self.write_raw(parent, "")
            pstatus, prose = forest.split_content(self.read_raw(parent))
            if prose and not prose.endswith("\n"):
                prose += "\n"
            prose += f"- {name}\n"
            self.write_raw(parent, forest.join_content(pstatus, prose))
        return stem, created

    def delete(self, stem: str) -> bool:
        """The clean two-file delete: remove the node's file and scratch its
        dash line from the parent's text. The node's own children survive on
        disk as hidden orphans (DESIGN.md §3.3)."""
        path = self._path(stem)
        existed = path.exists()
        if existed:
            path.unlink()
        parent = forest.parent_stem(stem)
        if parent is not None and self.exists(parent):
            status, prose = forest.split_content(self.read_raw(parent))
            prose = forest.scratch_dash_line(prose, forest.parse(stem)[-1])
            self.write_raw(parent, forest.join_content(status, prose))
        return existed

    def rename(self, stem: str, new_name: str) -> str:
        """Rename a node in place. Filenames carry the lineage, so a rename
        cascades through filenames only: the node's file and every
        materialized descendant's file re-prefix, and (for non-roots) the
        parent's dash line follows. No other text is touched."""
        if not new_name or "/" in new_name or "\\" in new_name:
            raise ValueError(f"invalid name: {new_name!r}")
        path = forest.parse(stem)
        new_stem = forest.build(path[:-1] + [new_name])
        if new_stem == stem:
            return new_stem
        if self.exists(new_stem):
            raise ValueError(f"a node named {new_name!r} already exists here")
        if not self.exists(stem):
            raise ValueError(f"no such node: {stem!r}")
        self._cascade_rename_files(stem, new_stem)
        if len(path) > 1:
            parent = forest.build(path[:-1])
            status, prose = forest.split_content(self.read_raw(parent))
            prose = forest.replace_dash_line(prose, path[-1], new_name)
            self.write_raw(parent, forest.join_content(status, prose))
        return new_stem

    def _cascade_rename_files(self, old_stem: str, new_stem: str) -> None:
        """Rename a node's file and every materialized descendant's file
        (matched by parsed lineage, so escaped look-alikes never match).
        Text is untouched."""
        self._path(old_stem).rename(self._path(new_stem))
        old_path = forest.parse(old_stem)
        new_path = forest.parse(new_stem)
        for p in self.nodes.glob("*.txt"):
            desc = forest.parse(p.stem)
            if desc[: len(old_path)] == old_path:
                p.rename(
                    self.nodes
                    / f"{forest.build(new_path + desc[len(old_path):])}.txt"
                )

    # --- home & app state ---

    def roots(self) -> list[dict]:
        """The forest: stems without an unescaped underscore, newest-touched
        first (a view-level signal, never written back)."""
        out = []
        for path in self.nodes.glob("*.txt"):
            stem = path.stem
            if not forest.is_root(stem):
                continue
            status, _ = forest.split_content(path.read_text(encoding="utf-8"))
            out.append({
                "stem": stem,
                "name": forest.parse(stem)[0],
                "status": status,
                "mtime": path.stat().st_mtime,
            })
        out.sort(key=lambda r: r["mtime"], reverse=True)
        for entry in out:
            del entry["mtime"]
        return out

    def get_state(self) -> dict:
        path = self.state_dir / "last-position.json"
        if path.exists():
            return json.loads(path.read_text(encoding="utf-8"))
        return {"last_position": None}

    def set_state(self, last_position: str | None) -> None:
        path = self.state_dir / "last-position.json"
        path.write_text(
            json.dumps({"last_position": last_position}), encoding="utf-8"
        )
