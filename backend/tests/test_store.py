import os
import time
from pathlib import Path

import pytest

from keeping_track import forest
from keeping_track.store import Store


@pytest.fixture()
def store(tmp_path):
    return Store(tmp_path / "nodes")


# --- capture ---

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


# --- read_node ---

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


# --- delete ---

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


# --- rename ---

def test_rename_root_cascades_filenames_only(store):
    store.capture(None, "old")
    store.capture("old", "child")
    store.capture("old_child", "grand")
    store.capture("old", "other")
    store.capture(None, "keep__me")  # unrelated root, escaped stem
    store.resolve("old_child")  # renames cascade over materialized files
    store.resolve("old_child_grand")

    new = store.rename("old", "new")
    assert new == "new"
    assert (store.nodes / "new.txt").exists()
    assert not (store.nodes / "old.txt").exists()
    assert (store.nodes / "new_child.txt").exists()
    assert (store.nodes / "new_child_grand.txt").exists()
    assert not (store.nodes / "old_child.txt").exists()
    # unrelated node untouched — name "keep__me" escapes to "keep____me.txt"
    assert (store.nodes / "keep____me.txt").exists()
    # text untouched — filenames carry the lineage
    assert "- other\n" in store.read_raw("new")


def test_rename_rewrites_parent_dash_line_in_place(store):
    store.capture(None, "root")
    store.capture("root", "first")
    store.capture("root", "kid")
    store.capture("root", "last")
    store.resolve("root_kid")  # rename works on materialized nodes
    store.rename("root_kid", "renamed")
    assert store.read_raw("root") == "- first\n- renamed\n- last\n"


def test_rename_escaped_name(store):
    store.capture(None, "root")
    store.rename("root", "my_var")
    # the root's own name escapes: my_var → my__var.txt
    assert (store.nodes / "my__var.txt").exists()


def test_rename_prefix_false_positive(store):
    # a root named "test_" lives in "test__.txt" — NOT a descendant of "test"
    store.capture(None, "test")
    store.capture("test", "child")
    store.capture(None, "test_")
    store.resolve("test_child")  # materialize, so the rename cascade has it
    store.rename("test", "new")
    assert (store.nodes / "test__.txt").exists()
    assert (store.nodes / "new_child.txt").exists()


def test_rename_onto_existing_auto_renames(store):
    store.capture(None, "a")
    store.capture(None, "b")
    assert store.rename("a", "b") == "b 2"
    assert (store.nodes / "b.txt").exists()  # the target is untouched
    assert (store.nodes / "b 2.txt").exists()


def test_rename_onto_orphan_auto_renames(store):
    # a stranded file occupies the name but no dash line declares it, so
    # the tree cannot show it; the rename must not dead-end on that clash
    store.capture(None, "root")
    store.capture("root", "rename node")
    store.resolve("root_rename node")
    (store.nodes / "root_rename nodem.txt").write_text("orphan\n")

    assert store.rename("root_rename node", "rename nodem") == "root_rename nodem 2"
    assert (store.nodes / "root_rename nodem.txt").read_text() == "orphan\n"
    assert store.read_raw("root") == "- rename nodem 2\n"


def test_rename_same_name_is_noop(store):
    store.capture(None, "same")
    store.rename("same", "same")
    assert (store.nodes / "same.txt").exists()


# --- move (re-parent; drag & drop) ---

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
    store.set_state("root_kid_grand")
    store.move("root_kid", "other")
    assert store.get_state()["last_position"] == "other_kid_grand"


# --- merge (dissolve a node into its parent) ---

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


# --- the name rule: control characters and long names ---

def test_write_prose_rejects_control_character_names(store):
    store.capture(None, "root")
    with pytest.raises(ValueError):
        store.write_prose("root", "- a\0b\n")
    # nothing was written: the root's prose is untouched
    assert store.read_raw("root") == ""


def test_write_prose_rejects_long_names(store):
    store.capture(None, "root")
    store.write_prose("root", "- other\n")
    with pytest.raises(ValueError):
        store.write_prose("root", f"- {'_' * 140}\n")
    # the whole save is rejected: the existing line survives
    assert "- other" in store.read_raw("root")


def test_long_ghost_line_rejected_at_save(store):
    store.capture(None, "root")
    name = "_" * 140
    with pytest.raises(ValueError):
        store.write_prose("root", f"- {name}\n")
    assert store.read_raw("root") == ""


def test_hand_edited_long_line_deletable(store):
    # a dash line the app would never write: it can be deleted, but it
    # can never resolve, and the delete confirm counts zero files
    store.capture(None, "root")
    store.write_prose("root", "- other\n")
    name = "_" * 140
    store.write_raw("root", f"- {name}\n- other\n")
    stem = forest.child_stem("root", name)
    with pytest.raises(ValueError):
        store.resolve(stem)
    assert store.subtree_size(stem) == 0
    store.write_prose("root", "- other\n")
    assert name not in store.read_raw("root")
    assert "- other" in store.read_raw("root")


def test_merge_rejects_illegal_child_names(store):
    store.capture(None, "root")
    store.capture("root", "kid")
    store.write_raw("root_kid", "- a\0b\n")  # hand-edited garbage
    with pytest.raises(ValueError):
        store.merge("root_kid")
    # nothing moved: the parent keeps its dash line, the note survives
    assert "- kid" in store.read_raw("root")
    assert store.exists("root_kid")


def test_merge_rejects_long_child_names(store):
    store.capture(None, "root")
    store.capture("root", "kid")
    store.write_raw("root_kid", f"- {'_' * 140}\n")
    with pytest.raises(ValueError):
        store.merge("root_kid")
    assert "- kid" in store.read_raw("root")
    assert store.exists("root_kid")


