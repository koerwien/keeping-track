"""Per-forest git sync: one home for every git command.

Only the notes and .gitattributes are tracked. settings.json stays local —
it holds the forest's remote URL alongside its preferences, but is never
committed. Pushing is explicit; pulling happens on startup and as part of
an explicit sync. Conflicts abort the rebase and are reported, never
resolved by guessing. Credentials live in the OS keychain via git's
credential helper: a sync with none stored reports auth-required, and the
UI hands one over — never a terminal prompt, never settings.json.
"""
from __future__ import annotations

import os
import subprocess
import threading
import urllib.parse
from pathlib import Path

from .store import Store

COMMIT_NAME = "keeping-track"
COMMIT_EMAIL = "keeping-track@localhost"
PATHSPECS = ("*.txt", ".gitattributes")
GITATTRIBUTES = "*.txt text eol=lf\n"
FETCH_TIMEOUT = 60  # seconds; a background fetch must not hang

# One git mutation at a time: the background fetch and an explicit sync
# share refs, and a fetch must never collide with a pull or a push.
_LOCK = threading.Lock()


class SyncError(RuntimeError):
    """A git operation failed in a way the UI must report out loud."""


def _run(
    path: Path,
    *args: str,
    check: bool = True,
    input: str | None = None,
    timeout: float | None = None,
) -> subprocess.CompletedProcess[str]:
    env = os.environ.copy()
    env["GIT_TERMINAL_PROMPT"] = "0"  # never hang on an interactive login
    # nor on a GUI prompt: editors plant askpass handlers in the
    # environment (VS Code's GIT_ASKPASS hangs forever when nothing
    # answers it). Empty means unset — git fails loudly instead.
    env["GIT_ASKPASS"] = ""
    env["SSH_ASKPASS"] = ""
    env["GIT_CONFIG_COUNT"] = "1"
    env["GIT_CONFIG_KEY_0"] = "core.askpass"
    env["GIT_CONFIG_VALUE_0"] = ""
    try:
        result = subprocess.run(
            ["git", "-C", str(path), *args],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            env=env,
            input=input,
            timeout=timeout,
        )
    except subprocess.TimeoutExpired as exc:
        raise SyncError(f"git {args[0]} timed out") from exc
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
    with _LOCK:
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


def fetch(store: Store) -> dict:
    """Refresh origin's refs, read-only: no commit, no pull, no push. The
    returned `behind` is only as fresh as this fetch. A remote without the
    branch yet is not an error — there is simply nothing to be behind."""
    remote = store.get_remote()
    root = repo_root(store.nodes)
    if not remote:
        return _basic_state(None, root is not None)
    if root is None:
        return _basic_state(remote)
    with _LOCK:
        _origin(store.nodes, remote)
        _run(store.nodes, "fetch", "origin", timeout=FETCH_TIMEOUT)
    return status(store)


def _host(remote: str) -> str | None:
    """The https host of the remote — None for anything else: ssh remotes
    use keys, not stored credentials."""
    if not remote.startswith("https://"):
        return None
    return urllib.parse.urlsplit(remote).hostname


def _has_stored_credential(path: Path, host: str) -> bool:
    """Ask git's credential machinery whether a helper holds a token for
    this host. Fill wants to prompt when nothing is stored — terminal
    prompts stay disabled, so 'nothing stored' is a non-zero exit. This
    reads the exit code, never git's (localized) prose; stdout may hold
    the secret and is discarded."""
    result = _run(
        path,
        "credential",
        "fill",
        check=False,
        input=f"protocol=https\nhost={host}\n\n",
    )
    return result.returncode == 0


def save_credential(store: Store, username: str, password: str) -> dict:
    """Store a token in the OS keychain via git's credential helper —
    handed over on stdin, never on the command line, and never written
    to settings.json or a log. A follow-up fill proves a helper took it,
    so a missing credential helper fails loudly here, not at the sync."""
    remote = store.get_remote()
    host = _host(remote or "")
    if not host:
        raise ValueError("no https remote to store a credential for")
    if not username or not password:
        raise ValueError("username and password are required")
    _run(
        store.nodes,
        "credential",
        "approve",
        input=(
            f"protocol=https\nhost={host}\n"
            f"username={username}\npassword={password}\n"
        ),
    )
    if not _has_stored_credential(store.nodes, host):
        raise SyncError("no credential helper configured — the token was not stored")
    return status(store)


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
    with _LOCK:
        _ensure_repo(path)
        _origin(path, remote)
        host = _host(remote)
        if host and not _has_stored_credential(path, host):
            return {
                "status": "auth-required",
                "message": f"no stored credential for {host}",
                "host": host,
                **status(store),
            }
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


def reset(store: Store) -> dict:
    """Reset the forest's notes to the remote state: local changes,
    new notes, and unpushed commits are discarded. The UI confirms
    before calling this — it is destructive by design."""
    remote = store.get_remote()
    if not remote:
        return {
            "status": "no-remote",
            "message": "no remote for this forest",
            **_basic_state(None),
        }
    path = store.nodes
    with _LOCK:
        _ensure_repo(path)
        _origin(path, remote)
        host = _host(remote)
        if host and not _has_stored_credential(path, host):
            return {"status": "auth-required", "host": host, **status(store)}
        _run(path, "fetch", "origin")
        branch = _branch(path)
        if _run(
            path, "ls-remote", "--exit-code", "--heads", "origin", branch, check=False
        ).returncode:
            return {
                "status": "no-remote-branch",
                "message": "the remote has no notes yet — nothing to reset to",
                **status(store),
            }
        _run(path, "reset", "--hard", f"origin/{branch}")
        _run(path, "clean", "-f", "--", "*.txt")
    return {
        "status": "reset",
        "message": "notes reset to the remote state",
        **status(store),
    }


def startup_pull(store: Store) -> dict:
    """Pull the current forest on launch — but never over local changes."""
    remote = store.get_remote()
    if not remote:
        return {"status": "skipped", **_basic_state(None)}
    if repo_root(store.nodes) is None:
        return {"status": "skipped", **_basic_state(remote)}
    host = _host(remote)
    if host and not _has_stored_credential(store.nodes, host):
        return {"status": "auth-required", "host": host, **status(store)}
    state = status(store)
    if state["dirty"]:
        # no pull over local edits — but a read-only fetch still tells
        # settings how far behind the remote is
        try:
            state = fetch(store)
        except SyncError:
            pass
        return {
            "status": "skipped-dirty",
            "message": "local notes changed — pull skipped until you sync",
            **state,
        }
    with _LOCK:
        try:
            pulled = _pull(store.nodes)
        except SyncError as exc:
            return {"status": "conflict", "message": str(exc), **status(store)}
    return {
        "status": "pulled" if pulled else "up-to-date",
        "pulled": pulled,
        **status(store),
    }
