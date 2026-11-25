# Session log

A dated diary of working sessions: what was done, and why where it
matters. The plan of record stays in `DESIGN.md`; this records how we
got there.

## 2026-11-25

**1. Silent cascade renames** (`192feb6`)
Editing a dash line's name triggered the deletion alert, because the
client's set-difference couldn't tell "renamed" from "deleted + added".
The diff planning moved server-side (`diff_dash_lines` + a read-only
`preview-diff` endpoint) — one source of truth, the JS never guesses the
semantics. Only genuine deletions confirm first now.

**2. Orphans made visible** (`0c78c44`)
The sweep button showed only a count; home now lists the exact stranded
stems underneath, so you can see what's there before deciding.

**3. The card UI, iterated** (`48e4232` → `031a779` → `89581d5` → `b882e39`)
The full-width child lines became compact boxes that wrap several per
row and stretch to the textarea's full width; ✕ pinned in the corner,
status chip pinned to the bottom edge (so chips align across a row),
and a subtle content hint of up to three non-dash prose lines. Driven
by layout feedback, step by step.

**4. Chip rotation** (`931c601`, `84fa071`)
Clicking a status chip rotates todo → doing → done → todo — optimistic
locally, persisted via the existing `PATCH`, reconciled by the push. No
need to open a node just to flip its status.

**5. Ghost semantics settled** (`bdaf025`, `a02894b`)
Opening an unwritten child materializes it **as todo** (opening it is
choosing to work on it); capturing a child only appends the dash line —
exactly like a hand-typed one, no file until opened. Capture and manual
typing are now the same act.

**6. One capture behavior** (`6a53694`, `e662bf2`)
With ghost-only capture, the status keys were meaningless — `⇧⏎`
dropped, and new roots are created **empty** (the segmented control
decides later). The `status` field came off the capture API entirely.

**7. Home shares the card design** (`04678f0`)
Root cards use the same wrap layout, corner ✕ (with the same subtree
confirm), hint, and chip as child cards.

**8. Stable order** (`3c01ca0`)
The mtime sort made every status edit and save reorder the cards under
the cursor — roots now sort alphabetically. Stability beat the
"recently alive" signal.

**9. Honest delete warnings** (`a032de1`)
The ✕ confirm reports the blast radius ("Its subtree holds 4 more
nodes — they go too"), and the prose-removal confirm sums the total —
from a read-only `subtree_size` that is the exact twin of the delete
count, so the warning can never lie.

**Throughout:** every step committed and tested (70 → 76 passing),
server restarts always killed only the `:8000` listener, and `nodes/`
stayed the raw truth to verify behavior against.

**Open offers:** scrubbing the old committed `nodes/*` files from git
history, pushing to GitLab, or watcher-based diffing of external editor
edits.
