"""Per-forest git sync: one home for every git command.

Only the notes and .gitattributes are tracked. settings.json stays local —
it holds the forest's remote URL alongside its preferences, but is never
committed. Pushing is explicit; pulling happens on startup and as part of
an explicit sync. Conflicts abort the rebase and are reported, never
resolved by guessing.
"""
from __future__ import annotations

import os
import subprocess
from pathlib import Path

from .store import Store

COMMIT_NAME = "keeping-track"
COMMIT_EMAIL = "keeping-track@localhost"
PATHSPECS = ("*.txt", ".gitattributes")
GITATTRIBUTES = "*.txt text eol=lf\n"


class SyncError(RuntimeError):
    """A git operation failed in a way the UI must report out loud."""


def _run(path: Path, *args: str, check: bool = True) -> subprocess.CompletedProcess[str]:
    env = os.environ.copy()
    env["GIT_TERMINAL_PROMPT"] = "0"  # never hang on an interactive login
    result = subprocess.run(
        ["git", "-C", str(path), *args],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        env=env,
    )
    if check and result.returncode:
        detail = (result.stderr or result.stdout or f"git {args[0]} failed").strip()
        raise SyncError(detail)
    return result


def repo_root(path: Path) -> Path | None:
    """Only a repo whose root IS the forest counts — never a parent repo."""
    result = _run(path, "rev-parse", "--show-toplevel", check=False)
    if result.returncode:
        return None
    root = Path(result.stdout.strip())
    return root if root.resolve() == path.resolve() else None


def _branch(path: Path) -> str:
    return _run(path, "symbolic-ref", "--short", "HEAD", check=False).stdout.strip() or "main"


def _gitattributes(path: Path) -> None:
    """Keep Windows checkouts from turning every LF into a phantom diff."""
    attrs = path / ".gitattributes"
    if not attrs.exists():
        attrs.write_text(GITATTRIBUTES, encoding="utf-8")


def _ensure_repo(path: Path) -> None:
    if repo_root(path) is not None:
        return
    _run(path, "init", "-b", "main")
    _gitattributes(path)


def _origin(path: Path, remote: str) -> None:
    """Point origin at the configured URL, creating the remote if needed."""
    current = _run(path, "remote", "get-url", "origin", check=False)
    if current.returncode:
        _run(path, "remote", "add", "origin", remote)
    elif current.stdout.strip() != remote:
        _run(path, "remote", "set-url", "origin", remote)


def _has_commits(path: Path) -> bool:
    return _run(path, "rev-parse", "--verify", "HEAD", check=False).returncode == 0


def _basic_state(remote: str | None, is_repo: bool = False) -> dict:
    return {
        "remote": remote,
        "has_remote": bool(remote),
        "is_repo": is_repo,
        "branch": None,
        "dirty": False,
        "ahead": 0,
        "behind": 0,
    }


def status(store: Store) -> dict:
    """Machine-readable state: no parsed git prose, no locale dependence."""
    remote = store.get_remote()
    path = store.nodes
    root = repo_root(path)
    if root is None:
        return _basic_state(remote)
    state = _basic_state(remote, True)
    state["branch"] = _branch(path)
    dirty = _run(path, "status", "--porcelain", "-z", "--", *PATHSPECS, check=False)
    state["dirty"] = bool(dirty.stdout)
    upstream = _run(
        path, "rev-parse", "--abbrev-ref", "--symbolic-full-name", "@{u}", check=False
    )
    if upstream.returncode == 0 and upstream.stdout.strip():
        counts = _run(
            path, "rev-list", "--left-right", "--count", "HEAD...@{u}", check=False
        )
        if counts.returncode == 0:
            parts = counts.stdout.split()
            if len(parts) == 2:
                state["ahead"], state["behind"] = int(parts[0]), int(parts[1])
    return state


def configure(store: Store) -> dict:
    """Apply the locally stored remote to the forest, init-ing if needed."""
    path = store.nodes
    remote = store.get_remote()
    _ensure_repo(path)
    _gitattributes(path)
    if remote:
        _origin(path, remote)
    else:
        if _run(path, "remote", "get-url", "origin", check=False).returncode == 0:
            _run(path, "remote", "remove", "origin")
    return status(store)


