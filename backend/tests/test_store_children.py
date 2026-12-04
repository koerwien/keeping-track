# What a node says about its children: hints, dash-line counts, the dots,
# the archived peek and the save plan's diff.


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