# --- prose saves follow dash-line edits (an edited line is a rename) ---

def test_write_prose_renames_edited_dash_line(store):
    store.capture(None, "root")
    store.capture("root", "old")  # "- old\n" in root
    store.capture("root_old", "grand")
    store.resolve("root_old")  # renames only apply to materialized children
    store.resolve("root_old_grand")
    store.write_prose("root", "- new\n")  # the dash line "old" → "new"
    assert (store.nodes / "root_new.txt").exists()
    assert not (store.nodes / "root_old.txt").exists()
    # the descendant's filename followed the rename
    assert (store.nodes / "root_new_grand.txt").exists()
    child = store.read_node("root")["children"][0]
    # "- grand" survived the file rename; grand is an unwritten ghost
    assert child == {"name": "new", "stem": "root_new", "status": None, "exists": True, "hint": "", "n_children": 1, "statuses": [None]}


def test_write_prose_mid_list_edit(store):
    store.capture(None, "root")
    for name in ("a", "b", "c"):
        store.capture("root", name)
        store.resolve(f"root_{name}")  # materialize, so the edit renames
    store.write_prose("root", "- a\n- x\n- c\n")
    assert (store.nodes / "root_a.txt").exists()
    assert (store.nodes / "root_c.txt").exists()
    assert (store.nodes / "root_x.txt").exists()
    assert not (store.nodes / "root_b.txt").exists()


def test_write_prose_rename_clash_auto_renames(store):
    # the typed target is already held by a file the tree cannot show (an
    # orphan): the edited line still renames its node — the target
    # auto-suffixes and the saved line follows, so no new orphan appears
    store.capture(None, "root")
    store.capture("root", "rename nodem")
    store.resolve("root_rename nodem")
    store.write_raw("root_rename nodem", "status: todo\n\n")
    store.resolve("root_rename node")  # an empty file already at the target

    store.write_prose("root", "- rename node\n")

    assert store.read_raw("root") == "- rename node 2\n"
    assert store.read_raw("root_rename node 2") == "status: todo\n\n"
    assert store.read_raw("root_rename node") == ""  # the occupant is untouched
    assert store.orphans() == ["root_rename node"]  # only the pre-existing one


def test_write_prose_rename_clash_keeps_an_identical_line(store):
    store.capture(None, "root")
    for name in ("a", "b"):
        store.capture("root", name)
        store.resolve(f"root_{name}")
    store.write_raw("root_a", "a body\n")
    store.write_raw("root_b", "b body\n")

    # both lines retyped to the same name: the first takes it, the second
    # auto-suffixes — order preserved, neither node stranded
    store.write_prose("root", "- c\n- c\n")

    assert store.read_raw("root") == "- c\n- c 2\n"
    assert store.read_raw("root_c") == "a body\n"
    assert store.read_raw("root_c 2") == "b body\n"
    assert store.orphans() == []


def test_write_prose_rename_that_absorbs_a_neighbour_leaves_no_orphan(store):
    # correcting a name can align two old lines against one new one:
    # "- testing" becomes "- testing1" while "- test" disappears. The line
    # edit is one unbalanced replace, but only the paired name may rename —
    # the surplus child has no line left, so it must be deleted with it,
    # never stranded as a file no dash line declares.
    store.capture(None, "root")
    for name in ("testing", "test"):
        store.capture("root", name)
        store.resolve(f"root_{name}")
    store.write_raw("root_testing", "testing body\n")
    store.write_raw("root_test", "test body\n")

    store.write_prose("root", "- testing1\n")

    assert store.read_raw("root") == "- testing1\n"
    assert store.read_raw("root_testing1") == "testing body\n"
    assert not (store.nodes / "root_test.txt").exists()
    assert store.orphans() == []


def test_write_prose_case_only_rename_keeps_the_spelling_change(store):
    store.capture(None, "root")
    store.write_raw("root_Foo", "body\n")
    store.write_raw("root", "- Foo\n")

    store.write_prose("root", "- foo\n")

    assert store.read_raw("root") == "- foo\n"
    assert (store.nodes / "root_foo.txt").read_text() == "body\n"
    assert not (store.nodes / "root_Foo.txt").exists()
    assert store.orphans() == []


def test_write_prose_new_line_stays_ghost(store):
    store.capture(None, "root")
    store.capture("root", "a")
    store.set_preference("capture_todo", False)
    store.write_prose("root", "- a\n- b\n")  # added, nothing removed
    child = store.read_node("root")["children"][1]
    assert child["name"] == "b"
    assert child["exists"] is False  # ghost — outline-first flow untouched
    assert not (store.nodes / "root_b.txt").exists()


def test_write_prose_removed_line_deletes_subtree(store):
    store.capture(None, "root")
    store.capture("root", "a")
    store.capture("root_a", "sub")
    store.resolve("root_a")  # materialize the subtree
    store.resolve("root_a_sub")
    store.write_prose("root", "")  # line removed → the node goes with it
    assert not (store.nodes / "root_a.txt").exists()
    assert not (store.nodes / "root_a_sub.txt").exists()
    assert store.read_node("root")["children"] == []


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


def test_windows_illegal_characters_stay_one_node(store):
    parent, _ = store.capture(None, "Fokus")
    child, _ = store.capture(parent, "Perhaps a tree view of nodes?")
    store.resolve(child)

    stem = forest.build(["Fokus", "Perhaps a tree view of nodes?"])
    assert child == stem
    assert (store.nodes / f"{stem}.txt").exists()
    assert store.read_node(child)["name"] == "Perhaps a tree view of nodes?"
    assert store.orphans() == []


