# The tree map's payload: the whole forest in one walk, ghosts, hints,
# the archived preference, counts and the empty forest.


from keeping_track import forest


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
    # the hover popups' titles stay preference-blind too
    assert root["archived_names"] == ["put away"]
    assert root["done_names"] == []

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
    assert root["done_names"] == ["a", "b"]
    assert root["archived_names"] == ["c"]
    # a childless card offers neither action
    child = next(n for n in store.forest_payload()["nodes"] if n["stem"] == "root_deep")
    assert (child["n_done"], child["n_archived"]) == (0, 0)
    assert child["done_names"] == []
    assert child["archived_names"] == []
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
