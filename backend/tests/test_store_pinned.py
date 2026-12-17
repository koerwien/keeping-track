# Pinned notes: the toggle, the order, identity across case, and the
# stems following renames and deletes.


import pytest


def test_pinned_notes_toggle_pin_order_and_identity(store):
    store.capture(None, "root")
    store.capture("root", "kid")
    store.resolve("root_kid")
    assert store.get_state()["starred_stems"] == []
    assert store.read_node("root_kid")["pinned"] is False

    assert store.toggle_pin("root_kid") is True
    assert store.read_node("root_kid")["pinned"] is True
    assert [c["name"] for c in store.pinned()] == ["kid"]
    assert store.is_pinned("ROOT_KID") is True  # case-insensitive identity

    assert store.toggle_pin("root_kid") is False
    assert store.pinned() == []


def test_pinned_cards_carry_the_full_path(store):
    store.capture(None, "root")
    store.capture("root", "kid")
    store.resolve("root_kid")
    store.toggle_pin("root_kid")

    card = store.pinned()[0]
    assert card["path"] == ["root", "kid"]


def test_starred_stems_follow_rename_cascade(store):
    store.capture(None, "root")
    store.capture("root", "kid")
    store.resolve("root_kid")
    store.toggle_pin("root_kid")

    store.rename("root_kid", "child")
    assert store.pinned()[0]["stem"] == "root_child"

    store.rename("root", "Renamed")
    assert store.pinned()[0]["stem"] == "Renamed_child"


def test_starred_stems_dropped_on_delete(store):
    store.capture(None, "root")
    store.capture("root", "kid")
    store.resolve("root_kid")
    store.toggle_pin("root_kid")
    store.delete("root")
    assert store.pinned() == []
    assert store.get_state()["starred_stems"] == []


def test_pinned_order_reorders_without_adding_or_removing(store):
    store.capture(None, "a")
    store.capture(None, "b")
    store.capture(None, "c")
    store.toggle_pin("a")
    store.toggle_pin("b")
    store.toggle_pin("c")
    assert store.set_pinned_order(["c", "a", "b"]) == ["c", "a", "b"]
    assert [p["name"] for p in store.pinned()] == ["c", "a", "b"]
    with pytest.raises(ValueError):
        store.set_pinned_order(["a", "b"])
    with pytest.raises(ValueError):
        store.set_pinned_order(["a", "a", "b"])
    with pytest.raises(ValueError):
        store.set_pinned_order(["a", "b", "c", "d"])


def test_legacy_pinned_stems_key_migrates_to_starred_stems(store):
    store._write_state(
        {
            "current": str(store.nodes),
            "forests": [
                {
                    "nodes_dir": str(store.nodes),
                    "last_position": None,
                    "pinned_stems": ["root"],
                }
            ],
        }
    )
    raw = store._read_state()
    entry = next(f for f in raw["forests"] if f["nodes_dir"] == str(store.nodes))
    assert entry["starred_stems"] == ["root"]
    assert "pinned_stems" not in entry
    assert store.get_state()["starred_stems"] == ["root"]