def test_names_are_case_insensitive_on_any_filesystem(store):
    stem, created = store.capture(None, "Foo")
    assert created
    assert (store.nodes / "Foo.txt").exists()
    assert store.exists("foo")
    store.write_raw("foo", "hello\n")
    assert (store.nodes / "Foo.txt").read_text() == "hello\n"
    assert [root["name"] for root in store.roots()] == ["Foo"]


def test_case_only_rename_changes_spelling(store):
    stem, _ = store.capture(None, "Foo")
    store.write_raw(stem, "body\n")

    assert store.rename(stem, "foo") == "foo"
    assert not (store.nodes / "Foo.txt").exists()
    assert (store.nodes / "foo.txt").read_text() == "body\n"


def test_case_conflicting_name_auto_renames(store):
    store.capture(None, "Foo")
    other, _ = store.capture(None, "Bar")
    assert store.rename(other, "foo") == "foo 2"
    assert (store.nodes / "Foo.txt").exists()  # the case variant is untouched
    assert (store.nodes / "foo 2.txt").exists()


def test_nfd_filename_is_the_same_node(store):
    (store.nodes / "cafe\u0301.txt").write_text("hi\n", encoding="utf-8")

    assert store.exists("café")
    assert store.read_raw("café") == "hi\n"
    assert [root["name"] for root in store.roots()] == ["café"]
    assert store.orphans() == []


def test_child_capture_ignores_case_duplicates(store):
    parent, _ = store.capture(None, "root")
    store.capture(parent, "Foo")
    store.capture(parent, "foo")

    assert store.read_raw(parent).count("- Foo") == 1
    assert len(store.read_node(parent)["children"]) == 1


def test_wsl_directory_listing_normalizes_to_windows_stems(store, monkeypatch):
    root = forest.build(["Root: one?"])
    parent = forest.build(["Fokus"])
    child = forest.build(["Fokus", "Perhaps a tree view of nodes?"])
    (store.nodes / f"{root}.txt").write_text("hello\n", encoding="utf-8")
    (store.nodes / f"{parent}.txt").write_text(
        "- Perhaps a tree view of nodes?\n", encoding="utf-8"
    )
    (store.nodes / f"{child}.txt").write_text("status: todo\n\n", encoding="utf-8")

    # WSL's drvfs renders NTFS's private-use characters as the original
    # ASCII in a directory listing, though the same file opens by either
    # spelling. Model that view without touching the real files.
    class DrvfsPath:
        def __init__(self, real):
            self.real = real

        @property
        def stem(self):
            return forest.decode_illegal(self.real.stem)

        @property
        def name(self):
            return forest.decode_illegal(self.real.name)

        def read_text(self, *args, **kwargs):
            return self.real.read_text(*args, **kwargs)

        def rename(self, target):
            return self.real.rename(target)

        def exists(self):
            return self.real.exists()

        def unlink(self, *args, **kwargs):
            return self.real.unlink(*args, **kwargs)

    class DrvfsDir:
        def __init__(self, real):
            self.real = real

        def glob(self, pattern):
            return [DrvfsPath(p) for p in self.real.glob(pattern)]

        def __truediv__(self, name):
            return self.real / name

    monkeypatch.setattr(store, "nodes", DrvfsDir(store.nodes))

    assert store.orphans() == []
    roots = {r["stem"]: r for r in store.roots()}
    assert roots[root]["name"] == "Root: one?"
    assert roots[parent]["name"] == "Fokus"
    assert store.read_node(child)["name"] == "Perhaps a tree view of nodes?"


def test_write_prose_reorder_does_not_rename(store):
    store.capture(None, "root")
    store.capture("root", "a")
    store.capture("root", "b")
    store.resolve("root_a")
    store.resolve("root_b")
    store.write_prose("root", "- b\n- a\n")  # pure reorder
    assert (store.nodes / "root_a.txt").exists()
    assert (store.nodes / "root_b.txt").exists()


def test_write_prose_ghost_edit_stays_ghost(store):
    store.capture(None, "root")
    store.set_preference("capture_todo", False)
    store.write_prose("root", "- ghost\n")
    store.write_prose("root", "- renamed\n")  # a ghost being renamed: no file to move
    child = store.read_node("root")["children"][0]
    assert child == {"name": "renamed", "stem": "root_renamed", "status": None, "exists": False, "hint": "", "n_children": 0, "statuses": []}


# --- resolve ---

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


def test_read_node_children_hints(store):
    store.capture(None, "root")
    store.capture("root", "kid")
    store.write_prose("root_kid", "first line here\n- not content\n")
    node = store.read_node("root")
    # the hint skips dash lines (those declare subnodes, not content)
    assert node["children"][0]["hint"] == "first line here"


def test_hint_caps_at_three_lines(store):
    store.capture(None, "root")
    store.capture("root", "kid")
    store.write_prose("root_kid", "one\ntwo\nthree\nfour\n- not content\n")
    node = store.read_node("root")
    assert node["children"][0]["hint"] == "one\ntwo\nthree"


def test_n_children_counts_dash_lines(store):
    store.capture(None, "root")
    store.capture("root", "kid")
    store.capture("root_kid", "grand")
    # root's card shows kid having one direct child (the ghost grand counts)
    assert store.read_node("root")["children"][0]["n_children"] == 1
    store.write_prose("root_kid", "- a\n- b\n- c\n")
    # kid's card now shows three
    assert len(store.read_node("root_kid")["children"]) == 3
    assert store.read_node("root")["children"][0]["n_children"] == 3


