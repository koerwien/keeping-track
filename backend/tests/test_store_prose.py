# Saving a node's prose: the status header survives, dash-line edits are
# renames, new lines are ghosts (or todos), removals take the subtree,
# and a reorder changes nothing.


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


def test_write_prose_preserves_status(store):
    store.capture(None, "task")
    store.set_status("task", "doing")
    store.write_prose("task", "hello\n")
    node = store.read_node("task")
    assert node["status"] == "doing"
    assert node["prose"] == "hello\n"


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
