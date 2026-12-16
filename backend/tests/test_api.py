import json
import subprocess
import time

import pytest
from fastapi.testclient import TestClient

from keeping_track import main as kt_main
from keeping_track import sync_runtime
from keeping_track.main import create_app


@pytest.fixture()
def client(tmp_path):
    # the settings file must be isolated too — the default is the repo root
    app = create_app(tmp_path / "nodes", tmp_path / "settings.json")
    with TestClient(app) as c:
        yield c


def bare_remote(tmp_path, name="remote.git"):
    path = tmp_path / name
    subprocess.run(
        ["git", "init", "--bare", "-b", "main", str(path)],
        check=True,
        capture_output=True,
    )
    return path


def remote_commits(remote):
    """The remote's commit count — an empty remote counts as 0."""
    result = subprocess.run(
        ["git", "-C", str(remote), "rev-list", "--count", "main"],
        capture_output=True,
        text=True,
    )
    return result.stdout.strip() if result.returncode == 0 else "0"


def test_home_empty(client):
    home = client.get("/api/home").json()
    assert home["roots"] == []
    assert home["nodes_dir"]

def test_capture_and_node(client):
    stem = client.post(
        "/api/capture", json={"parent": None, "name": "welcome"}
    ).json()["stem"]
    assert stem == "welcome"

    node = client.get(f"/api/node/{stem}").json()
    assert node["name"] == "welcome"
    # a new root starts with no status: the segmented control decides later
    assert node["status"] is None

    client.post("/api/capture", json={"parent": stem, "name": "child one"})
    node = client.get(f"/api/node/{stem}").json()
    assert node["children"][0]["name"] == "child one"
    assert node["children"][0]["stem"] == "welcome_child one"


def test_resolve_creates_ghost(client):
    node = client.get("/api/node/ghost").json()
    assert node["exists"] is False
    client.post("/api/node/ghost/resolve")
    created = client.get("/api/node/ghost").json()
    assert created["exists"] is True
    assert created["status"] is None


def test_resolve_with_a_status_materializes_a_todo(client):
    # the classic card's and the map's unwritten chip: one write, in place
    client.post("/api/capture", json={"parent": None, "name": "root"})
    client.post("/api/capture", json={"parent": "root", "name": "ghost"})
    node = client.post(
        "/api/node/root_ghost/resolve", json={"status": "todo"}
    ).json()
    assert node["exists"] is True and node["status"] == "todo"
    child = client.get("/api/node/root").json()["children"][0]
    assert child["status"] == "todo" and child["exists"] is True


def test_save_prose_and_status(client):
    client.post("/api/capture", json={"parent": None, "name": "n"})
    client.put("/api/node/n", json={"prose": "hello\n"})
    node = client.get("/api/node/n").json()
    assert node["prose"] == "hello\n"

    client.patch("/api/node/n", json={"status": "todo"})
    assert client.get("/api/node/n").json()["status"] == "todo"

    client.patch("/api/node/n", json={"status": "done"})
    assert client.get("/api/node/n").json()["status"] == "done"

    client.patch("/api/node/n", json={"status": "archived"})
    assert client.get("/api/node/n").json()["status"] == "archived"


def test_archive_done_endpoint(client):
    client.post("/api/capture", json={"parent": None, "name": "root"})
    client.post("/api/capture", json={"parent": "root", "name": "done kid", "status": "done"})
    client.post("/api/capture", json={"parent": "root", "name": "todo kid", "status": "todo"})
    r = client.post("/api/node/root/archive-done")
    assert r.status_code == 200
    assert r.json()["stems"] == ["root_done kid"]
    node = client.get("/api/node/root").json()
    # the archived child hides from the payload (on by default)
    assert [c["name"] for c in node["children"]] == ["todo kid"]
    assert node["n_archived"] == 1


def test_delete_archived_endpoint(client):
    client.post("/api/capture", json={"parent": None, "name": "root"})
    client.post("/api/capture", json={"parent": "root", "name": "archived kid", "status": "archived"})
    client.post("/api/capture", json={"parent": "root", "name": "todo kid", "status": "todo"})
    r = client.post("/api/node/root/delete-archived")
    assert r.status_code == 200
    assert r.json()["deleted"] == 1
    node = client.get("/api/node/root").json()
    assert [c["name"] for c in node["children"]] == ["todo kid"]


