# Dissolving a node into its parent: the prose join, the verbose form,
# status and children, clashes and the refused roots.


import pytest
from keeping_track import forest


def test_merge_joins_the_parent_prose(store):
    store.capture(None, "root")
    store.capture("root", "kid")
    store.set_preference("capture_todo", False)
    store.write_prose("root_kid", "hello\n- leaf\n")  # leaf stays a ghost
    parent = store.merge("root_kid")
    assert parent == "root"
    # the note is gone: file and dash line
    assert not store.exists("root_kid")
    assert "- kid" not in store.read_raw("root")
    # its prose joined the parent, the leaf dash line with it
    raw = store.read_raw("root")
    assert "hello" in raw
    assert "- leaf" in raw
    # the ghost stayed a ghost: it materializes under the parent now
    assert not store.exists("root_leaf")


def test_merge_verbose_leaves_a_labeled_block(store):
    store.capture(None, "root")
    store.capture("root", "kid")
    store.write_prose("root_kid", "hello\nworld\n")
    store.set_preference("verbose_merge", True)
    store.merge("root_kid")
    # the prose sits in its own block: the name, a --- separator, then
    # the prose, blank lines before and after
    raw = store.read_raw("root")
    assert "\nkid:\n---\nhello\nworld\n\n" in raw
    # the --- line is plain prose, never a dash line: nothing to parse
    assert store.read_node("root")["children"] == []


def test_merge_verbose_off_by_default(store):
    store.capture(None, "root")
    store.capture("root", "kid")
    store.write_prose("root_kid", "hello\n")
    store.merge("root_kid")
    # off by default: the prose joins bare, no label, no separator
    assert store.read_raw("root") == "hello\n"


def test_merge_verbose_empty_note_scratches_the_line(store):
    store.capture(None, "root")
    store.capture("root", "kid")
    store.resolve("root_kid")  # the ghost materializes, its prose stays empty
    store.set_preference("verbose_merge", True)
    store.merge("root_kid")
    # an empty note has nothing to label: the line is scratched as before
    assert store.read_raw("root") == ""


def test_merge_drops_the_node_status(store):
    store.capture(None, "root")
    store.capture("root", "kid")
    store.set_status("root", "doing")
    store.set_status("root_kid", "todo")
    store.merge("root_kid")
    status, prose = forest.split_content(store.read_raw("root"))
    # the parent keeps its own status; the merged one is gone
    assert status == "doing"
    assert "status: todo" not in store.read_raw("root")


def test_merge_cascades_materialized_children(store):
    store.capture(None, "root")
    store.capture("root", "kid")
    store.capture("root_kid", "leaf")
    store.resolve("root_kid_leaf")
    store.capture("root_kid_leaf", "bud")
    store.resolve("root_kid_leaf_bud")
    store.merge("root_kid")
    # the whole lineage re-prefixes to the new one
    assert store.exists("root_leaf")
    assert store.exists("root_leaf_bud")
    assert not store.exists("root_kid_leaf")
    assert not store.exists("root_kid_leaf_bud")


def test_merge_auto_renames_on_clash(store):
    store.capture(None, "root")
    store.capture("root", "kid")
    store.capture("root", "soon")
    store.resolve("root_soon")
    store.capture("root_kid", "soon")
    store.resolve("root_kid_soon")
    store.merge("root_kid")
    # the clash auto-renamed: the dash line and the file follow
    assert "- soon 2" in store.read_raw("root")
    assert store.exists("root_soon 2")
    assert store.exists("root_soon")  # the parent's own, untouched
    assert not store.exists("root_kid_soon")


def test_merge_clash_avoids_files_without_dash_lines(store):
    # a file at the target stem with no dash line behind it (an orphan)
    # is a clash too — the rename must never clobber it
    store.capture(None, "root")
    store.capture("root", "kid")
    store.capture("root_kid", "stray")
    store.resolve("root_kid_stray")
    (store.nodes / "root_stray.txt").write_text("precious\n", encoding="utf-8")
    store.merge("root_kid")
    assert (store.nodes / "root_stray.txt").read_text() == "precious\n"
    assert store.exists("root_stray 2")


def test_merge_child_named_like_the_node(store):
    # a child named like the node itself renames ONTO the node's stem —
    # the unlink must never take the renamed file with it
    store.capture(None, "root")
    store.capture("root", "kid")
    store.capture("root_kid", "kid")
    store.resolve("root_kid_kid")
    store.write_raw("root_kid_kid", "kept\n")
    store.merge("root_kid")
    assert store.exists("root_kid")
    assert store.read_raw("root_kid") == "kept\n"


def test_merge_fills_the_prose_where_the_dash_line_was(store):
    store.capture(None, "root")
    store.write_prose("root", "before\n- kid\nafter\n")
    store.resolve("root_kid")
    store.write_prose("root_kid", "hello\n")
    store.merge("root_kid")
    # the prose takes the dash line's place; the rest keeps its order
    assert store.read_raw("root") == "before\nhello\nafter\n"


def test_merge_empty_note_just_scratches(store):
    store.capture(None, "root")
    store.capture("root", "kid")
    store.resolve("root_kid")  # an empty note
    store.merge("root_kid")
    assert store.read_raw("root") == ""


def test_merge_refuses_roots(store):
    store.capture(None, "root")
    with pytest.raises(ValueError):
        store.merge("root")


def test_merge_refuses_missing_nodes(store):
    store.capture(None, "root")
    with pytest.raises(ValueError):
        store.merge("root_nope")
