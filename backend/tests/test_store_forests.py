# The forests list: which folder is current, each forest's remembered
# position, switching folders, the flat-state migration, the instance
# token and removing an entry (the home screen's roots start here).


import os
from pathlib import Path

import pytest


def test_roots_sorted_alphabetically(store):
    store.capture(None, "zzz")
    store.capture(None, "aaa")
    # a stable order: status edits touch files and must not reorder
    os.utime(store.nodes / "aaa.txt", (1, 1))
    assert [r["stem"] for r in store.roots()] == ["aaa", "zzz"]


def test_roots_excludes_children_and_non_txt(store):
    store.capture(None, "root")
    store.capture("root", "child")
    (store.nodes / ".gitkeep").touch()
    assert [r["stem"] for r in store.roots()] == ["root"]


def test_visit_history_round_trip(store):
    base = store.get_state()
    assert base["visit_history"] == {"stems": [], "cursor": 0}
    assert base["nodes_dir"] == str(store.nodes)
    # the current forest is synthesized into the list before anything
    # is persisted
    assert base["forests"] == [
        {"nodes_dir": str(store.nodes), "visit_history": {"stems": [], "cursor": 0}}
    ]
    store.set_state({"stems": ["some stem"], "cursor": 0})
    state = store.get_state()
    assert state["visit_history"] == {"stems": ["some stem"], "cursor": 0}
    assert state["forests"][0]["visit_history"] == {"stems": ["some stem"], "cursor": 0}


def test_set_nodes_dir_switches_forest(store):
    store.capture(None, "in-the-old")
    store.set_state({"stems": ["in-the-old"], "cursor": 0})
    new_dir = store.settings_file.parent / "elsewhere"
    resolved = store.set_nodes_dir(str(new_dir))
    assert resolved == str(new_dir)
    assert Path(resolved).is_dir()
    # the state remembers; the new forest starts with no trail —
    # the old forest keeps its own in the list
    assert store.get_state()["nodes_dir"] == str(new_dir)
    assert store.get_state()["visit_history"] == {"stems": [], "cursor": 0}
    # a fresh, empty forest
    assert store.roots() == []
    store.capture(None, "in-the-new")
    assert [r["stem"] for r in store.roots()] == ["in-the-new"]


def test_set_nodes_dir_resolves_relative_paths(store):
    resolved = store.set_nodes_dir("somewhere/else")
    # relative paths resolve against the repo root (the settings file's parent)
    assert resolved == str(store.settings_file.parent / "somewhere" / "else")
    assert Path(resolved).is_dir()


def test_state_round_trip(store):
    store.set_state({"stems": ["abc"], "cursor": 0})
    assert store.get_state()["visit_history"] == {"stems": ["abc"], "cursor": 0}
    # the trail belongs to the current forest, in the list
    assert store.get_state()["nodes_dir"] == str(store.nodes)


def test_every_forest_keeps_its_own_trail(store):
    store.set_nodes_dir("forest-a")
    store.set_state({"stems": ["stem-a"], "cursor": 0})
    store.set_nodes_dir("forest-b")
    # a fresh forest starts without a trail of its own
    assert store.get_state()["visit_history"] == {"stems": [], "cursor": 0}
    store.set_state({"stems": ["stem-b"], "cursor": 0})
    # switching back restores the first forest's trail
    store.set_nodes_dir("forest-a")
    assert store.get_state()["visit_history"] == {"stems": ["stem-a"], "cursor": 0}
    # the list holds both, in the order they were chosen
    forests = store.get_state()["forests"]
    assert [f["nodes_dir"].endswith(("forest-a", "forest-b")) for f in forests] == [
        True,
        True,
    ]
    assert forests[0]["visit_history"] == {"stems": ["stem-a"], "cursor": 0}
    assert forests[1]["visit_history"] == {"stems": ["stem-b"], "cursor": 0}


def test_flat_state_migrates_to_the_forests_list(store):
    import json

    old = {"last_position": "old-stem", "nodes_dir": str(store.nodes)}
    store.settings_file.write_text(json.dumps(old), encoding="utf-8")
    state = store.get_state()
    # the flat state became the forests list, the position carried along
    # as the trail's first stop
    assert state["nodes_dir"] == str(store.nodes)
    assert state["visit_history"] == {"stems": ["old-stem"], "cursor": 0}
    assert state["forests"] == [
        {
            "nodes_dir": str(store.nodes),
            "visit_history": {"stems": ["old-stem"], "cursor": 0},
        }
    ]


def test_flat_state_without_nodes_dir_migrates_to_the_default_forest(store):
    import json

    store.settings_file.write_text(
        json.dumps({"last_position": "x"}), encoding="utf-8"
    )
    state = store.get_state()
    assert state["nodes_dir"] == str(store.settings_file.parent / "nodes")
    assert state["visit_history"] == {"stems": ["x"], "cursor": 0}


def test_state_write_preserves_the_instance_token(store):
    import json

    store.settings_file.write_text(
        json.dumps({"instance": "kt-token"}), encoding="utf-8"
    )
    store.set_state({"stems": ["somewhere"], "cursor": 0})
    data = json.loads(store.settings_file.read_text(encoding="utf-8"))
    # the launcher's token survives a state write; the trail lands too
    assert data["instance"] == "kt-token"
    assert data["current"] == str(store.nodes)
    assert data["forests"][0]["visit_history"] == {"stems": ["somewhere"], "cursor": 0}


def test_remove_forest_forgets_only_the_list_entry(store):
    store.set_nodes_dir("forest-a")
    store.set_nodes_dir("forest-b")
    store.remove_forest("forest-a")
    ends = [f["nodes_dir"].rsplit("/", 1)[-1] for f in store.get_state()["forests"]]
    assert ends == ["forest-b"]
    # the files on disk stay untouched — the list only remembers
    assert Path(str(store.settings_file.parent / "forest-a")).is_dir()


def test_remove_forest_refuses_the_forest_in_use(store):
    store.set_nodes_dir("forest-a")
    with pytest.raises(ValueError):
        store.remove_forest("forest-a")
    # the entry survives
    ends = [f["nodes_dir"].rsplit("/", 1)[-1] for f in store.get_state()["forests"]]
    assert ends == ["forest-a"]