def test_hide_archived_endpoint(client):
    client.post("/api/capture", json={"parent": None, "name": "root"})
    client.post("/api/capture", json={"parent": "root", "name": "archived kid", "status": "archived"})
    client.post("/api/capture", json={"parent": "root", "name": "todo kid", "status": "todo"})
    # on by default: the archived child hides from the payload
    node = client.get("/api/node/root").json()
    assert [c["name"] for c in node["children"]] == ["todo kid"]
    assert node["n_archived"] == 1
    assert client.get("/api/state").json()["hide_archived"] is True
    # toggled off: archived children visible
    r = client.put("/api/preferences/hide_archived", json={"active": False})
    assert r.status_code == 200
    node = client.get("/api/node/root").json()
    assert len(node["children"]) == 2
    # the archived listing ignores the preference either way
    listed = client.get("/api/node/root/archived").json()
    assert [c["name"] for c in listed] == ["archived kid"]
    # full card shape: the family panel's peek renders it, the delete
    # confirm keeps its size
    assert listed[0]["status"] == "archived"
    assert listed[0]["exists"] is True
    assert listed[0]["size"] == 1
    assert "hint" in listed[0] and "statuses" in listed[0]
    # toggled back on: hidden again, and the delete still reaches it
    client.put("/api/preferences/hide_archived", json={"active": True})
    node = client.get("/api/node/root").json()
    assert [c["name"] for c in node["children"]] == ["todo kid"]
    r = client.post("/api/node/root/delete-archived")
    assert r.json()["deleted"] == 1


def test_zip_endpoint(client):
    import io
    import zipfile

    client.post("/api/capture", json={"parent": None, "name": "root"})
    client.post("/api/capture", json={"parent": "root", "name": "kid"})
    client.post("/api/node/root_kid/resolve")  # the ghost materializes
    client.post("/api/capture", json={"parent": None, "name": "stray"})  # an orphan
    r = client.get("/api/zip")
    assert r.status_code == 200
    assert r.headers["content-type"] == "application/zip"
    assert r.headers["content-disposition"].startswith("attachment; filename=")
    z = zipfile.ZipFile(io.BytesIO(r.content))
    # every note, orphans included: roots, children, and the stray
    assert set(z.namelist()) == {"root.txt", "root_kid.txt", "stray.txt"}
    assert z.read("root.txt").decode().endswith("- kid\n")


def test_sync_status_remote_and_explicit_sync(client, tmp_path):
    assert client.get("/api/sync/status").json()["has_remote"] is False
    remote = tmp_path / "remote.git"
    subprocess.run(
        ["git", "init", "--bare", "-b", "main", str(remote)],
        check=True,
        capture_output=True,
    )
    r = client.post("/api/sync/remote", json={"remote": str(remote)})
    assert r.status_code == 200
    assert r.json()["has_remote"] is True
    assert client.get("/api/state").json()["remote"] == str(remote)

    # no notes yet: the first commit just sets up the repo, and an empty
    # remote is not an error
    r = client.post("/api/sync")
    assert r.status_code == 200
    assert r.json()["status"] == "synced"
    assert r.json()["committed"] is True
    assert client.post("/api/sync").json()["committed"] is False

    # an empty remote forgets the setting — the forest stays a git repo
    assert client.post("/api/sync/remote", json={"remote": None}).json()["has_remote"] is False


def test_sync_credential_endpoint(client, tmp_path):
    client.post(
        "/api/sync/remote",
        json={"remote": "https://kt-credential-test.invalid/example.git"},
    )
    # nothing stored yet: the sync asks for credentials instead of failing
    r = client.post("/api/sync")
    assert r.status_code == 200
    assert r.json()["status"] == "auth-required"
    assert r.json()["host"] == "kt-credential-test.invalid"

    # empty fields are a loud 400, and the stored token never echoes back
    assert client.post(
        "/api/sync/credential", json={"username": "", "password": "tok"}
    ).status_code == 400


