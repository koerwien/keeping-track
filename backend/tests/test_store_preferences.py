# The per-forest preferences: hide-archived, capture-todo, the
# always-open child panel, the tree emphasis stop, the walk's
# camera follow, and the map's surface texture.


import pytest

from keeping_track.store import Store


def test_hide_archived_persists_per_forest(store):
    store.capture(None, "root")
    store.set_preference("hide_archived", True)
    assert store.get_state()["hide_archived"] is True
    # the whole-file write preserves the other keys
    assert "current" in store._read_state()


def test_capture_todo_preference(store):
    store.capture(None, "root")
    # on by default: capturing creates the todo child
    assert store.get_state()["capture_todo"] is True
    store.set_preference("capture_todo", False)
    assert store.get_state()["capture_todo"] is False
    # the sibling preference is untouched
    assert store.get_state()["hide_archived"] is True


def test_child_panel_preference_defaults_off_and_persists(store):
    store.capture(None, "root")
    assert store.get_state()["child_panel_always_open"] is False
    store.set_preference("child_panel_always_open", True)
    assert store.get_state()["child_panel_always_open"] is True
    # the other preferences ride along in the same whole-file write
    assert store.get_state()["hide_archived"] is True


def test_follow_layout_preference_defaults_on_and_persists(store):
    store.capture(None, "root")
    assert store.get_state()["follow_layout"] is True
    store.set_preference("follow_layout", False)
    assert store.get_state()["follow_layout"] is False
    # the sibling preferences ride along in the same whole-file write
    assert store.get_state()["hide_archived"] is True


def test_tree_emphasis_persists_per_forest_and_snaps_to_a_stop(store):
    assert store.get_state()["tree_emphasis"] == 0.25  # the default
    assert store.set_tree_emphasis(0.5) == 0.5
    assert store.get_state()["tree_emphasis"] == 0.5
    # the value lives in the state file, so a fresh store over the same
    # forest finds it again
    again = Store(store.nodes, store.settings_file)
    assert again.get_state()["tree_emphasis"] == 0.5
    # the slider has five stops: an in-between ask snaps to the nearest
    assert store.set_tree_emphasis(0.35) == 0.25
    assert store.set_tree_emphasis(0.6) == 0.5
    assert store.set_tree_emphasis(0.9) == 1.0
    # out-of-range asks land on the end stops
    assert store.set_tree_emphasis(4) == 1.0
    assert store.set_tree_emphasis(-2) == 0.0
    with pytest.raises(ValueError):
        store.set_tree_emphasis(float("nan"))
    with pytest.raises(ValueError):
        store.set_tree_emphasis("loud")
    # a broken value already in the state falls back to the default
    state = store._read_state()
    entry = next(f for f in state["forests"] if f["nodes_dir"] == str(store.nodes))
    entry["tree_emphasis"] = "loud"
    store._write_state(state)
    assert store.get_state()["tree_emphasis"] == 0.25  # the default
    # a hand-edited in-between value snaps on read, never reaches the map
    entry["tree_emphasis"] = 0.7
    store._write_state(state)
    assert store.get_state()["tree_emphasis"] == 0.75


def test_map_texture_persists_per_forest_and_refuses_unknown(store):
    assert store.get_state()["map_texture"] == "paper"  # the default
    assert store.set_map_texture("kraft") == "kraft"
    assert store.get_state()["map_texture"] == "kraft"
    # the value lives in the state file, so a fresh store over the same
    # forest finds it again
    again = Store(store.nodes, store.settings_file)
    assert again.get_state()["map_texture"] == "kraft"
    # an unknown texture is refused, the saved one stands
    with pytest.raises(ValueError):
        store.set_map_texture("loud")
    assert store.get_state()["map_texture"] == "kraft"
    # a broken value already in the state falls back to the default
    state = store._read_state()
    entry = next(f for f in state["forests"] if f["nodes_dir"] == str(store.nodes))
    entry["map_texture"] = "loud"
    store._write_state(state)
    assert store.get_state()["map_texture"] == "paper"  # the default
    # none is a valid choice: the plain canvas
    assert store.set_map_texture("none") == "none"
    assert store.get_state()["map_texture"] == "none"
