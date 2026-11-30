import subprocess

import pytest

from keeping_track import git_sync
from keeping_track.store import Store


def git(path, *args, check=True):
    result = subprocess.run(
        ["git", "-C", str(path), *args], capture_output=True, text=True
    )
    if check and result.returncode:
        pytest.fail(f"git {args} failed: {result.stderr or result.stdout}")
    return result


def commit(path, message):
    git(path, "add", "-A")
    git(path, "-c", "user.name=test", "-c", "user.email=test@example.com",
        "commit", "-m", message)


def bare_remote(tmp_path, name="remote.git"):
    path = tmp_path / name
    subprocess.run(
        ["git", "init", "--bare", "-b", "main", str(path)],
        check=True,
        capture_output=True,
    )
    return path


@pytest.fixture()
def forest(tmp_path):
    path = tmp_path / "forest"
    path.mkdir()
    store = Store(path, tmp_path / "settings.json")
    store.set_remote(str(bare_remote(tmp_path)))
    git_sync.configure(store)
    return store, tmp_path / "remote.git"


def test_sync_without_remote_does_not_touch_the_forest(tmp_path):
    store = Store(tmp_path / "forest", tmp_path / "settings.json")
    result = git_sync.sync(store)
    assert result["status"] == "no-remote"
    assert not (store.nodes / ".git").exists()


def test_explicit_sync_commits_one_batch_and_pushes(forest):
    store, remote = forest
    store.capture(None, "root")
    store.capture("root", "kid")

    result = git_sync.sync(store)
    assert result["status"] == "synced"
    assert result["committed"] is True
    assert (store.nodes / ".gitattributes").read_text() == "*.txt text eol=lf\n"
    assert git(remote, "rev-list", "--count", "main").stdout.strip() == "1"
    assert "update root" in git(remote, "log", "-1", "--pretty=%s").stdout

    # settings.json stays local: it is not even inside the forest
    assert not (store.nodes / "settings.json").exists()
    assert "settings.json" not in git(store.nodes, "ls-files").stdout

    # a second sync with nothing new makes no commit
    again = git_sync.sync(store)
    assert again["committed"] is False
    assert git(remote, "rev-list", "--count", "main").stdout.strip() == "1"


def test_sync_pulls_changes_from_the_remote(forest):
    store, remote = forest
    store.capture(None, "root")
    git_sync.sync(store)

    clone = store.nodes.parent / "other"
    subprocess.run(["git", "clone", str(remote), str(clone)], check=True, capture_output=True)
    (clone / "from-other.txt").write_text("hello\n", encoding="utf-8")
    commit(clone, "other note")
    git(clone, "push")

    result = git_sync.sync(store)
    assert result["pulled"] is True
    assert (store.nodes / "from-other.txt").read_text(encoding="utf-8") == "hello\n"
    assert store.exists("from-other")


def test_startup_pull_skips_a_dirty_forest(forest):
    store, remote = forest
    store.capture(None, "root")
    git_sync.sync(store)

    clone = store.nodes.parent / "other"
    subprocess.run(["git", "clone", str(remote), str(clone)], check=True, capture_output=True)
    (clone / "from-other.txt").write_text("hello\n", encoding="utf-8")
    commit(clone, "other note")
    git(clone, "push")

    (store.nodes / "local.txt").write_text("unsynced\n", encoding="utf-8")
    result = git_sync.startup_pull(store)
    assert result["status"] == "skipped-dirty"
    assert not (store.nodes / "from-other.txt").exists()

    # after a sync everything is clean and the next launch pulls normally
    git_sync.sync(store)
    git(clone, "pull", "--rebase")
    (clone / "later.txt").write_text("later\n", encoding="utf-8")
    commit(clone, "later note")
    git(clone, "push")
    assert git_sync.startup_pull(store)["status"] == "pulled"
    assert (store.nodes / "later.txt").exists()


def test_conflict_aborts_the_rebase_and_reports_it(forest):
    store, remote = forest
    store.capture(None, "root")
    git_sync.sync(store)

    clone = store.nodes.parent / "other"
    subprocess.run(["git", "clone", str(remote), str(clone)], check=True, capture_output=True)
    (clone / "root.txt").write_text("remote version\n", encoding="utf-8")
    commit(clone, "remote edit")
    git(clone, "push")

    (store.nodes / "root.txt").write_text("local version\n", encoding="utf-8")
    with pytest.raises(git_sync.SyncError, match="pull conflict"):
        git_sync.sync(store)

    # the local commit survives, the rebase is gone, nothing was pushed
    assert "update root" in git(store.nodes, "log", "-1", "--pretty=%s").stdout
    assert not (store.nodes / ".git" / "rebase-merge").exists()
    assert not (store.nodes / ".git" / "rebase-apply").exists()
    assert "remote version" in git(remote, "show", "main:root.txt").stdout
