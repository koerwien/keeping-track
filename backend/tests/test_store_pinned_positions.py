# The map's saved placements: per-forest `pinned_positions`, keyed by
# stem, restored when pin_dragged_nodes is on. Distinct from
# `starred_stems`, the starred list. Malformed entries are dropped, not
# stored; stems that no longer match anything are harmless.

from keeping_track.store import Store


def test_pinned_positions_round_trip(store):
    assert store.get_state()["pinned_positions"] == {}
    saved = store.set_pinned_positions({"root": {"x": 12.5, "y": -4}})
    assert saved == {"root": {"x": 12.5, "y": -4.0}}
    assert store.get_state()["pinned_positions"] == saved
    # the value lives in the state file, so a fresh store finds it again
    again = Store(store.nodes, store.settings_file)
    assert again.get_state()["pinned_positions"] == saved
    # replace, not merge: what is not sent falls out
    store.set_pinned_positions({"root": {"x": 1, "y": 2}})
    assert store.get_state()["pinned_positions"] == {"root": {"x": 1.0, "y": 2.0}}
    store.set_pinned_positions({})
    assert store.get_state()["pinned_positions"] == {}


def test_pinned_positions_are_per_forest(store):
    store.set_pinned_positions({"root": {"x": 1, "y": 2}})
    store.set_nodes_dir(str(store.nodes.parent / "other"))
    assert store.get_state()["pinned_positions"] == {}


def test_malformed_placements_are_dropped(store):
    saved = store.set_pinned_positions(
        {
            "ok": {"x": 1, "y": 2},
            "..": {"x": 1, "y": 2},  # the parent dot name: not a legal stem
            "a\0b": {"x": 1, "y": 2},  # not a legal stem
            "": {"x": 1, "y": 2},
            "noshape": "nope",
            "noshownumber": {"x": "left", "y": 2},
            "nan": {"x": float("nan"), "y": 2},
            "nan-string": {"x": "NaN", "y": 2},
            "inf": {"x": float("inf"), "y": 2},
            "missing": {"x": 1},
        }
    )
    assert saved == {"ok": {"x": 1.0, "y": 2.0}}
    # nothing malformed reaches disk
    assert store.get_state()["pinned_positions"] == saved

    # a hand-edited file is sanitized on read too
    state = store._read_state()
    entry = next(f for f in state["forests"] if f["nodes_dir"] == str(store.nodes))
    entry["pinned_positions"] = {
        "ok": {"x": 1, "y": 2},
        "broken": {"x": 1, "y": "wide"},
        "weird": [1, 2],
    }
    store._write_state(state)
    assert store.get_state()["pinned_positions"] == {"ok": {"x": 1.0, "y": 2.0}}


def test_pinned_positions_do_not_touch_starred_stems(store):
    store.capture(None, "root")
    store.toggle_pin("root")
    store.set_pinned_positions({"root": {"x": 1, "y": 2}})
    assert store.get_state()["starred_stems"] == ["root"]
    store.set_pinned_positions({})
    assert store.get_state()["starred_stems"] == ["root"]
