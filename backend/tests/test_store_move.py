# Re-parenting a node: the dash lines on both sides, root-level moves,
# refusing a move into one's own subtree, clashes, ghost lines and the
# remembered position.


import pytest


def test_move_under_another_parent(store):
    store.capture(None, "root")
    store.capture(None, "other")
    store.capture("root", "kid")
    store.capture("root_kid", "grand")
    store.resolve("root_kid")
    store.resolve("root_kid_grand")
    assert store.move("root_kid", "other") == "other_kid"
    assert (store.nodes / "other_kid.txt").exists()
    assert not (store.nodes / "root_kid.txt").exists()
    # the descendant's filename followed the move
    assert (store.nodes / "other_kid_grand.txt").exists()
    assert "- kid\n" not in store.read_raw("root")
    assert "- kid\n" in store.read_raw("other")


def test_move_root_under_a_root(store):
    store.capture(None, "a")
    store.capture(None, "b")
    assert store.move("b", "a") == "a_b"
    # b is no longer a root
    assert [r["stem"] for r in store.roots()] == ["a"]


def test_move_refuses_into_own_subtree(store):
    store.capture(None, "root")
    store.capture("root", "kid")
    store.resolve("root_kid")
    with pytest.raises(ValueError):
        store.move("root", "root_kid")


def test_move_clash_auto_renames(store):
    store.capture(None, "root")
    store.capture(None, "other")
    store.capture("root", "kid")
    store.resolve("root_kid")
    store.capture("other", "kid")
    store.resolve("other_kid")
    # a clash is not an error: the moved node auto-renames
    assert store.move("root_kid", "other") == "other_kid 2"
    assert (store.nodes / "other_kid 2.txt").exists()
    assert "- kid 2\n" in store.read_raw("other")


def test_move_clash_skips_taken_suffixes(store):
    store.capture(None, "root")
    store.capture(None, "other")
    store.capture("root", "kid")
    store.resolve("root_kid")
    store.capture("other", "kid")
    store.resolve("other_kid")
    store.capture("other", "kid 2")
    store.resolve("other_kid 2")
    assert store.move("root_kid", "other") == "other_kid 3"


def test_move_adopts_ghost_line(store):
    store.capture(None, "root")
    store.capture("root", "kid")
    store.resolve("root_kid")
    store.capture(None, "other")
    store.write_raw("other", "- kid\n")  # a ghost reference already there
    assert store.move("root_kid", "other") == "other_kid"
    # the ghost line was adopted, not duplicated
    assert store.read_raw("other") == "- kid\n"
    assert "- kid\n" not in store.read_raw("root")


def test_move_to_same_parent_is_noop(store):
    store.capture(None, "root")
    store.capture("root", "kid")
    store.resolve("root_kid")
    assert store.move("root_kid", "root") == "root_kid"


def test_move_to_root_level(store):
    store.capture(None, "root")
    store.capture("root", "kid")
    store.capture("root_kid", "grand")
    store.resolve("root_kid")
    store.resolve("root_kid_grand")
    assert store.move("root_kid", None) == "kid"
    assert (store.nodes / "kid.txt").exists()
    assert not (store.nodes / "root_kid.txt").exists()
    # the descendant's filename followed the move
    assert (store.nodes / "kid_grand.txt").exists()
    assert "- kid\n" not in store.read_raw("root")
    # kid is now a root alongside root
    assert [r["stem"] for r in store.roots()] == ["kid", "root"]


def test_move_to_root_clash_auto_renames(store):
    store.capture(None, "root")
    store.capture("root", "root")
    store.resolve("root_root")
    assert store.move("root_root", None) == "root 2"
    assert [r["stem"] for r in store.roots()] == ["root", "root 2"]


def test_move_follows_last_position(store):
    store.capture(None, "root")
    store.capture("root", "kid")
    store.capture("root_kid", "grand")
    store.resolve("root_kid")
    store.resolve("root_kid_grand")
    store.capture(None, "other")
    store.set_state({"stems": ["root_kid_grand"], "cursor": 0})
    store.move("root_kid", "other")
    assert store.get_state()["visit_history"] == {
        "stems": ["other_kid_grand"],
        "cursor": 0,
    }


def test_move_follows_every_trail_stop_in_the_subtree(store):
    store.capture(None, "root")
    store.capture("root", "kid")
    store.resolve("root_kid")
    store.capture(None, "other")
    store.set_state({"stems": ["root", "root_kid", None], "cursor": 2})
    store.move("root", "other")
    # every stop in the moved subtree follows — the moved node keeps its
    # name under the new parent — home stops and the cursor ride along
    assert store.get_state()["visit_history"] == {
        "stems": ["other_root", "other_root_kid", None],
        "cursor": 2,
    }


def test_move_a_ghost_under_another_parent(store):
    # a ghost has no file: its move is just the dash line, on both sides
    store.set_preference("capture_todo", False)  # a typed line stays a ghost
    store.capture(None, "root")
    store.capture(None, "other")
    store.write_prose("root", "- kid\n")
    assert not (store.nodes / "root_kid.txt").exists()
    assert store.move("root_kid", "other") == "other_kid"
    assert not (store.nodes / "other_kid.txt").exists()
    assert "- kid\n" not in store.read_raw("root")
    assert "- kid\n" in store.read_raw("other")


def test_move_refuses_a_ghost_to_root_level(store):
    store.set_preference("capture_todo", False)
    store.capture(None, "root")
    store.write_prose("root", "- kid\n")
    with pytest.raises(ValueError):
        store.move("root_kid", None)


def test_move_refuses_a_stem_no_prose_names(store):
    store.capture(None, "root")
    with pytest.raises(ValueError):
        store.move("root_kid", None)
    store.capture(None, "other")
    with pytest.raises(ValueError):
        store.move("root_kid", "other")


def test_move_into_a_ghost_parent_materializes_it(store):
    store.set_preference("capture_todo", False)
    store.capture(None, "root")
    store.write_prose("root", "- shell\n")
    store.capture("root", "kid")
    store.resolve("root_kid")
    assert not (store.nodes / "root_shell.txt").exists()
    assert store.move("root_kid", "root_shell") == "root_shell_kid"
    # the ghost materialized, and the file cascade followed the lineage
    assert (store.nodes / "root_shell.txt").exists()
    assert (store.nodes / "root_shell_kid.txt").exists()
    assert "- kid\n" not in store.read_raw("root")
    assert "- kid\n" in store.read_raw("root_shell")