def test_child_count_dots_and_page_agree_on_duplicate_lines(store):
    # a name is one node whatever case it was typed in: the card's count,
    # its dots, the node's own page and the map must all say the same
    store.capture(None, "parent")
    store.capture("parent", "kid")
    store.resolve("parent_kid")
    store.write_prose("parent_kid", "- A\n- a\n- B\n")
    store.resolve("parent_kid_A")
    store.resolve("parent_kid_B")
    card = store.read_node("parent")["children"][0]
    assert card["n_children"] == 2
    assert len(card["statuses"]) == 2
    assert len(store.read_node("parent_kid")["children"]) == 2
    mapped = {n["stem"]: n for n in store.forest_payload()["nodes"]}
    assert mapped["parent_kid"]["n_children"] == 2


def test_child_count_and_dots_agree_when_archived_is_hidden(store):
    # the hidden-archived subtraction must come from the same deduped
    # walk, or a duplicate line makes the count disagree with the dots
    store.capture(None, "parent")
    store.capture("parent", "kid")
    store.resolve("parent_kid")
    store.write_prose("parent_kid", "- A\n- a\n")
    store.resolve("parent_kid_A")
    store.set_status("parent_kid_A", "archived")
    card = store.read_node("parent")["children"][0]
    assert card["n_children"] == 0
    assert card["statuses"] == []


def test_archived_peek_dedupes_duplicate_lines(store):
    # one file, one card — even when its dash line is written twice
    store.capture(None, "root")
    store.capture("root", "kid")
    store.resolve("root_kid")
    store.capture("root", "kid")
    store.set_status("root_kid", "archived")
    peek = store.archived_children("root")
    assert [(c["name"], c["stem"]) for c in peek] == [("kid", "root_kid")]
    # and the delete removes the file once, not the same file twice
    assert store.delete_archived_children("root") == 1
    assert not (store.nodes / "root_kid.txt").exists()


def test_subtree_size_matches_delete_with_duplicate_lines(store):
    store.capture(None, "root")
    store.resolve("root")
    store.capture("root", "child")
    store.resolve("root_child")
    store.capture("root_child", "grand")
    store.resolve("root_child_grand")
    store.capture("root", "child")  # the same dash line twice
    # the confirm must not promise more than the delete takes
    assert store.subtree_size("root") == 3
    assert store.delete("root") == 3


def test_child_statuses_for_dots(store):
    store.capture(None, "root")
    store.capture("root", "kid")
    store.resolve("root_kid")
    store.set_status("root_kid", "doing")
    store.capture("root_kid", "grand")
    store.resolve("root_kid_grand")
    store.set_status("root_kid_grand", "done")
    store.capture("root", "note")
    store.write_prose("root", "- kid\n- note\n- ghost\n")
    node = store.read_node("root")
    # each dot on root's kid-card is colored by that child's status
    assert node["children"][0]["statuses"] == ["done"]
    assert node["children"][1]["statuses"] == []
    # a ghost child has no statuses of its own
    assert node["children"][2]["statuses"] == []


def test_diff_dash_lines(store):
    store.capture(None, "root")
    store.capture("root", "kid")
    store.resolve("root_kid")  # renames only apply to materialized children
    plan = store.diff_dash_lines("root", "- kid\n", "- renamed\n")
    assert plan == {
        "renames": [["kid", "renamed"]],
        "deletions": [],
        "insertions": [],
    }
    plan = store.diff_dash_lines("root", "- kid\n", "")
    assert plan == {"renames": [], "deletions": ["kid"], "insertions": []}
    plan = store.diff_dash_lines("root", "- a\n- b\n", "- b\n- a\n")
    assert plan == {
        "renames": [],
        "deletions": [],
        "insertions": [],
    }  # a pure reorder
    # a genuinely new line is an insertion; a moved one is not
    plan = store.diff_dash_lines("root", "- a\n- b\n", "- b\n- new\n- a\n")
    assert plan == {"renames": [], "deletions": [], "insertions": ["new"]}


# --- home ---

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


# --- app state: the forests list, one current, per-forest positions ---

def test_last_position_round_trip(store):
    base = store.get_state()
    assert base["last_position"] is None
    assert base["nodes_dir"] == str(store.nodes)
    # the current forest is synthesized into the list before anything
    # is persisted
    assert base["forests"] == [{"nodes_dir": str(store.nodes), "last_position": None}]
    store.set_state("some stem")
    state = store.get_state()
    assert state["last_position"] == "some stem"
    assert state["forests"][0]["last_position"] == "some stem"


# --- prose / status writes ---

def test_write_prose_preserves_status(store):
    store.capture(None, "task")
    store.set_status("task", "doing")
    store.write_prose("task", "hello\n")
    node = store.read_node("task")
    assert node["status"] == "doing"
    assert node["prose"] == "hello\n"


def test_set_status_round_trip(store):
    store.capture(None, "note")
    store.write_prose("note", "words\n")
    store.set_status("note", "done")
    assert store.read_raw("note") == "status: done\n\nwords\n"
    store.set_status("note", None)
    assert store.read_raw("note") == "words\n"


# --- archive done children (bulk status write, no cascade) ---

def test_archive_done_children(store):
    store.capture(None, "root")
    store.capture("root", "done kid", "done")
    store.capture("root", "todo kid", "todo")
    store.capture("root", "archived kid", "archived")
    store.capture("root_done kid", "grand kid", "done")
    changed = store.archive_done_children("root")
    assert changed == ["root_done kid"]
    assert store.read_node("root_done kid")["status"] == "archived"
    # the non-done children are untouched
    assert store.read_node("root_todo kid")["status"] == "todo"
    assert store.read_node("root_archived kid")["status"] == "archived"
    # no cascade: the done grandchild stays done
    assert store.read_node("root_done kid_grand kid")["status"] == "done"