def test_sync_reset_endpoint(client):
    r = client.post("/api/sync/reset")
    assert r.status_code == 200
    assert r.json()["status"] == "no-remote"


def test_auto_sync_preferences_endpoints(client):
    assert client.get("/api/state").json()["auto_sync"] is True
    flipped = client.put("/api/preferences/auto_sync", json={"active": False})
    assert flipped.status_code == 200
    assert client.get("/api/state").json()["auto_sync"] is False


def test_shutdown_sync_pushes_pending_notes(tmp_path):
    remote = bare_remote(tmp_path)
    app = create_app(tmp_path / "nodes", tmp_path / "settings.json")
    with TestClient(app) as c:
        c.post("/api/sync/remote", json={"remote": str(remote)})
        c.post("/api/capture", json={"parent": None, "name": "root"})
        assert remote_commits(remote) == "0"
    # the lifespan's shutdown sync ran: the pending note is committed and pushed
    assert remote_commits(remote) == "1"


def test_close_sync_after_the_last_tab_leaves(tmp_path, monkeypatch):
    monkeypatch.setattr(sync_runtime, "CLOSE_GRACE", 0.05)
    remote = bare_remote(tmp_path)
    app = kt_main.create_app(tmp_path / "nodes", tmp_path / "settings.json")
    with TestClient(app) as c:
        c.post("/api/sync/remote", json={"remote": str(remote)})
        c.post("/api/capture", json={"parent": None, "name": "root"})
        ws = c.websocket_connect("/api/ws")
        with ws:  # a tab comes and goes — enter cancels, exit closes
            pass
        time.sleep(0.5)  # the grace runs out, the close sync pushes
        assert remote_commits(remote) == "1"


def test_navigation_is_relayed_to_every_tab(tmp_path):
    app = create_app(tmp_path / "nodes", tmp_path / "settings.json")
    with TestClient(app) as c:
        a = c.websocket_connect("/api/ws")
        b = c.websocket_connect("/api/ws")
        with a, b:
            a.send_text(json.dumps({"type": "navigated", "stem": "roots/note"}))
            # both tabs receive it, the sender's echo included — the
            # frontend's follow guard absorbs its own announcement
            assert json.loads(a.receive_text()) == {
                "type": "navigated",
                "stem": "roots/note",
            }
            assert json.loads(b.receive_text()) == {
                "type": "navigated",
                "stem": "roots/note",
            }


def test_settle_sync_after_the_last_edit(tmp_path, monkeypatch):
    monkeypatch.setattr(sync_runtime, "SETTLE_DELAY", 0.05)
    remote = bare_remote(tmp_path)
    app = kt_main.create_app(tmp_path / "nodes", tmp_path / "settings.json")
    with TestClient(app) as c:
        c.post("/api/sync/remote", json={"remote": str(remote)})
        c.post("/api/capture", json={"parent": None, "name": "root"})
        time.sleep(0.5)  # the watcher fires, the settle sync pushes
        assert remote_commits(remote) == "1"


def test_auto_sync_respects_the_toggle(tmp_path, monkeypatch):
    monkeypatch.setattr(sync_runtime, "SETTLE_DELAY", 0.05)
    remote = bare_remote(tmp_path)
    app = kt_main.create_app(tmp_path / "nodes", tmp_path / "settings.json")
    with TestClient(app) as c:
        c.put("/api/preferences/auto_sync", json={"active": False})
        c.post("/api/sync/remote", json={"remote": str(remote)})
        c.post("/api/capture", json={"parent": None, "name": "root"})
        time.sleep(0.5)  # the settle timer fires but the toggle gates it
        assert remote_commits(remote) == "0"


def test_switching_away_syncs_the_dirty_forest(tmp_path):
    remote = bare_remote(tmp_path)
    app = kt_main.create_app(tmp_path / "nodes", tmp_path / "settings.json")
    with TestClient(app) as c:
        c.post("/api/sync/remote", json={"remote": str(remote)})
        c.post("/api/capture", json={"parent": None, "name": "root"})
        assert remote_commits(remote) == "0"
        # switching away: the pending note is pushed by the background
        # leave sync, while the switch itself answers immediately
        c.post("/api/nodes-dir", json={"dir": str(tmp_path / "other")})
        time.sleep(0.5)  # the background sync lands
        assert remote_commits(remote) == "1"


