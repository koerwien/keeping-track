# Renaming a node: the filename cascade, the parent's dash line, escaped
# names, prefix false positives, clashes that auto-suffix and the no-op.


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
