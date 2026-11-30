import pytest

from keeping_track import forest


# --- stems: the lossless round trip (DESIGN.md §2.1) ---

@pytest.mark.parametrize("stem", [
    "taxes 2026",
    "taxes 2026_collect receipts",
    "taxes 2026_collect receipts_declare deductible X",
    "keep_track",
    "a__b",
    "a___b",
    "a____b",
    "a_",
    "x",
    "menu\uf03a x\uf03f",
])
def test_stem_round_trip(stem):
    assert forest.build(forest.parse(stem)) == stem


@pytest.mark.parametrize("path, stem", [
    (["taxes 2026"], "taxes 2026"),
    (["taxes 2026", "keep_track"], "taxes 2026_keep__track"),
    (["a_", "b"], "a___b"),
    (["a__b"], "a____b"),
])
def test_build_and_parse(path, stem):
    assert forest.build(path) == stem
    assert forest.parse(stem) == path


@pytest.mark.parametrize("stem", ["taxes 2026", "keep__track", "taxes__2026"])
def test_roots(stem):
    assert forest.is_root(stem)


@pytest.mark.parametrize(
    "stem", ["taxes 2026_collect receipts", "a_b_c", "a_", "keep_track"]
)
def test_non_roots(stem):
    assert not forest.is_root(stem)


def test_parent_child_name():
    assert forest.parent_stem("taxes 2026") is None
    assert forest.parent_stem("taxes 2026_collect receipts") == "taxes 2026"
    assert forest.child_stem(None, "welcome") == "welcome"
    assert forest.child_stem("taxes 2026", "keep_track") == "taxes 2026_keep__track"
    assert forest.own_name("taxes 2026_keep__track") == "keep_track"
    assert forest.child_stem("docs", "faq?") == "docs_faq\uf03f"


def test_windows_illegal_characters_round_trip():
    path = ["Top right menu: expand to the left", "Perhaps a tree view of nodes?"]
    stem = forest.build(path)
    assert stem == (
        "Top right menu\uf03a expand to the left"
        "_Perhaps a tree view of nodes\uf03f"
    )
    assert forest.parse(stem) == path
    assert forest.build(forest.parse(stem)) == stem


@pytest.mark.parametrize("listed, canonical", [
    ("menu: x?", "menu\uf03a x\uf03f"),
    ("menu\uf03a x\uf03f", "menu\uf03a x\uf03f"),
    ("keep_track", "keep_track"),
])
def test_canonical_stem(listed, canonical):
    assert forest.canonical_stem(listed) == canonical


def test_nfc_normalization_is_one_name():
    assert forest.build(["cafe\u0301"]) == "café"
    assert forest.parse("cafe\u0301") == ["café"]
    assert forest.identity("CAFÉ") == forest.identity("cafe\u0301")


def test_identity_ignores_case():
    assert forest.identity("Foo") == forest.identity("foo")
    assert forest.identity("Root_Foo") == forest.identity("root_foo")


def test_dash_line_helpers_match_ignoring_case():
    prose = "- Alpha\n- beta\n"
    assert forest.scratch_dash_line(prose, "ALPHA") == "- beta\n"
    assert forest.replace_dash_line(prose, "BETA", "gamma") == "- Alpha\n- gamma\n"


@pytest.mark.parametrize("name", ["keep track", "a_b", "a__b", "x", "nodes?", "menu: x"])
def test_valid_names(name):
    assert forest.valid_name(name)


@pytest.mark.parametrize(
    "name", ["", "a/b", "a\\b", "/", "\\", "a\0b", "a\tb", "a\x1fb", "a\x7fb"]
)
def test_invalid_names(name):
    assert not forest.valid_name(name)


# --- the file contract: one optional line ---

@pytest.mark.parametrize("word", ["todo", "doing", "done", "archived"])
def test_vocabulary_recognized(word):
    text = f"status: {word}\n\nbody\n"
    status, prose = forest.split_content(text)
    assert status == word
    assert forest.join_content(status, prose) == text


def test_contract_with_status():
    text = "status: todo\n\nline one\nline two\n"
    status, prose = forest.split_content(text)
    assert status == "todo"
    assert prose == "line one\nline two\n"
    assert forest.join_content(status, prose) == text


def test_contract_without_status():
    text = "just prose\n"
    assert forest.split_content(text) == (None, text)
    assert forest.join_content(None, text) == text


def test_unknown_status_word_is_prose():
    text = "status: later\n\nbody\n"
    assert forest.split_content(text) == (None, text)


def test_empty_file():
    assert forest.split_content("") == (None, "")


def test_missing_file():
    assert forest.split_content(None) == (None, "")


# --- hierarchy in prose: dash lines ---

def test_child_names_order_and_indentation():
    prose = "intro\n\n- alpha\n  - beta\n-  spaced  \ntext - not-a-ref\n-glu\n-\n"
    assert forest.child_names(prose) == ["alpha", "beta", "spaced"]


def test_duplicate_dash_lines_resolve_alike():
    assert forest.child_names("- a\n- b\n- a\n") == ["a", "b", "a"]


def test_scratch_removes_first_match_only():
    prose = "- a\nprose\n- b\n- a\n"
    assert forest.scratch_dash_line(prose, "a") == "prose\n- b\n- a\n"


def test_scratch_leaves_other_lines():
    prose = "- keep me\n- drop me\nmore\n"
    assert forest.scratch_dash_line(prose, "drop me") == "- keep me\nmore\n"


def test_replace_dash_line_in_place():
    prose = "- a\n  - b\n- c\n"
    assert forest.replace_dash_line(prose, "b", "renamed") == "- a\n  - renamed\n- c\n"


def test_replace_dash_line_all_matches():
    assert forest.replace_dash_line("- a\n- a\n", "a", "b") == "- b\n- b\n"