def test_leaving_respects_the_auto_sync_toggle(tmp_path):
    remote = bare_remote(tmp_path)
    app = kt_main.create_app(tmp_path / "nodes", tmp_path / "settings.json")
    with TestClient(app) as c:
        c.put("/api/preferences/auto_sync", json={"active": False})
        c.post("/api/sync/remote", json={"remote": str(remote)})
        c.post("/api/capture", json={"parent": None, "name": "root"})
        c.post("/api/nodes-dir", json={"dir": str(tmp_path / "other")})
        assert remote_commits(remote) == "0"


def test_capture_todo_preference_endpoint(client):
    client.post("/api/capture", json={"parent": None, "name": "root"})
    r = client.put("/api/preferences/capture_todo", json={"active": True})
    assert r.status_code == 200
    assert client.get("/api/state").json()["capture_todo"] is True
    # an unknown preference is refused loudly
    r = client.put("/api/preferences/nonsense", json={"active": True})
    assert r.status_code == 404


def test_child_panel_preference_endpoint(client):
    assert client.get("/api/state").json()["child_panel_always_open"] is False
    r = client.put("/api/preferences/child_panel_always_open", json={"active": True})
    assert r.status_code == 200
    assert client.get("/api/state").json()["child_panel_always_open"] is True

    # "—" removes the line: the file de-taskifies
    client.patch("/api/node/n", json={"status": None})
    node = client.get("/api/node/n").json()
    assert node["status"] is None


def test_delete_scratches_parent_line(client):
    client.post("/api/capture", json={"parent": None, "name": "root"})
    client.post("/api/capture", json={"parent": "root", "name": "kid"})
    client.delete("/api/node/root_kid")
    assert client.get("/api/node/root_kid").json()["exists"] is False
    assert client.get("/api/node/root").json()["children"] == []


def test_rename_endpoint(client):
    client.post("/api/capture", json={"parent": None, "name": "old"})
    client.patch("/api/node/old", json={"status": "todo"})
    r = client.post("/api/node/old/rename", json={"name": "brand new"})
    assert r.status_code == 200
    assert r.json()["stem"] == "brand new"
    assert client.get("/api/node/old").json()["exists"] is False
    node = client.get("/api/node/brand%20new").json()
    assert node["name"] == "brand new"
    assert node["status"] == "todo"  # the rename preserves the status

    # a clash auto-renames, as moves do: the target node is untouched
    client.post("/api/capture", json={"parent": None, "name": "other"})
    r = client.post("/api/node/other/rename", json={"name": "brand new"})
    assert r.status_code == 200
    assert r.json()["stem"] == "brand new 2"
    assert client.get("/api/node/brand%20new").json()["name"] == "brand new"
    assert client.get("/api/node/brand%20new%202").json()["name"] == "brand new 2"


def test_put_prose_removing_line_deletes_subtree(client):
    client.post("/api/capture", json={"parent": None, "name": "root"})
    client.post("/api/capture", json={"parent": "root", "name": "kid"})
    client.put("/api/node/root", json={"prose": ""})
    assert client.get("/api/node/root_kid").json()["exists"] is False
    assert client.get("/api/orphans").json() == {"orphans": []}


def test_orphans_and_sweep(client):
    client.app.state.store.write_raw("hidden_stray", "unreferenced\n")
    assert client.get("/api/orphans").json()["orphans"] == ["hidden_stray"]
    assert client.post("/api/orphans/sweep").json() == {"swept": 1}
    assert client.get("/api/orphans").json()["orphans"] == []


def test_preview_diff(client):
    client.post("/api/capture", json={"parent": None, "name": "root"})
    client.post("/api/capture", json={"parent": "root", "name": "kid"})
    client.post("/api/node/root_kid/resolve")  # renames need a materialized child
    plan = client.post(
        "/api/node/root/preview-diff", json={"prose": "- renamed\n"}
    ).json()
    assert plan == {
        "renames": [["kid", "renamed"]],
        "deletions": [],
        "insertions": [],
        "exists": True,
    }
    plan = client.post("/api/node/root/preview-diff", json={"prose": ""}).json()
    assert plan == {
        "renames": [],
        "deletions": ["kid"],
        "insertions": [],
        "exists": True,
    }