def test_archive_done_children_with_nothing_done(store):
    store.capture(None, "root")
    store.capture("root", "note kid")
    assert store.archive_done_children("root") == []


def test_delete_archived_children(store):
    store.capture(None, "root")
    store.capture("root", "archived kid", "archived")
    store.capture("root", "second kid", "archived")
    store.capture("root", "todo kid", "todo")
    store.capture("root_archived kid", "grand kid", "done")
    removed = store.delete_archived_children("root")
    # each archived child's whole subtree goes: kid + grand = 2, second = 1
    assert removed == 3
    assert not store.exists("root_archived kid")
    assert not store.exists("root_archived kid_grand kid")
    assert not store.exists("root_second kid")
    assert store.exists("root_todo kid")
    # the dash lines are scratched from the parent's text
    raw = store.read_raw("root")
    assert "archived kid" not in raw
    assert "second kid" not in raw
    assert "- todo kid" in raw


def test_delete_archived_children_with_nothing_archived(store):
    store.capture(None, "root")
    store.capture("root", "todo kid", "todo")
    assert store.delete_archived_children("root") == 0


# --- the hide-archived view preference ---

def test_hide_archived_default_on(store):
    store.capture(None, "root")
    store.capture("root", "archived kid", "archived")
    # on by default: the archived child hides from the payload
    node = store.read_node("root")
    assert [c["name"] for c in node["children"]] == []
    assert node["n_archived"] == 1
    assert store.get_state()["hide_archived"] is True


def test_hide_archived_filters_children_dots_and_counts(store):
    store.capture(None, "root")
    store.capture("root", "archived kid", "archived")
    store.capture("root", "todo kid", "todo")
    store.capture("root_todo kid", "archived grand", "archived")
    store.capture("root_todo kid", "done grand", "done")
    store.set_preference("hide_archived", True)
    node = store.read_node("root")
    # the archived child is gone from the cards, but the count survives
    assert [c["name"] for c in node["children"]] == ["todo kid"]
    assert node["n_archived"] == 1
    # archived grandchildren are gone from the bullets and the counts
    kid = node["children"][0]
    assert kid["statuses"] == ["done"]
    assert kid["n_children"] == 1
    # and home's root cards agree
    root_card = next(r for r in store.roots() if r["stem"] == "root")
    assert root_card["statuses"] == ["todo"]
    assert root_card["n_children"] == 1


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


def test_prose_save_materializes_new_dash_lines_as_todo(store):
    store.capture(None, "root")
    store.set_preference("capture_todo", True)
    # a hand-typed dash line: the save materializes it as a task
    store.write_prose("root", "- typed task\n")
    assert store.read_raw("root_typed task") == "status: todo\n\n"
    node = store.read_node("root")
    assert node["children"][0]["status"] == "todo"
    assert node["children"][0]["exists"]


def test_prose_save_keeps_ghosts_without_the_preference(store):
    store.capture(None, "root")
    store.set_preference("capture_todo", False)
    # off: a hand-typed dash line stays an unwritten child
    store.write_prose("root", "- typed note\n")
    assert not store.exists("root_typed note")
    node = store.read_node("root")
    assert node["children"][0]["status"] is None


def test_prose_save_keeps_unchanged_children_statuses(store):
    store.capture(None, "root")
    store.set_preference("capture_todo", True)
    store.capture("root", "done kid", "done")
    store.capture("root", "note kid")
    # a save that leaves existing lines alone: their children keep
    # their states — only NEW dash lines materialize
    store.write_prose("root", "- done kid\n- note kid\n- typed task\n")
    node = store.read_node("root")
    statuses = {c["name"]: c["status"] for c in node["children"]}
    assert statuses == {"done kid": "done", "note kid": None, "typed task": "todo"}


def test_prose_save_rename_target_not_materialized(store):
    store.capture(None, "root")
    store.set_preference("capture_todo", True)
    store.capture("root", "old name", "done")
    # retyping the line: a rename, not an insertion — the child keeps
    # its file and its status
    store.write_prose("root", "- new name\n")
    assert store.read_raw("root_new name") == "status: done\n\n"
    assert not store.exists("root_old name")
    node = store.read_node("root")
    assert node["children"][0]["status"] == "done"


def test_prose_save_adopts_existing_file_never_overwrites(store):
    store.capture(None, "root")
    store.set_preference("capture_todo", True)
    store.write_raw("root_task", "precious\n")
    store.write_prose("root", "- task\n")
    # the file was there: adopted as-is, never overwritten
    assert store.read_raw("root_task") == "precious\n"


def test_delete_archived_reaches_hidden_children(store):
    store.capture(None, "root")
    store.capture("root", "archived kid", "archived")
    store.capture("root_archived kid", "grand kid", "done")
    store.set_preference("hide_archived", True)
    # the payload hides the child; the delete still reaches it
    assert store.read_node("root")["children"] == []
    assert store.delete_archived_children("root") == 2
    assert not store.exists("root_archived kid")
    assert not store.exists("root_archived kid_grand kid")
    assert "- archived kid" not in store.read_raw("root")


def test_archived_children_listing_ignores_the_preference(store):
    store.capture(None, "root")
    store.capture("root", "archived kid", "archived")
    store.capture("root_archived kid", "grand kid", "done")
    store.set_preference("hide_archived", True)
    listed = store.archived_children("root")
    assert [(c["name"], c["size"]) for c in listed] == [("archived kid", 2)]


