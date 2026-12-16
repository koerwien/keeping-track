# The name rule: what a name may contain, its length, case-insensitive
# identity, the Windows-illegal encoding and WSL's directory-listing
# spelling.


import pytest
from keeping_track import forest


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


def test_windows_illegal_characters_stay_one_node(store):
    parent, _ = store.capture(None, "Fokus")
    child, _ = store.capture(parent, "Perhaps a tree view of nodes?")
    store.resolve(child)

    stem = forest.build(["Fokus", "Perhaps a tree view of nodes?"])
    assert child == stem
    assert (store.nodes / f"{stem}.txt").exists()
    assert store.read_node(child)["name"] == "Perhaps a tree view of nodes?"
    assert store.orphans() == []


def test_path_separators_stay_one_node(store):
    # a name with a slash is one node: the filename stores the private-use
    # spelling, and what the user typed is what the app shows
    parent, _ = store.capture(None, "Fokus")
    child, _ = store.capture(parent, "work/notes")
    store.resolve(child)

    stem = forest.build(["Fokus", "work/notes"])
    assert child == stem
    assert (store.nodes / f"{stem}.txt").exists()
    assert store.read_node(child)["name"] == "work/notes"
    assert store.orphans() == []

    # a rename into a slashed spelling works the same way
    renamed = store.rename(child, "work/notes 2")
    assert forest.build(["Fokus", "work/notes 2"]) == renamed
    assert store.read_node(renamed)["name"] == "work/notes 2"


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


def test_invalid_stem_rejected(store):
    with pytest.raises(ValueError):
        store.exists("..")
    # a slashed spelling is a legal stem now: the file just doesn't exist
    assert store.exists("a/b") is False