def test_move_to_root_endpoint(client):
    client.post("/api/capture", json={"parent": None, "name": "root"})
    client.post("/api/capture", json={"parent": "root", "name": "kid"})
    client.post("/api/node/root_kid/resolve")
    r = client.post("/api/node/root_kid/move", json={"parent": None})
    assert r.status_code == 200
    assert r.json()["stem"] == "kid"
    assert client.get("/api/node/kid").json()["exists"] is True
    assert client.get("/api/node/root").json()["children"] == []


def test_merge_endpoint(client):
    client.post("/api/capture", json={"parent": None, "name": "root"})
    client.post("/api/capture", json={"parent": "root", "name": "kid"})
    client.put("/api/node/root_kid", json={"prose": "hello\n"})
    r = client.post("/api/node/root_kid/merge")
    assert r.status_code == 200
    assert r.json() == {"parent": "root"}
    # the note is gone; its text joined the parent
    assert client.get("/api/node/root_kid").json()["exists"] is False
    node = client.get("/api/node/root").json()
    assert "hello" in node["prose"]
    assert node["children"] == []
    # merging a root is refused
    assert client.post("/api/node/root/merge").status_code == 400


def test_move_endpoint(client):
    client.post("/api/capture", json={"parent": None, "name": "root"})
    client.post("/api/capture", json={"parent": None, "name": "other"})
    client.post("/api/capture", json={"parent": "root", "name": "kid"})
    client.post("/api/node/root_kid/resolve")
    r = client.post("/api/node/root_kid/move", json={"parent": "other"})
    assert r.status_code == 200
    assert r.json()["stem"] == "other_kid"
    assert client.get("/api/node/other_kid").json()["exists"] is True
    assert client.get("/api/node/root").json()["children"] == []
    assert client.get("/api/node/other").json()["children"][0]["stem"] == "other_kid"
    # moving into its own subtree is refused
    assert (
        client.post("/api/node/other/move", json={"parent": "other_kid"}).status_code
        == 400
    )


def test_node_size(client):
    client.post("/api/capture", json={"parent": None, "name": "root"})
    client.post("/api/capture", json={"parent": "root", "name": "kid"})
    client.post("/api/node/root_kid/resolve")
    assert client.get("/api/node/root/size").json() == {"size": 2}


def test_home_includes_nodes_dir(client):
    home = client.get("/api/home").json()
    assert home["nodes_dir"]


def test_nodes_dir_endpoint_switches_forest(client):
    client.post("/api/capture", json={"parent": None, "name": "old-root"})
    assert len(client.get("/api/home").json()["roots"]) == 1
    r = client.post("/api/nodes-dir", json={"dir": "switched-forest"})
    assert r.status_code == 200
    # a fresh, empty forest; the old root stays in the old directory
    assert client.get("/api/home").json()["roots"] == []
    client.post("/api/capture", json={"parent": None, "name": "new-root"})
    assert [r["stem"] for r in client.get("/api/home").json()["roots"]] == ["new-root"]
    # the switch is remembered in the state
    assert client.get("/api/state").json()["nodes_dir"].endswith("switched-forest")


def test_browse_starts_in_the_forest_and_walks(client):
    from pathlib import Path

    base = Path(client.get("/api/home").json()["nodes_dir"])
    (base / "sub" / "deeper").mkdir(parents=True)
    # no dir: the walk starts in the current forest
    r = client.get("/api/browse")
    assert r.status_code == 200
    assert r.json()["dir"] == str(base)
    assert r.json()["parent"] == str(base.parent)
    assert r.json()["dirs"] == ["sub"]
    # descend by absolute path
    r = client.get("/api/browse", params={"dir": str(base / "sub")})
    assert r.json()["dir"] == str(base / "sub")
    assert r.json()["dirs"] == ["deeper"]
    # and up again
    r = client.get("/api/browse", params={"dir": r.json()["parent"]})
    assert r.json()["dir"] == str(base)


