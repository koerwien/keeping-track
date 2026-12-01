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


def test_fetch_reports_behind_without_pulling(forest):
    store, remote = forest
    store.capture(None, "root")
    git_sync.sync(store)

    clone = store.nodes.parent / "other"
    subprocess.run(["git", "clone", str(remote), str(clone)], check=True, capture_output=True)
    (clone / "from-other.txt").write_text("hello\n", encoding="utf-8")
    commit(clone, "other note")
    git(clone, "push")

    result = git_sync.fetch(store)
    assert result["has_remote"] is True
    assert result["behind"] == 1
    assert result["ahead"] == 0
    # read-only: the note is still not in the forest until an explicit sync
    assert not (store.nodes / "from-other.txt").exists()

    pulled = git_sync.sync(store)
    assert pulled["pulled"] is True
    assert (store.nodes / "from-other.txt").exists()
    assert git_sync.fetch(store)["behind"] == 0


def test_fetch_without_remote_does_not_touch_the_forest(tmp_path):
    store = Store(tmp_path / "forest", tmp_path / "settings.json")
    result = git_sync.fetch(store)
    assert result["has_remote"] is False
    assert not (store.nodes / ".git").exists()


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
    assert result["behind"] == 1  # a read-only fetch still ran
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


# a host nothing ever stores a credential for, so credential fill fails
# on every machine — the pre-check's answer does not depend on the keychain
FAKE_HOST_REMOTE = "https://kt-credential-test.invalid/example.git"


def https_forest(tmp_path):
    store = Store(tmp_path / "forest", tmp_path / "settings.json")
    store.set_remote(FAKE_HOST_REMOTE)
    git_sync.configure(store)
    return store


def test_sync_https_remote_without_credential_asks_for_auth(tmp_path):
    store = https_forest(tmp_path)
    store.capture(None, "root")

    result = git_sync.sync(store)
    assert result["status"] == "auth-required"
    assert result["host"] == "kt-credential-test.invalid"
    # the sync stopped before the network: nothing was committed
    assert git(store.nodes, "rev-parse", "--verify", "HEAD", check=False).returncode != 0


def test_save_credential_stores_the_token_and_lets_the_sync_proceed(tmp_path):
    store = https_forest(tmp_path)
    store.capture(None, "root")
    # an empty helper resets the inherited ones — the token goes to this
    # file only, never to the tester's real keychain
    creds = tmp_path / "credentials"
    git(store.nodes, "config", "credential.helper", "")
    git(store.nodes, "config", "--add", "credential.helper", f"store --file={creds}")

    result = git_sync.save_credential(store, "tester", "tok-123")
    assert result["is_repo"] is True
    assert "tester" in creds.read_text()
    assert "tok-123" in creds.read_text()

    # the stored credential satisfies the pre-check: the sync now gets as
    # far as the network (the fake host), not the credential prompt
    with pytest.raises(git_sync.SyncError):
        git_sync.sync(store)
    assert git(store.nodes, "rev-parse", "--verify", "HEAD").returncode == 0


def test_save_credential_requires_username_and_password(tmp_path):
    store = https_forest(tmp_path)
    with pytest.raises(ValueError):
        git_sync.save_credential(store, "", "tok-123")


def test_reset_discards_local_changes_and_matches_the_remote(forest):
    store, remote = forest
    store.capture(None, "root")
    git_sync.sync(store)
    committed = git(remote, "show", "main:root.txt").stdout

    # a local edit, a new note, and an unpushed commit — all go
    (store.nodes / "root.txt").write_text("local version\n", encoding="utf-8")
    (store.nodes / "new-local.txt").write_text("new\n", encoding="utf-8")
    store.capture(None, "another")
    commit(store.nodes, "local edit")
    assert git_sync.status(store)["ahead"] == 1

    # and a note pushed from elsewhere — the reset brings it in
    clone = store.nodes.parent / "other"
    subprocess.run(["git", "clone", str(remote), str(clone)], check=True, capture_output=True)
    (clone / "from-other.txt").write_text("hello\n", encoding="utf-8")
    commit(clone, "other note")
    git(clone, "push")

    result = git_sync.reset(store)
    assert result["status"] == "reset"
    assert (store.nodes / "root.txt").read_text(encoding="utf-8") == committed
    assert not (store.nodes / "new-local.txt").exists()
    assert not (store.nodes / "another.txt").exists()
    assert (store.nodes / "from-other.txt").read_text(encoding="utf-8") == "hello\n"
    assert git(store.nodes, "log", "-1", "--pretty=%s").stdout.strip() == "other note"


def test_reset_without_remote_does_not_touch_the_forest(tmp_path):
    store = Store(tmp_path / "forest", tmp_path / "settings.json")
    result = git_sync.reset(store)
    assert result["status"] == "no-remote"
    assert not (store.nodes / ".git").exists()