def test_set_nodes_dir_switches_forest(store):
    store.capture(None, "in-the-old")
    store.set_state("in-the-old")
    new_dir = store.settings_file.parent / "elsewhere"
    resolved = store.set_nodes_dir(str(new_dir))
    assert resolved == str(new_dir)
    assert Path(resolved).is_dir()
    # the state remembers; the new forest starts with no position —
    # the old forest keeps its own in the list
    assert store.get_state()["nodes_dir"] == str(new_dir)
    assert store.get_state()["last_position"] is None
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
    store.set_state("abc")
    assert store.get_state()["last_position"] == "abc"
    # the position belongs to the current forest, in the list
    assert store.get_state()["nodes_dir"] == str(store.nodes)


def test_every_forest_keeps_its_own_last_position(store):
    store.set_nodes_dir("forest-a")
    store.set_state("stem-a")
    store.set_nodes_dir("forest-b")
    # a fresh forest starts without a position of its own
    assert store.get_state()["last_position"] is None
    store.set_state("stem-b")
    # switching back restores the first forest's position
    store.set_nodes_dir("forest-a")
    assert store.get_state()["last_position"] == "stem-a"
    # the list holds both, in the order they were chosen
    forests = store.get_state()["forests"]
    assert [f["nodes_dir"].endswith(("forest-a", "forest-b")) for f in forests] == [
        True,
        True,
    ]
    assert forests[0]["last_position"] == "stem-a"
    assert forests[1]["last_position"] == "stem-b"


def test_flat_state_migrates_to_the_forests_list(store):
    import json

    old = {"last_position": "old-stem", "nodes_dir": str(store.nodes)}
    store.settings_file.write_text(json.dumps(old), encoding="utf-8")
    state = store.get_state()
    # the flat state became the forests list, position carried along
    assert state["nodes_dir"] == str(store.nodes)
    assert state["last_position"] == "old-stem"
    assert state["forests"] == [
        {"nodes_dir": str(store.nodes), "last_position": "old-stem"}
    ]


def test_flat_state_without_nodes_dir_migrates_to_the_default_forest(store):
    import json

    store.settings_file.write_text(
        json.dumps({"last_position": "x"}), encoding="utf-8"
    )
    state = store.get_state()
    assert state["nodes_dir"] == str(store.settings_file.parent / "nodes")
    assert state["last_position"] == "x"


def test_state_write_preserves_the_instance_token(store):
    import json

    store.settings_file.write_text(
        json.dumps({"instance": "kt-token"}), encoding="utf-8"
    )
    store.set_state("somewhere")
    data = json.loads(store.settings_file.read_text(encoding="utf-8"))
    # the launcher's token survives a state write; the state lands too
    assert data["instance"] == "kt-token"
    assert data["current"] == str(store.nodes)
    assert data["forests"][0]["last_position"] == "somewhere"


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


@pytest.mark.skipif(os.name == "nt", reason="WSL UNC translation is a POSIX concern")
def test_resolve_dir_translates_windows_spellings(store):
    unc = "\\\\wsl.localhost\\Ubuntu\\home\\martin\\notes"
    assert store.resolve_dir(unc) == Path("/home/martin/notes")
    assert store.resolve_dir("//wsl.localhost/Ubuntu/home/martin/notes") == Path(
        "/home/martin/notes"
    )
    assert store.resolve_dir("C:\\Users\\Martin\\notes") == Path(
        "/mnt/c/Users/Martin/notes"
    )


@pytest.mark.skipif(os.name == "nt", reason="WSL UNC translation is a POSIX concern")
def test_wsl_unc_entry_is_adopted_when_chosen(store):
    import json

    target = store.settings_file.parent / "wsl-nodes"
    unc = "\\\\wsl.localhost\\Ubuntu\\" + str(target).lstrip("/")
    store.settings_file.write_text(
        json.dumps(
            {
                "current": str(store.nodes),
                "forests": [
                    {"nodes_dir": str(store.nodes), "last_position": None},
                    {"nodes_dir": unc, "last_position": "saved-there"},
                ],
            }
        )
    )
    assert store.set_nodes_dir(unc) == str(target)
    state = store.get_state()
    # the same folder, not a second entry — and its position came along
    assert len(state["forests"]) == 2
    chosen = next(f for f in state["forests"] if f["nodes_dir"] == unc)
    assert chosen["last_position"] == "saved-there"
    assert state["last_position"] == "saved-there"
    # the spelling stays usable on both sides of the WSL boundary
    assert state["nodes_dir"] == unc


@pytest.mark.skipif(os.name == "nt", reason="WSL UNC translation is a POSIX concern")
def test_remove_forest_accepts_the_unc_spelling(store):
    import json

    target = store.settings_file.parent / "wsl-nodes"
    unc = "\\\\wsl.localhost\\Ubuntu\\" + str(target).lstrip("/")
    store.settings_file.write_text(
        json.dumps(
            {
                "current": str(store.nodes),
                "forests": [
                    {"nodes_dir": str(store.nodes), "last_position": None},
                    {"nodes_dir": unc, "last_position": None},
                ],
            }
        )
    )
    store.remove_forest(unc)
    assert [f["nodes_dir"] for f in store.get_state()["forests"]] == [str(store.nodes)]


def test_windows_spelling_of_posix_paths(store, monkeypatch):
    import keeping_track.locations as locations_module

    monkeypatch.setattr(locations_module.sys, "platform", "win32")
    assert store._plain_dir("/mnt/c/Users/Martin/notes") == "C:\\Users\\Martin\\notes"
    assert store._plain_dir("C:\\Users\\Martin\\notes") == "C:\\Users\\Martin\\notes"
    assert store._plain_dir("/home/martin/notes") == (
        "\\\\wsl.localhost\\Ubuntu\\home\\martin\\notes"
    )
    monkeypatch.setenv("KEEPING_TRACK_WSL_DISTRO", "Debian")
    assert store._plain_dir("/home/martin/notes") == (
        "\\\\wsl.localhost\\Debian\\home\\martin\\notes"
    )