def test_browse_rejects_non_directories(client):
    assert (
        client.get("/api/browse", params={"dir": "/definitely/not/here"}).status_code
        == 400
    )


def test_state_round_trip(client):
    state = client.get("/api/state").json()
    assert state["visit_history"] == {"stems": [], "cursor": 0}
    assert state["nodes_dir"]
    assert state["forests"] == [
        {
            "nodes_dir": state["nodes_dir"],
            "visit_history": {"stems": [], "cursor": 0},
        }
    ]
    trail = {"stems": ["abc", None], "cursor": 1}
    client.put("/api/state", json={"visit_history": trail})
    assert client.get("/api/state").json()["visit_history"] == trail


def test_trail_less_put_is_a_no_op(client):
    # an older client's partial save ({last_position: ...} shape) must not
    # wipe the trail: a PUT without visit_history changes nothing
    trail = {"stems": ["abc", None], "cursor": 1}
    client.put("/api/state", json={"visit_history": trail})
    client.put("/api/state", json={"last_position": None})
    client.put("/api/state", json={})
    assert client.get("/api/state").json()["visit_history"] == trail


def test_promote_orphan_endpoint(client):
    from pathlib import Path

    base = Path(client.get("/api/home").json()["nodes_dir"])
    (base / "stray_thing.txt").write_text("orphan contents\n", encoding="utf-8")
    assert client.get("/api/orphans").json()["orphans"] == ["stray_thing"]
    r = client.post("/api/orphans/promote", json={"name": "stray_thing"})
    assert r.status_code == 200
    assert r.json() == {"stem": "stray__thing"}
    assert client.get("/api/orphans").json()["orphans"] == []


def test_forests_list_tracks_every_choice(client):
    client.post("/api/nodes-dir", json={"dir": "forest-one"})
    trail = {"stems": ["stem-one"], "cursor": 0}
    client.put("/api/state", json={"visit_history": trail})
    client.post("/api/nodes-dir", json={"dir": "forest-two"})
    state = client.get("/api/state").json()
    # the current forest is the last one chosen, fresh and trail-less
    assert state["nodes_dir"].endswith("forest-two")
    assert state["visit_history"] == {"stems": [], "cursor": 0}
    # ... while the first chosen forest keeps its own trail
    first = next(f for f in state["forests"] if f["nodes_dir"].endswith("forest-one"))
    assert first["visit_history"] == trail
    # switching back to it restores that trail
    client.post("/api/nodes-dir", json={"dir": "forest-one"})
    state = client.get("/api/state").json()
    assert state["visit_history"] == trail
    # the list holds every forest exactly once
    ends = [f["nodes_dir"].rsplit("/", 1)[-1] for f in state["forests"]]
    assert ends.count("forest-one") == 1
    assert ends.count("forest-two") == 1


def test_visit_history_migrates_last_position(tmp_path):
    # a settings file from before the trail: its last_position becomes the
    # trail's first stop, and the flat key is gone after the read
    import json as jsonlib
    from pathlib import Path

    from keeping_track.store import Store

    settings_path = tmp_path / "settings.json"
    settings_path.write_text(
        jsonlib.dumps(
            {
                "current": str(tmp_path / "nodes"),
                "forests": [
                    {"nodes_dir": str(tmp_path / "nodes"), "last_position": "old-stem"},
                ],
            }
        ),
        encoding="utf-8",
    )
    store = Store(tmp_path / "nodes", settings_file=settings_path)
    assert store.get_state()["visit_history"] == {"stems": ["old-stem"], "cursor": 0}
    raw = jsonlib.loads(settings_path.read_text(encoding="utf-8"))
    assert "last_position" not in raw["forests"][0]
    assert raw["forests"][0]["visit_history"] == {"stems": ["old-stem"], "cursor": 0}


def test_open_dir_endpoint(client, monkeypatch):
    from pathlib import Path

    calls = []

    class FakePopen:
        def __init__(self, args, **kwargs):
            calls.append(args)

    monkeypatch.setattr("keeping_track.locations.subprocess.Popen", FakePopen)
    monkeypatch.setattr("keeping_track.locations.shutil.which", lambda name: None)
    base = Path(client.get("/api/home").json()["nodes_dir"])
    r = client.post("/api/open-dir", json={"dir": str(base)})
    assert r.status_code == 200
    assert r.json() == {"dir": str(base)}
    assert calls[0][-1] == str(base)  # the opener plus the resolved path
    # a missing directory is refused
    r = client.post("/api/open-dir", json={"dir": str(base / "nope")})
    assert r.status_code == 400


