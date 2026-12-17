# A node's life: capturing a root or child, reading one node and its
# children, resolving a ghost into a file, and deleting a node with its
# subtree (with the size and orphan counts that go with a delete).


import pytest
from keeping_track import forest


def test_capture_root_and_child(store):
    stem, created = store.capture(None, "welcome")
    assert created and stem == "welcome"
    # a new root starts with no status: the segmented control decides later
    assert (store.nodes / "welcome.txt").read_text() == ""

    # a child is only the dash line — an unwritten child, like hand-typed
    child, created = store.capture("welcome", "keep_track")
    assert not created
    assert not (store.nodes / "welcome_keep__track.txt").exists()
    assert "- keep_track\n" in store.read_raw("welcome")


def test_capture_adopts_existing_root(store):
    store.write_raw("orphan", "precious content\n")
    stem, created = store.capture(None, "orphan")
    assert not created
    # adopted as-is, never overwritten
    assert store.read_raw("orphan") == "precious content\n"


def test_capture_adopts_existing_child(store):
    store.capture(None, "parent")
    # the file's stem escapes the child name's underscore: "hidden_child"
    store.write_raw("parent_hidden__child", "keep me\n")
    _, created = store.capture("parent", "hidden_child")
    assert not created
    assert store.read_raw("parent_hidden__child") == "keep me\n"
    assert "- hidden_child\n" in store.read_raw("parent")


def test_capture_appends_at_end_after_existing_children(store):
    store.capture(None, "root")
    store.capture("root", "first")
    store.capture("root", "second")
    raw = store.read_raw("root")
    assert raw.index("- first\n") < raw.index("- second\n")


def test_capture_with_status_materializes_the_child(store):
    store.capture(None, "root")
    store.capture("root", "task", "todo")
    # the dash line lives in the parent, and the child is a real file
    # with that status — a task, not a note-to-self
    assert "- task\n" in store.read_raw("root")
    assert store.read_raw("root_task") == "status: todo\n\n"
    node = store.read_node("root")
    assert node["children"][0]["status"] == "todo"
    assert node["children"][0]["exists"]


def test_capture_with_status_adopts_existing_child(store):
    store.capture(None, "root")
    store.write_raw("root_task", "precious\n")
    store.capture("root", "task", "todo")
    # the file was there: adopted as-is, never overwritten
    assert store.read_raw("root_task") == "precious\n"


def test_capture_rejects_invalid_status(store):
    store.capture(None, "root")
    with pytest.raises(ValueError):
        store.capture("root", "task", "someday")
    # nothing was written
    assert store.read_raw("root") == ""


def test_read_node_children_status_and_ghosts(store):
    store.capture(None, "root")
    store.set_status("root", "doing")
    store.capture("root", "materialized")
    store.resolve("root_materialized")  # the ghost becomes a statusless file
    node = store.read_node("root")
    assert node["status"] == "doing"
    assert node["parent"] is None
    assert node["children"][0] == {
        "name": "materialized",
        "stem": "root_materialized",
        "path": ["root", "materialized"],
        "status": None,
        "exists": True,
        "hint": "",
        "n_children": 0,
        "statuses": [],
    }

    # a ghost: dash line without a file
    status, prose = forest.split_content(store.read_raw("root"))
    store.write_raw("root", forest.join_content(status, prose + "- ghost_child\n"))
    ghost = store.read_node("root")["children"][1]
    assert ghost["name"] == "ghost_child"
    assert ghost["exists"] is False


def test_delete_scratches_first_dash_line(store):
    store.capture(None, "root")
    store.capture("root", "child")
    store.capture("root", "child")  # duplicate line, same child
    assert store.read_raw("root").count("- child\n") == 2
    store.delete("root_child")
    assert not (store.nodes / "root_child.txt").exists()
    assert store.read_raw("root").count("- child\n") == 1


def test_delete_takes_the_subtree(store):
    store.capture(None, "root")
    store.capture("root", "child")
    store.capture("root_child", "grandchild")
    store.resolve("root_child")  # materialize the subtree
    store.resolve("root_child_grandchild")
    count = store.delete("root_child")
    assert count == 2
    assert not (store.nodes / "root_child.txt").exists()
    assert not (store.nodes / "root_child_grandchild.txt").exists()
    assert "- child\n" not in store.read_raw("root")


def test_delete_root_removes_just_the_file(store):
    store.capture(None, "solo")
    assert store.delete("solo")
    assert not (store.nodes / "solo.txt").exists()


def test_subtree_size(store):
    store.capture(None, "root")
    store.capture("root", "kid")
    store.capture("root_kid", "grand")
    store.resolve("root_kid")
    store.resolve("root_kid_grand")
    # only materialized files count — ghosts have nothing to delete
    assert store.subtree_size("root") == 3
    assert store.subtree_size("root_kid") == 2
    assert store.subtree_size("missing") == 0


def test_orphans_and_sweep(store):
    store.capture(None, "root")
    store.capture("root", "kid")
    store.resolve("root_kid")  # a materialized child is not an orphan
    store.write_raw("hidden_stray", "unreferenced\n")  # parent "hidden" doesn't exist
    store.write_raw("hidden_stray_kid", "orphan of the orphan\n")
    store.write_raw("keep__me", "a root, fine\n")
    assert store.orphans() == ["hidden_stray", "hidden_stray_kid"]
    assert store.sweep() == 2
    assert store.orphans() == []
    assert (store.nodes / "keep__me.txt").exists()
    assert (store.nodes / "root_kid.txt").exists()


def test_resolve_materializes_ghost(store):
    assert not store.exists("ghost")
    store.resolve("ghost")
    assert store.exists("ghost")
    # a materialized node starts with no status: the segmented control
    # decides later
    assert store.read_node("ghost")["status"] is None


def test_resolve_adopts_orphan_without_overwrite(store):
    store.write_raw("orphan", "content\n")
    node = store.resolve("orphan")
    assert node["prose"] == "content\n"


def test_resolve_with_a_status_materializes_a_todo(store):
    # the unwritten chip: the ghost becomes a real todo, and the parent's
    # prose stays exactly as it was — its dash line was already there
    store.capture(None, "root")
    store.capture("root", "ghost")
    node = store.resolve("root_ghost", "todo")
    assert node["exists"] is True and node["status"] == "todo"
    assert store.read_raw("root") == "- ghost\n"