@pytest.mark.skipif(os.name == "nt", reason="WSL Explorer fallback is a POSIX concern")
def test_open_dir_uses_explorer_when_xdg_open_is_missing(store, monkeypatch):
    import keeping_track.locations as locations_module

    calls = []
    monkeypatch.setattr(
        locations_module.shutil,
        "which",
        lambda name: "/mnt/c/windows/explorer.exe" if name == "explorer.exe" else None,
    )
    monkeypatch.setattr(locations_module.subprocess, "Popen", lambda cmd: calls.append(cmd))
    windows = str(store.nodes).replace("/", "\\").lstrip("\\")
    unc = "\\\\wsl.localhost\\Ubuntu\\" + windows

    assert store.open_dir(unc) == str(store.nodes)
    assert calls == [["/mnt/c/windows/explorer.exe", unc]]


@pytest.mark.skipif(os.name == "nt", reason="WSL Explorer fallback is a POSIX concern")
def test_open_dir_activates_the_explorer_window(store, monkeypatch):
    import keeping_track.locations as locations_module

    calls = []

    def which(name):
        if name == "explorer.exe":
            return "/mnt/c/windows/explorer.exe"
        if name == "powershell.exe":
            return "/mnt/c/windows/System32/WindowsPowerShell/v1.0/powershell.exe"
        return None

    monkeypatch.setattr(locations_module.shutil, "which", which)
    monkeypatch.setattr(
        locations_module.subprocess, "Popen", lambda cmd, **kw: calls.append((cmd, kw))
    )
    windows = str(store.nodes).replace("/", "\\").lstrip("\\")
    unc = "\\\\wsl.localhost\\Ubuntu\\" + windows

    assert store.open_dir(unc) == str(store.nodes)
    cmd, options = calls[0]
    assert cmd[0].endswith("powershell.exe")
    assert "Start-Process explorer.exe" in cmd[-1]
    assert unc in cmd[-1]
    assert "Shell.Application" in cmd[-1]
    assert "keybd_event" in cmd[-1]
    assert "SetForegroundWindow" in cmd[-1]
    assert "OrdinalIgnoreCase" in cmd[-1]  # no wildcard meanings in the path
    assert "AppActivate" in cmd[-1]
    assert options["cwd"] == "/mnt/c/windows"


@pytest.mark.skipif(os.name == "nt", reason="Windows branch tested with a simulated platform")
def test_open_dir_activates_the_window_on_windows(store, monkeypatch):
    import keeping_track.locations as locations_module

    from pathlib import PureWindowsPath

    calls = []
    monkeypatch.setattr(locations_module.sys, "platform", "win32")
    monkeypatch.setattr(locations_module, "Path", PureWindowsPath)
    monkeypatch.setattr(store, "resolve_dir", lambda dir_str: store.nodes)
    monkeypatch.setattr(
        locations_module.shutil,
        "which",
        lambda name: (
            "C:\\Windows\\explorer.exe"
            if name == "explorer.exe"
            else "C:\\Windows\\System32\\WindowsPowerShell\\v1.0\\powershell.exe"
            if name == "powershell.exe"
            else None
        ),
    )
    monkeypatch.setattr(
        locations_module.subprocess, "Popen", lambda cmd, **kw: calls.append((cmd, kw))
    )

    assert store.open_dir("C:\\Users\\Martin\\notes") == str(store.nodes)
    cmd, options = calls[0]
    assert cmd[0].endswith("powershell.exe")
    assert "C:\\Users\\Martin\\notes" in cmd[-1]
    assert "SetForegroundWindow" in cmd[-1]
    assert "OrdinalIgnoreCase" in cmd[-1]
    assert options["cwd"] == "C:\\Windows"


@pytest.mark.skipif(os.name == "nt", reason="WSL Explorer fallback is a POSIX concern")
def test_open_dir_maps_a_posix_choice_to_explorer(store, monkeypatch):
    import keeping_track.locations as locations_module

    calls = []
    monkeypatch.setattr(
        locations_module.shutil,
        "which",
        lambda name: "/mnt/c/windows/explorer.exe" if name == "explorer.exe" else None,
    )
    monkeypatch.setattr(locations_module.subprocess, "Popen", lambda cmd: calls.append(cmd))

    assert store.open_dir(str(store.nodes)) == str(store.nodes)
    windows = str(store.nodes).replace("/", "\\").lstrip("\\")
    assert calls == [["/mnt/c/windows/explorer.exe", "\\\\wsl.localhost\\Ubuntu\\" + windows]]


def test_invalid_stem_rejected(store):
    with pytest.raises(ValueError):
        store.exists("a/b")
    with pytest.raises(ValueError):
        store.exists("..")


def test_pinned_notes_toggle_pin_order_and_identity(store):
    store.capture(None, "root")
    store.capture("root", "kid")
    store.resolve("root_kid")
    assert store.get_state()["pinned_stems"] == []
    assert store.read_node("root_kid")["pinned"] is False

    assert store.toggle_pin("root_kid") is True
    assert store.read_node("root_kid")["pinned"] is True
    assert [c["name"] for c in store.pinned()] == ["kid"]
    assert store.is_pinned("ROOT_KID") is True  # case-insensitive identity

    assert store.toggle_pin("root_kid") is False
    assert store.pinned() == []