def test_remove_forest_endpoint(client):
    client.post("/api/nodes-dir", json={"dir": "forest-one"})
    client.post("/api/nodes-dir", json={"dir": "forest-two"})
    # the forest in use cannot be forgotten
    r = client.request("DELETE", "/api/nodes-dir", json={"dir": "forest-two"})
    assert r.status_code == 400
    # forgetting another one drops only its list entry
    r = client.request("DELETE", "/api/nodes-dir", json={"dir": "forest-one"})
    assert r.status_code == 200
    ends = [
        f["nodes_dir"].rsplit("/", 1)[-1]
        for f in client.get("/api/state").json()["forests"]
    ]
    assert "forest-one" not in ends


def test_invalid_inputs_rejected(client):
    assert client.post(
        "/api/capture", json={"parent": None, "name": ".."}
    ).status_code == 400
    assert client.post(
        "/api/capture", json={"parent": None, "name": "a/b"}
    ).status_code == 200  # a slashed name is one node: the filename encodes it
    assert client.patch("/api/node/x", json={"status": "later"}).status_code == 400
    # a literal slash can never reach the stem: the router rejects %2F
    # before the handler
    assert client.get("/api/node/a%2Fb").status_code == 404


def test_illegal_names_are_a_400(client):
    client.post("/api/capture", json={"parent": None, "name": "root"})
    # a control character in a dash line
    r = client.put("/api/node/root", json={"prose": "- a\0b\n"})
    assert r.status_code == 400
    # a name too long for the filesystem: 400, never a 500
    r = client.put("/api/node/root", json={"prose": f"- {'_' * 140}\n"})
    assert r.status_code == 400


def test_capture_with_status(client):
    client.post("/api/capture", json={"parent": None, "name": "root"})
    client.post("/api/capture", json={"parent": "root", "name": "task", "status": "todo"})
    node = client.get("/api/node/root").json()
    assert node["children"][0]["status"] == "todo"
    assert node["children"][0]["exists"]
    # an unknown status is refused loudly
    r = client.post("/api/capture", json={"parent": "root", "name": "x", "status": "someday"})
    assert r.status_code == 400


def test_pinned_endpoint(client):
    client.post("/api/capture", json={"parent": None, "name": "root"})
    assert client.get("/api/pinned").json()["pinned"] == []

    r = client.post("/api/node/root/pin")
    assert r.status_code == 200
    assert r.json()["pinned"] is True
    assert client.get("/api/pinned").json()["pinned"][0]["stem"] == "root"
    assert client.get("/api/node/root").json()["pinned"] is True
    assert "root" in client.get("/api/state").json()["starred_stems"]

    r = client.post("/api/node/root/pin")
    assert r.json()["pinned"] is False
    assert client.get("/api/pinned").json()["pinned"] == []


def test_pinned_order_endpoint(client):
    client.post("/api/capture", json={"parent": None, "name": "a"})
    client.post("/api/capture", json={"parent": None, "name": "b"})
    client.post("/api/node/a/pin")
    client.post("/api/node/b/pin")
    r = client.post("/api/pinned/order", json={"order": ["b", "a"]})
    assert r.status_code == 200
    assert [p["name"] for p in r.json()["pinned"]] == ["b", "a"]
    assert [p["name"] for p in client.get("/api/pinned").json()["pinned"]] == ["b", "a"]
    assert client.post("/api/pinned/order", json={"order": ["a"]}).status_code == 400


