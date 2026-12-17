# Status: the round trip, the bulk archive-done and delete-archived
# sweeps, and the hide-archived view that filters cards, dots and counts.


def test_set_status_round_trip(store):
    store.capture(None, "note")
    store.write_prose("note", "words\n")
    store.set_status("note", "done")
    assert store.read_raw("note") == "status: done\n\nwords\n"
    store.set_status("note", None)
    assert store.read_raw("note") == "words\n"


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
    # the hover popups' titles survive too: a hidden archived child is
    # still deletable, and its title belongs in the popup
    assert node["archived_names"] == ["archived kid"]
    assert node["done_names"] == []
    # archived grandchildren are gone from the bullets and the counts
    kid = node["children"][0]
    assert kid["statuses"] == ["done"]
    assert kid["n_children"] == 1
    # and home's root cards agree
    root_card = next(r for r in store.roots() if r["stem"] == "root")
    assert root_card["statuses"] == ["todo"]
    assert root_card["n_children"] == 1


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