def test_pinned_stems_follow_rename_cascade(store):
    store.capture(None, "root")
    store.capture("root", "kid")
    store.resolve("root_kid")
    store.toggle_pin("root_kid")

    store.rename("root_kid", "child")
    assert store.pinned()[0]["stem"] == "root_child"

    store.rename("root", "Renamed")
    assert store.pinned()[0]["stem"] == "Renamed_child"


def test_pinned_stems_dropped_on_delete(store):
    store.capture(None, "root")
    store.capture("root", "kid")
    store.resolve("root_kid")
    store.toggle_pin("root_kid")
    store.delete("root")
    assert store.pinned() == []
    assert store.get_state()["pinned_stems"] == []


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


# --- forest_payload (the tree view) ---

def test_forest_payload_walks_the_whole_tree(store):
    store.capture(None, "zulu")
    store.capture(None, "alpha")
    store.capture("alpha", "kid", "doing")
    store.capture("alpha_kid", "keep_track")
    store.resolve("alpha_kid")
    store.resolve("alpha_kid_keep__track")

    payload = store.forest_payload()
    assert payload["roots"] == ["alpha", "zulu"]  # home order: alphabetical
    by_stem = {n["stem"]: n for n in payload["nodes"]}
    assert set(by_stem) == {
        "alpha", "zulu", "alpha_kid", "alpha_kid_keep__track",
    }
    assert by_stem["alpha"]["parent"] is None
    assert by_stem["alpha"]["n_children"] == 1
    assert by_stem["alpha_kid"]["parent"] == "alpha"
    assert by_stem["alpha_kid"]["status"] == "doing"
    # the display name unescapes the stem's escape rule
    assert by_stem["alpha_kid_keep__track"]["name"] == "keep_track"
    assert by_stem["alpha_kid_keep__track"]["ghost"] is False


def test_forest_payload_includes_ghosts(store):
    store.capture(None, "root")
    store.capture("root", "unwritten")
    node = next(n for n in store.forest_payload()["nodes"] if n["stem"] == "root_unwritten")
    assert node["ghost"] is True
    assert node["status"] is None
    assert node["n_children"] == 0


def test_forest_payload_carries_the_three_line_hint(store):
    # the map's cards show the same hint as the classic cards: the first
    # three prose lines that are not child declarations — no more
    store.capture(None, "root")
    store.write_raw("root", "first line\n- a child\nsecond line\nthird\nfourth\n")
    store.capture("root", "unwritten")
    store.write_raw("root_blank", "status: todo\n\n- only a dash line\n")
    store.capture("root", "blank", "todo")

    by_stem = {n["stem"]: n for n in store.forest_payload()["nodes"]}
    assert by_stem["root"]["hint"] == "first line\nsecond line\nthird"
    assert by_stem["root_blank"]["hint"] == ""
    assert by_stem["root_unwritten"]["hint"] == ""


def test_forest_payload_hides_archived_by_preference(store):
    store.capture(None, "root")
    store.capture("root", "put away", "archived")
    store.capture("root", "live", "todo")

    # on by default: the archived child is off the map too
    payload = store.forest_payload()
    assert [n["stem"] for n in payload["nodes"]] == ["root", "root_live"]
    root = next(n for n in payload["nodes"] if n["stem"] == "root")
    assert root["n_children"] == 1
    # the header's bulk signals count the hidden child all the same
    assert root["n_archived"] == 1
    assert root["n_done"] == 0

    store.set_preference("hide_archived", False)
    payload = store.forest_payload()
    assert {n["stem"] for n in payload["nodes"]} == {
        "root", "root_live", "root_put away",
    }


def test_forest_payload_counts_done_and_archived_children(store):
    # the map's header offers archive-done / delete-archived for the
    # selected node, so each card carries its direct children's counts
    store.capture(None, "root")
    store.capture("root", "a", "done")
    store.capture("root", "b", "done")
    store.capture("root", "c", "archived")
    store.capture("root", "deep", "todo")

    root = next(n for n in store.forest_payload()["nodes"] if n["stem"] == "root")
    assert root["n_done"] == 2
    assert root["n_archived"] == 1
    # a childless card offers neither action
    child = next(n for n in store.forest_payload()["nodes"] if n["stem"] == "root_deep")
    assert (child["n_done"], child["n_archived"]) == (0, 0)
    # grandchildren are not the node's business: counts are direct only
    store.capture("root_deep", "leaf", "done")
    root = next(n for n in store.forest_payload()["nodes"] if n["stem"] == "root")
    assert root["n_done"] == 2


def test_forest_payload_dedupes_lines_and_skips_orphans(store):
    store.capture(None, "root")
    store.capture("root", "child")
    store.capture("root", "child")  # duplicate dash line, same node
    status, prose = forest.split_content(store.read_raw("root"))
    store.write_raw("root", forest.join_content(status, prose + "- Child\n"))
    # a hand-made file nothing reaches: not a root, not derived from a line
    store.write_raw("nowhere_kid", "orphan\n")

    payload = store.forest_payload()
    assert payload["roots"] == ["root"]
    assert [n["stem"] for n in payload["nodes"]] == ["root", "root_child"]


def test_forest_payload_empty_forest(store):
    assert store.forest_payload() == {"roots": [], "nodes": []}


# --- the tree map's focus slider ---

def test_tree_emphasis_persists_per_forest_and_snaps_to_a_stop(store):
    assert store.get_state()["tree_emphasis"] == 0.5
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
    assert store.get_state()["tree_emphasis"] == 0.5
    # a hand-edited in-between value snaps on read, never reaches the map
    entry["tree_emphasis"] = 0.7
    store._write_state(state)
    assert store.get_state()["tree_emphasis"] == 0.75