def test_forest_endpoint(client):
    assert client.get("/api/forest").json() == {"roots": [], "nodes": []}

    client.post("/api/capture", json={"parent": None, "name": "root"})
    client.post("/api/capture", json={"parent": "root", "name": "kid", "status": "todo"})
    client.post("/api/capture", json={"parent": "root", "name": "ghost"})
    client.post("/api/node/root/pin")
    payload = client.get("/api/forest").json()
    assert payload["roots"] == ["root"]
    nodes = {n["stem"]: n for n in payload["nodes"]}
    assert nodes["root"]["n_children"] == 2
    assert nodes["root"]["pinned"] is True
    assert nodes["root_kid"]["parent"] == "root"
    assert nodes["root_kid"]["status"] == "todo"
    assert nodes["root_kid"]["pinned"] is False
    assert nodes["root_ghost"]["ghost"] is True


def test_tree_view_preference(client):
    assert client.get("/api/state").json()["tree_view"] is False
    r = client.put("/api/preferences/tree_view", json={"active": True})
    assert r.status_code == 200
    assert client.get("/api/state").json()["tree_view"] is True


def test_pin_dragged_nodes_preference(client):
    assert client.get("/api/state").json()["pin_dragged_nodes"] is False
    r = client.put("/api/preferences/pin_dragged_nodes", json={"active": True})
    assert r.status_code == 200
    assert client.get("/api/state").json()["pin_dragged_nodes"] is True


def test_view_state_persists(client):
    assert client.get("/api/state").json()["state"] == {
        "tree_expanded": False,
        "camera": None,
    }
    r = client.put(
        "/api/view-state",
        json={
            "tree_expanded": True,
            "camera": {"x": 10, "y": -20, "k": 0.75},
        },
    )
    assert r.status_code == 200
    assert r.json()["state"] == {
        "tree_expanded": True,
        "camera": {"x": 10.0, "y": -20.0, "k": 0.75},
    }
    assert client.get("/api/state").json()["state"] == r.json()["state"]
    # it is app state: a visit-trail write does not clear it
    client.put("/api/state", json={"visit_history": {"stems": [], "cursor": 0}})
    assert client.get("/api/state").json()["state"] == r.json()["state"]
    # a malformed camera arrives as no camera, never a broken map
    r = client.put(
        "/api/view-state",
        json={"tree_expanded": False, "camera": {"x": "left", "y": 2, "k": 1}},
    )
    assert r.json()["state"] == {"tree_expanded": False, "camera": None}


def test_pinned_positions_persist(client):
    assert client.get("/api/state").json()["pinned_positions"] == {}
    r = client.put(
        "/api/pinned-positions",
        json={"positions": {"root": {"x": 12.5, "y": -4}}},
    )
    assert r.status_code == 200
    assert r.json()["positions"] == {"root": {"x": 12.5, "y": -4.0}}
    assert client.get("/api/state").json()["pinned_positions"] == {
        "root": {"x": 12.5, "y": -4.0}
    }
    # it is app state: a visit-trail write does not clear it
    client.put("/api/state", json={"visit_history": {"stems": [], "cursor": 0}})
    assert client.get("/api/state").json()["pinned_positions"] == {
        "root": {"x": 12.5, "y": -4.0}
    }
    # a blocked name and a non-finite coord are dropped, not stored
    client.put(
        "/api/pinned-positions",
        json={
            "positions": {
                "..": {"x": 1, "y": 2},
                "ok": {"x": "NaN", "y": 2},
            }
        },
    )
    assert client.get("/api/state").json()["pinned_positions"] == {}


def test_tree_emphasis_persists(client):
    assert client.get("/api/state").json()["tree_emphasis"] == 0.25  # the default
    r = client.put("/api/tree-emphasis", json={"amount": 0.5})
    assert r.status_code == 200
    assert r.json()["amount"] == 0.5
    assert client.get("/api/state").json()["tree_emphasis"] == 0.5
    # it is app state: a last_position write does not clear it
    client.put("/api/state", json={"last_position": None})
    assert client.get("/api/state").json()["tree_emphasis"] == 0.5
    # five stops: an in-between ask snaps, the ends clamp, a non-number
    # is refused
    assert client.put("/api/tree-emphasis", json={"amount": 0.35}).json()["amount"] == 0.25
    assert client.put("/api/tree-emphasis", json={"amount": 9}).json()["amount"] == 1.0
    assert client.put("/api/tree-emphasis", json={"amount": -9}).json()["amount"] == 0.0
    assert client.put("/api/tree-emphasis", json={"amount": "high"}).status_code == 422