def _stage(path: Path) -> tuple[bool, list[str]]:
    _gitattributes(path)
    # 'git add -- *.txt' fails when a forest has no notes yet, so ask
    # status for the exact paths first, then stage only those.
    raw = _run(path, "status", "--porcelain", "-z", "--", *PATHSPECS).stdout
    records = [record for record in raw.split("\0") if record]
    paths: list[str] = []
    i = 0
    while i < len(records):
        record = records[i]
        paths.append(record[3:])
        if record[:1] in ("R", "C") and i + 1 < len(records):
            i += 1  # the second record is the rename's old path
        i += 1
    if not paths:
        return False, []
    _run(path, "add", "-A", "--", *paths)
    probe = _run(path, "diff", "--cached", "--quiet", "--", *paths, check=False)
    if probe.returncode not in (0, 1):
        raise SyncError((probe.stderr or "could not inspect staged notes").strip())
    names = _run(path, "diff", "--cached", "--name-only", "-z", "--", *paths)
    staged = [name for name in names.stdout.split("\0") if name]
    return probe.returncode == 1, staged


def _commit(path: Path, staged: list[str]) -> None:
    stems = []
    for name in staged:
        if name.endswith(".txt"):
            stem = Path(name).stem
            if stem not in stems:
                stems.append(stem)
    if stems:
        shown = ", ".join(stems[:5])
        if len(stems) > 5:
            shown += f" +{len(stems) - 5} more"
        message = f"notes: update {shown}"
    else:
        message = "notes: repo setup"
    _run(
        path,
        "-c",
        f"user.name={COMMIT_NAME}",
        "-c",
        f"user.email={COMMIT_EMAIL}",
        "commit",
        "-m",
        message,
    )


def _pull(path: Path) -> bool:
    """Rebase local commits on the remote. False means there was nothing
    to pull — an empty remote has no branch yet, which is not an error."""
    _run(path, "fetch", "origin")
    branch = _branch(path)
    branch_on_remote = _run(
        path, "ls-remote", "--exit-code", "--heads", "origin", branch, check=False
    )
    if branch_on_remote.returncode:
        return False
    result = _run(
        path,
        "-c",
        f"user.name={COMMIT_NAME}",
        "-c",
        f"user.email={COMMIT_EMAIL}",
        "pull",
        "--rebase",
        "origin",
        branch,
        check=False,
    )
    if result.returncode:
        _run(path, "rebase", "--abort", check=False)
        raise SyncError("pull conflict — resolve it in a terminal before syncing again")
    return True


def _push(path: Path) -> None:
    if not _has_commits(path):
        return
    upstream = _run(
        path, "rev-parse", "--abbrev-ref", "--symbolic-full-name", "@{u}", check=False
    )
    args = ["push", "origin", "HEAD"]
    if upstream.returncode:
        args.insert(1, "-u")
    _run(path, *args)


def sync(store: Store) -> dict:
    """Explicit sync: stage the notes, one commit for the batch, pull, push."""
    remote = store.get_remote()
    if not remote:
        return {
            "status": "no-remote",
            "message": "no remote for this forest",
            **_basic_state(None),
        }
    path = store.nodes
    _ensure_repo(path)
    _origin(path, remote)
    changed, staged = _stage(path)
    committed = False
    if changed:
        _commit(path, staged)
        committed = True
    pulled = _pull(path)
    _push(path)
    return {
        "status": "synced",
        "committed": committed,
        "pulled": pulled,
        "message": "synced" if committed or pulled else "already up to date",
        **status(store),
    }


def startup_pull(store: Store) -> dict:
    """Pull the current forest on launch — but never over local changes."""
    remote = store.get_remote()
    if not remote:
        return {"status": "skipped", **_basic_state(None)}
    if repo_root(store.nodes) is None:
        return {"status": "skipped", **_basic_state(remote)}
    if status(store)["dirty"]:
        return {
            "status": "skipped-dirty",
            "message": "local notes changed — pull skipped until you sync",
            **status(store),
        }
    try:
        pulled = _pull(store.nodes)
    except SyncError as exc:
        return {"status": "conflict", "message": str(exc), **status(store)}
    return {
        "status": "pulled" if pulled else "up-to-date",
        "pulled": pulled,
        **status(store),
    }
