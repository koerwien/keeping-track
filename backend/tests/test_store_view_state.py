# The map's session state: whether the selected box was open and where the
# camera looked. It lives in the per-forest `state` object, survives a
# fresh store over the same settings file, and never carries a malformed
# camera into the map.


from keeping_track.store import Store


def test_view_state_defaults_and_round_trip(store):
    assert store.get_state()["state"] == {"tree_expanded": False, "camera": None}
    saved = store.set_view_state(
        True, {"x": 12.5, "y": -4, "k": 1.5}
    )
    assert saved == {
        "tree_expanded": True,
        "camera": {"x": 12.5, "y": -4.0, "k": 1.5},
    }
    assert store.get_state()["state"] == saved
    # the value lives in the state file, so a fresh store over the same
    # forest finds it again
    again = Store(store.nodes, store.settings_file)
    assert again.get_state()["state"] == saved
    # the whole-file write preserves the other keys
    assert "current" in store._read_state()


def test_view_state_is_per_forest(store):
    store.set_view_state(True, {"x": 1, "y": 2, "k": 1})
    store.set_nodes_dir(str(store.nodes.parent / "other"))
    assert store.get_state()["state"] == {"tree_expanded": False, "camera": None}


def test_malformed_camera_falls_back_to_none(store):
    for camera in (
        None,
        {},
        {"x": 1, "y": 2},
        {"x": "left", "y": 2, "k": 1},
        {"x": 1, "y": 2, "k": 0},
        {"x": 1, "y": 2, "k": -1},
        {"x": float("nan"), "y": 2, "k": 1},
    ):
        saved = store.set_view_state(False, camera)
        assert saved == {"tree_expanded": False, "camera": None}

    # a hand-edited file is sanitized on read too, never reaching the map
    state = store._read_state()
    entry = next(f for f in state["forests"] if f["nodes_dir"] == str(store.nodes))
    entry["state"] = {"tree_expanded": "yes", "camera": {"x": 1, "y": 2, "k": "wide"}}
    store._write_state(state)
    assert store.get_state()["state"] == {"tree_expanded": True, "camera": None}
