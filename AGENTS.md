# AGENTS.md

## One home per meaning (DRY)

Every meaning gets exactly one home; extend it rather than adding a
second copy. Copies drift: a feature added per copy silently misses the
others — the subtree count that reached every delete confirm except the
node page is the cautionary example. Before writing logic that resembles
existing code, find its home and extend that.

Look-alikes that differ in intent are variation, not duplication, and
stay per-site: each endpoint broadcasts the stems it changed;
post-delete navigation differs per view. Sharing those by force is its
own smell.

Single homes to extend rather than copy:

- `forest.py` — the file contract: `split_content` (missing file → no
  status, empty prose), `valid_name` (the name rule), dash-line surgery.
- `store.py` — the state model: `_current` / `_ensure_entry`, the clash
  auto-rename loop.
- `NodeCard.vue` — the card, roots and subnodes alike.
- `loud()` — failure alerts; `confirmDelete()` — delete confirms.

## One responsibility per file

Source files stay compact: a file that keeps growing is usually several
responsibilities sharing one home, and the cure is to split it by
responsibility — the signal is a second responsibility inside it, not a
line count. App.vue is the live example: navigation, the prose save,
drag & drop, the settings page, and the websocket share one file; each
is a candidate for its own home (a composable, a component), leaving
App.vue as the thin composition layer.
