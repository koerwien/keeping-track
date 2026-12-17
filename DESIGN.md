# keeping-track — Design

A **localhost-only, single-user web app** for tracking tasks and projects.
The data is one flat folder of plain-text `.txt` files — **the filesystem
is the database, the prose is the tree, and the app is just a lens over
both.**

> Plan of record, capturing the design brainstorm of 2026-11-25.
> Status: design complete, not yet built.

---

## 1. Principles

1. **The filesystem is the database.** All data is plain-text files in
   one flat `nodes/` folder. If the app vanished tomorrow, everything
   still makes sense on its own — readable with `cat`, editable in any
   tool.
2. **The prose is the tree.** Hierarchy lives in a node's text, not in
   folders: `cat` any file and its outline is right there. Tree changes
   diff as text.
3. **The app is a lens, not a vault.** Nothing important may live only
   in the app. App state (view preferences, last position) is
   disposable — delete it and no truth is lost.
4. **The app writes only in sanctioned ways.** It touches the `status:`
   line; it appends a dash line (capture — on home it also creates the
   root file); it scratches one dash line and deletes a file (delete);
   it saves the prose the user just typed. Nothing else is ever
   rewritten.
5. **Honest minimalism.** No backlog guilt, no artificial states, no
   ceremony. A task you abandon is deleted, not parked in a "someday"
   status — there is no trash.
6. **Structural minimalism.** One optional structured line (`status:`),
   one piece of in-text syntax (the `- ` child lines), one screen at a
   time. Everything else is prose — including any time information you
   care to write down.

## 2. Data model

### 2.1 The forest — one folder, flat files

```text
keeping-track/                      the repo — not part of the data
├── README.md                       repo documentation
├── DESIGN.md                       this file
├── settings.json              disposable app state (gitignored)
└── nodes/                          THE data — the app's entire world
    ├── taxes 2026.txt                             root (no unescaped `_`)
    ├── taxes 2026_collect receipts.txt             child of "taxes 2026"
    ├── taxes 2026_collect receipts_declare deductible X.txt    depth 3
    ├── taxes 2026_keep__track.txt                  child named "keep_track"
    ├── learn-rust.txt                             another root
    └── learn-rust_build a CLI.txt                 child of "learn-rust"
```

- **No folders inside `nodes/`, ever.** All files are siblings; the
  tree lives in content (2.3).
- **A filename stem encodes the full ancestry.** A child named `t` of
  node `X` is the file `X_t.txt`, recursively — the stem *is* the
  flattened path.
- **`_` is the escape character, not a reserved one.** Names may
  contain underscores: a filename doubles each of them
  (`keep_track` → `keep__track`). Parsing a stem: `__` is a literal
  `_`, a single `_` is the path separator. The round trip is
  lossless — `build(parse(stem)) == stem` — and display unescapes,
  so a name always renders exactly as written.
- **Depth = number of *unescaped* underscores; a stem with none is a
  root.** Multiple roots are allowed and expected — `nodes/` holds a
  *forest*, entered through the virtual home view (3.1). There is
  **no root file, no tree-wide index, no special node of any kind**.
- Everything outside `nodes/` is invisible to the app. No ignore
  lists, no exceptions.
- **The app repo holds the app, not the data.** A forest may itself be
  a git repo with its own optional remote: its notes are versioned
  *there*, while `settings.json` stays local. History is a backstop,
  not an undelete — what is deleted stays deleted.

### 2.2 File contract — one optional line

Every node is one `.txt` file, e.g. `taxes 2026_collect receipts.txt`:

```text
status: doing

Free prose, forever. The app parses exactly one thing in here:
lines starting with "- " (2.3). It renders nothing.
```

| Region | Meaning |
|--------|---------|
| `status: <todo / doing / done / archived>` — the first line, **optional** | Present → this file is a task. Absent → a plain note. Setting or removing the line *is* the act of triage. |
| everything after | **Prose** — opaque, except that `- ` lines are parseable syntax anywhere in the file. |

**The status vocabulary is a fixed 4: `todo · doing · done · archived`.**
(Archived joined 2026-11 on request — the put-away state for nodes that
are finished but kept; the card chip rotates through the whole
vocabulary, wrapping. A right-click steps back; from todo it removes
the status line, and archived is never reached backwards.) Nothing else is
structured data: no due dates,
no tags, no priorities, no timestamps. If it matters, it lives in prose
and is found by reading. (The `updated:` bookkeeping line from earlier
drafts was removed outright — ordering now lives in prose position, so
a time stamp had no job left. The app writes a `status:` line with a
blank line after it; removing the status removes both.)

### 2.3 Hierarchy in prose — dash lines

Any line starting with `- ` (leading whitespace ignored) declares a
**child**. The child's name is the rest of the line, trimmed:

```text
Ask the accountant about the deductible before December.

- collect receipts
- declare deductible X
```

- **Dash lines are the single source of truth for the tree.** They
  say which children exist, **in prose line order** — reordering
  children is moving lines of text.
- **The child's filename is derived from the reference:**
  `<parent stem>_<trimmed name>.txt`, recursively. It is unique by
  construction, since the stem carries the whole ancestry.
- **`_` is the escape character.** A name may contain underscores:
  the app doubles them in the filename and unescapes for display, so
  `keep_track` lives in `…_keep__track.txt` and renders as
  `keep_track` everywhere. No title is ever rejected. (A hand-made
  file whose `__` meant it literally reads as escaped — the usual
  cost of any escaping scheme. A bare `- ` names nothing.)
- **Opening a child resolves by name:** the derived file exists → it
  opens; it doesn't → it is created empty, with no status (the
  segmented control decides later). One rule,
  three consequences: **ghost children** (a not-yet-materialized dash
  line renders as unwritten), **outline-first authoring** (sketch an
  outline of dash lines, click children into existence as you go), and
  **orphan adoption** (writing a matching dash line under the right
  parent re-adopts an existing hidden file — never overwrites it).
- Two identical dash lines resolve to the same child.
- The trade-off, accepted: *any* `- ` line is structural. A stray
  `- milk` in prose is a child reference. There is no second syntax
  to hide behind.

### 2.4 The two mirrors — lines define, filenames locate

| Mirror | Role |
|---|---|
| **Dash lines** in parents' texts | the *living index*: which children exist, in what order. Authoritative for navigation. |
| **Filename stems** | the *archive of lineage*: where a file sits, how deep. The surface for `ls`, grep, editors, `open`. |

The app keeps the mirrors consistent through capture and delete
(principle 4). The escape rule (2.1) keeps the filename mirror
lossless: a stem never loses information about the names that built
it. When the mirrors disagree — a hand `mv` in the terminal, an
edited dash line — **dash lines win**: navigation shows exactly what
the parents' texts declare. A file the tree no longer reaches is an
**orphan**: it only arises from edits made outside the app (which the
app follows, never performs). Home shows an orphan count and a 🧹
sweep, so the clutter never stays invisible or permanent.

### 2.5 Zero filesystem invariants

There is **no guaranteed file, no indispensable line, nothing to
bootstrap or protect.** `nodes/` may be empty, may hold a dozen roots,
may contain only orphans — the app starts anyway and renders
home. The only consistency requirements are the ones the app itself
creates through capture and delete. There is no repair mechanism —
even a forest with git history keeps deletes permanent in the app.
That is
what killing `index.txt` (the guaranteed root) and `updated:` (the
bookkeeping line) bought.

### 2.6 Ordering

- **Siblings:** authored line order — the dash lines' position in the
  parent's prose. This replaced the earlier "sort by time" idea:
  with structure in prose, the author *is* the order.
- **Roots on the home view:** alphabetical — a stable order, on
  purpose. The earlier "mtime, newest first" reading of "which trees
  are alive" broke down once every status edit and prose save touched
  the files: cards reordered under the cursor. View-level, never
  written back.

## 3. Interface — one node at a time

There is **no tree sidebar.** The working flow is the **home view** (the
roots) and **one node page**: you navigate by descending (child links)
and ascending (breadcrumb, `↑ up`, `⌂ home`), never by keeping a
structure view on screen. The one deliberate exception is the **optional
tree view** (§3.5) — a full-forest map you switch to and away from,
never a pane beside the work.

### 3.1 Home — a view, not a file

```text
┌──────────────────────────────────────────────────────┐
│ keeping-track                                         │
│                                                       │
│   ▸ learn-rust                (doing)                  │
│   ▸ taxes 2026                (todo)                   │
│                                                       │
│   [ + new …                             ] ⏎            │
└──────────────────────────────────────────────────────┘
```

- Home is **virtual** — a query, not a file. It cannot be deleted or
  lost; an empty forest shows an empty home with just the capture box.
- **Capture on home creates a root:** an empty `<title>.txt` — a new
  top-level hierarchy, or just a stray note if that's what you want.
  New roots start with no status: the segmented control decides later.
- **First screen:** the last position recorded in `settings.json`,
  falling back to home in the mode last chosen — classic cards, or the
  tree map (§3.5) — and if that file no longer exists, also home.
  `↑ up` from any root leads here.
- **Pinned cards show their path only when titles collide:** two pinned
  notes can share a title from different subtrees, and the card shows
  only the title. While every pinned title is unique the cards stay as
  they are; where twins exist each shows a quiet suffix (` · parent`,
  growing to ` · grandparent / parent` when even the parents collide —
  sibling names are unique, so a chain always separates them). The full
  path is on hover for any card below a root. The path names ride the
  card payload (`path`, from `forest.parse` — the stem encodes them),
  the suffix policy is pure and tested (`pinnedSuffix.js`), and the
  suffix renders quieter than the title.

### 3.2 The node page

```text
┌──────────────────────────────────────────────────────────────┐
│ [ ⌂ home ] [ ↑ up ]  taxes 2026 / collect receipts  [ ✕ del ] │
│ status:  [ todo · doing · done · archived · — ]                │
│──────────────────────────────────────────────────────────────│
│ Ask the accountant about the deductible before December.      │
│                                                               │
│ - call accountant on tuesday                                  │
│ - declare deductible X                                        │
│──────────────────────────────────────────────────────────────│
│ subnodes                                                      │
│   ▸ call accountant on tuesday          (todo)                │
│   ▸ declare deductible X                  (done)                │
│   ▸ an unwritten ghost              (unwritten)                │
│                                                               │
│   [ + capture …                        ] ⏎            │
└──────────────────────────────────────────────────────────────┘
```

- **Breadcrumb:** the stem's segments, each a link to that ancestor.
  Every breadcrumb crowns at its own root — the forest in one line.
  **`⌂ home`** opens the home view; **`↑ up`** opens the parent
  (everything before the last `_`), and from a root, home.
- **Prose** is a plain textarea holding the raw text (the `status:`
  line is owned by the segmented control, not the textarea). No
  rendering, ever. Editing a dash line's text renames the child —
  the file and its descendants' filenames follow (sequence-aligned:
  inserted lines stay ghosts, a deleted line deletes its subtree
  behind the same confirm, as before). A name already taken
  auto-renames (`x, x 2, …`) like a move, and the saved line follows,
  so an in-app save never strands a file.
  Hand edits in an external editor are only *followed*, so there
  they still orphan + ghost — home sweeps those. A small **↗** in the
  prose's upper-right corner opens the tree map at this node — the
  mirror of the tree box's ↗ to the node page.
- **Subnodes** are rendered from the dash lines, in line order, each
  showing the status read from its file. Children without a status
  show no marker; ghosts render as unwritten. The unwritten chip is a
  **button**: it writes the ghost's empty file with `status: todo` in
  place — the same `resolve` that opening a ghost performs, asked for a
  task, and the parent's prose untouched (its dash line was already
  there, so no second one appears). Nothing navigates or opens; the
  chip's hover previews the todo pill it becomes. Text and links
  duplicate the dash lines in V1 — the simplest honest rendering.
- **Quick capture** (the two-part act): append `- <title>` to this
  node's text (end of file) — an unwritten child, exactly like a
  hand-typed dash line (it materializes empty when opened). Capture
  on home creates an empty root file directly. The child capture keys
  are back: ⏎ leaves the child unwritten, ⇧⏎ materializes it as todo.
- **Status control:** `todo / doing / done / archived` plus `—` —
  unset, which removes the line and de-taskifies the file. The card
  chip rotates through all four, wrapping to todo; a right-click steps
  back (`archived → done → doing → todo`, and `todo` removes the status
  line). The
  status row also has **archive done** (right-aligned, only when a
  direct child is done): every done child becomes archived in one click
  — direct children only, no cascade down the tree. To its right,
  **delete archived** (only when a direct child is archived) deletes
  them all, each with its subtree, behind one confirm. Both buttons
  show a hover popup listing the titles they would act on.

### 3.3 Delete — the clean two-file delete

`✕ del` (one confirm dialog) removes the **whole subtree**:

1. the node's file and every materialized descendant's file are
   removed;
2. its dash line is scratched from the parent's text.

Consequences, accepted:

- **No hidden leftovers.** Deleting a node takes its subnodes with it
  — the confirm says so. Files are exactly what the tree
  materializes; nothing accumulates in the dark.
- Deleting a **ghost** is just the scratch (there is no file).
  Deleting a **root** (from home) is just its subtree (there is no
  parent line).
- **Removing a dash line in the textarea asks the same confirm**
  before the save lands, then deletes that node's whole subtree —
  the lines are the truth, and the UI gates the destructive part.
  A **ghost's** line is just the scratch (there is no file), so it
  vanishes without a confirm. Cancelling puts the lines back.
- The ✕ at the end of each subnode row deletes that child directly —
  same subtree delete, same confirm, without opening it. The parent
  is the node you're on, so pending prose edits save first.
- Edits made **outside the app** are only followed, so they can
  strand files; home shows an orphan count and a 🧹 sweep for those.
- No trash, no undelete: even with git history, a delete is permanent
  in the app. History is a manual backstop, not an undo button.

### 3.4 Merge — dissolve into the parent

`⤓ merge` (one confirm dialog) dissolves the current node into its
parent — the inverse of capture:

1. the node's prose — dash lines and all, so its subnodes re-parent to
   the grandparent — takes the place of the node's own dash line in
   the parent's prose (an empty note just scratches the line);
2. its file is deleted;
3. its materialized subnodes cascade-rename to the new lineage, name
   clashes auto-renaming (`x, x 2, …`) like a move.

Consequences, accepted:

- **The status is dropped.** The parent has one status of its own;
  merging two chips into one has no honest answer. The confirm says so
  when the node carries one.
- **The name is freed.** The node's own dash line is scratched first,
  so a subnode named like the node itself can take the stem over.
- A **root** cannot merge (there is no parent); the button only shows
  under a parent.

### 3.5 The tree view — an optional whole-forest lens

```text
┌──────────────────────────────────────────────────────────────┐
│ keeping-track                 [ classic | tree ]  ⚙          │
│──────────────────────────────────────────────────────────────│
│      ○──────○            ○──────○                            │
│     /        \          /                                    │
│ ┌──○────────┐   ○───────○                                    │
│ │ the open  │    a card: name, chip                              │
│ │ box: prose│                                                │
│ │ chip · ↗  │                                                │
│ └───────────┘                                                │
│     one box at a time — pan, zoom, click to open             │
└──────────────────────────────────────────────────────────────┘
```

A second way to see the same forest — a **separate screen**, reached by
the **classic | tree** switch in the home header and by the **↗** in a
node page's prose corner. It is never a sidebar and never replaces the
one-node flow.

- **The mode is a preference.** `tree_view` (default off) rides the
  existing per-forest mechanism (`PREFERENCE_DEFAULTS`,
  `PUT /api/preferences/tree_view`). `last_position` picks the node,
  `tree_view` picks the view: a recorded node reopens classic on one
  side and expanded-in-tree on the other; nothing recorded reopens
  classic home or the bare tree.
- **The data is read-only and whole.** `GET /api/forest` returns
  `{roots, nodes[]}` in one light call — `stem`, `name`, `parent`,
  `status`, `ghost`, `hint`, `n_children`, `pinned` — built by the same truth path as home
  and the node page (`roots()`, dash lines, ghost resolution,
  `hide_archived`). Orphans are absent: the map shows the forest the
  dash lines declare.
- **The map** is force-directed (`d3-force` — the only new
  dependency): nodes are HTML cards, edges are SVG, both under one
  camera. Seeding is deterministic from the stem, positions are keyed by
  stem and survive watcher refreshes, and the first build settles before
  paint. A depth-targeted vertical band keeps parents above their
  children while x stays free, stiff links keep a dragged card's kin
  travelling with it, and a moderate cross-tree repulsion keeps
  one root's subtree from mingling with another's. Pinned notes take the
  home pinned section's warm wash, with a yellow ★ in the lower-right
  corner (not while expanded). Background drag pans;
  the wheel (or trackpad pinch) zooms at the cursor; fit / focus selected /
  + / − / 1:1 are the controls. **A card reads like a classic card**: its
  name, the hint — three lines, exactly the classic cards' excerpt, with the full
  text as the card's title — and the chip. The card is content-sized: a
  190px width and a 48px floor, and the browser grows it to hold the
  name, hint and chip, so the chip never spills past the border and a
  short note leaves no dead space at the bottom; the fit measures the
  rendered heights. **The map recedes from the selected node** by tree
  hops — the node, its parent and children stay full, distance 2+ shrinks
  and fades to a floor, and each edge fades with its farther end — and a
  header slider with five stops (off, quarters, full, each marked by a
  tick and defaulting to the middle) scales that, saved per forest; it is
  painted only, so positions never move. **A plain card drag places; Ctrl/⌘-drag re-parents**
  — plain dragging moves the card, and by default it rejoins the forces
  on release, with the `pin_dragged_nodes` preference keeping it where
  it was dropped, saving the spot per forest (`pinned_positions`); saved
  spots return while the preference is on, off-preference drags leave
  them untouched. Holding Ctrl (⌘ on macOS) switches to
  re-parent mode: the cursor changes, valid target cards light up green
  (blocked ones red), and releasing over one moves the node under it —
  any level, with the same dash-line rewrite, file cascade and clash
  auto-rename as classic moves. A drag near the map edge pans the camera
  so distant targets are reachable. Re-parenting is therefore still a
  deliberate act, not a slip of the mouse.
- **Expanding is opening.** Selection is separate from expansion: a
  first click selects (a visible ring); a click on the selected node or
  a double-click opens it. Opening fetches the node and shows its prose
  textarea in the card, with the status chip and **↗** (the node page,
  where merge, rename, delete-archived and the rest live). One box at a
  time; selecting another node collapses the open one; a non-drag
  background click clears selection, collapses and flushes; Escape
  collapses; typing never resizes the box or reheats the layout under
  the cursor. Its selected or expanded node itself takes the level blue
  (under the accent ring), its immediate parent and children are washed
  red and green, and its siblings blue, so the relation reads at a
  glance. **Arrows walk the forest** (↑ parent, ↓ most x-aligned child, ← / →
  cyclic siblings ordered by horizontal position), and the camera follows only when the walk leaves the
  screen: a wholly off-screen target glides to the middle, a clipped one
  is nudged clear, a visible one moves nothing, and the zoom is never
  touched. **S / Shift+S** act on the selected child's status chip like
  a left / right click; empty status becomes todo with **S**, and
  Shift+S on `todo` removes the status line. **A** toggles the per-forest hide-archived setting. **Tab walks the stars** — the selection rotates through the
  pinned notes in map order, backwards with Shift+Tab, always landing
  collapsed; with no stars it stays native. The same reveal rule follows
  a star jump. **Space checks the camera before acting** — if kin is
  already fitted (within a small pixel and zoom slop), it fits the whole
  forest; otherwise it fits kin (selected + parent + children +
  siblings). With no selection it only ever fits, and the lower-right
  target button performs the same kin-fit.
- **No new write paths.** The chip is the existing status `PATCH`, the
  editor the existing prose save, **+ child** the existing `POST
  /api/capture`, **✕** the existing `DELETE /api/node/{stem}` with the
  shared `confirmDelete`, Ctrl/⌘-drag the existing **move** endpoint,
  the payload a read; clicking a ghost
  materializes it through the existing `resolve`, as opening a ghost does
  everywhere — and so does its **unwritten chip**, the same call asked
  for a todo (principle 4 holds). The header's **archive done** /
  **delete archived** are the node page's own endpoints, aimed at the
  selected node, sharing one implementation (`bulkStatus.js`) with the
  classic status row.
- **Nothing else moves.** Pinned notes, the orphan count and sweep, and
  the settings page stay on classic home; the map carries no counts.
  **+ child** adds a child in tree view; it does not re-parent.
  Switching classic ↔ tree keeps the layout and camera for the
  session; the open box and camera are flushed per forest into the
  entry's `state` object at a sync and when the tab goes away, so a
  restart reopens where the last one left off.
- **Not in the map:** multiple open boxes, search,
  filtering, a minimap.

## 4. Stack

```text
┌─────────────────── one process, localhost ─────────────────────┐
│  FastAPI (uvicorn)                                             │
│   ├── REST:                                                   │
│   │     GET    /api/home         → the roots                   │
│   │     GET    /api/forest       → the whole map (tree view)   │
│   │     GET    /api/node/<stem>  → status, prose, children     │
│   │     PUT    /api/node/<stem>  ← prose save                  │
│   │     PATCH  status · POST capture · DELETE = two-file delete│
│   ├── WebSocket: pushes changes → the SPA re-syncs in place    │
│   └── serves the built Vue bundle (dist/) — no second server  │
│                                                                │
│  watchfiles (watches nodes/) → external edits become events;  │
│  the SPA re-renders. One author, one machine: last write wins. │
└────────────────────────────────────────────────────────────────┘
          ▲ HTTP + WS
   Vue 3 + Vite — the single page: home, one node page, the map
```

- **Backend:** Python, FastAPI, uvicorn, `watchfiles` — one ecosystem.
- **Frontend:** Vue 3 + Vite, no heavy state management — the files
  are the state.
- **Dev mode:** `vite dev` proxying `/api` to FastAPI.
  **"Production":** one `uvicorn` process serving the built bundle.
  No auth, no HTTPS, no deployment.
- **App state:** `settings.json` at the repo root (outside `nodes/`,
  gitignored): a **forests list** — every nodes folder ever chosen,
  each entry carrying its own last position, its **view
  preferences** (hide archived, capture as todo, verbose merges, child
  panel always open, the home mode classic|tree, whether dragged map
  cards stay pinned), a local
  **`starred_stems`** jump list (orthogonal to `status`, remapped on
  rename/move/cascade, dropped on delete), its tree map's focus strength
  and texture, a **`state`** object (whether the map's box was open and
  its camera), and its optional git `remote`
  — plus which one is current, and the `kt` launcher's instance token.
  Switching back to a forest restores its position; a
  fresh forest starts without one. With hide-archived on, archived
  children are filtered at the source (`read_node` and `roots()`), so
  bullets, cards, and counts agree everywhere; the delete-archived
  path reads statuses directly and still reaches them. With
  capture-as-todo on, the capture keys swap: ⏎ creates a todo child,
  ⇧⏎ an unwritten one. With child-panel-always-open on, the subnode
  panel is pinned open on node pages and ↑ navigates instead of
  collapsing it.
  Disposable by principle 3, per-machine by being gitignored — "where
  you left off" stays local. A forest's remote URL is local too; the
  forest's own git repo holds only the notes and its `.gitattributes`.
  Pinned notes are local view state, not note content.
- **Testing:** pytest against a temporary `nodes/` folder — the
  contract, name derivation, ghost resolution, capture and the
  two-file delete are pure filesystem logic, trivially testable.
  Frontend tests optional in V1.

### 4.1 The complete write list

For honesty's sake (principle 4), the app writes files **only ever**
in these ways:

1. set or remove the `status:` line (segmented control) — the
   **archive done** button is way 1 in bulk: every *direct* done child
   becomes archived, no cascade;
2. capture: append one `- ` line at the end of the parent — the child
   stays unwritten unless asked for a task (⇧⏎, or the capture-as-todo
   preference) and then materializes with `status: todo` (on home,
   capture also creates the root file); the **unwritten chip** writes
   the ghost's own empty file as a todo instead — the same `resolve`
   that opening a ghost performs, given a status — leaving the parent's
   prose exactly as it was;
3. delete: remove the node's whole subtree of files + scratch its
   dash line — the **delete archived** button is way 3 in bulk: every
   direct archived child is deleted, each with its subtree (confirmed
   in the UI first);
4. save the prose block exactly as the user typed it in the
   textarea — following dash-line edits: a changed line renames the
   child (files cascade), an inserted line stays a ghost unless the
   capture-as-todo preference is on and then materializes with
   `status: todo`, a deleted line deletes its subtree (confirmed in
   the UI first);
5. move: re-parent a node — the dash lines are rewritten, the file
   cascade renames (⤒ root, drag & drop);
6. merge: dissolve a node into its parent — the prose block joins the
   parent, the file is deleted, the subnodes cascade-rename (§3.4);
7. git sync (§4.2): stage the forest's `.txt` notes and `.gitattributes`,
   make **one** commit for the batch, rebase on the remote, and push —
   only when the user presses *sync now*. Git's own metadata and the
   local `settings.json` are the only other writes.

Everything else — arbitrary external edits and repairs — is terminal
work that the app only *follows* (via the watcher), never performs.

### 4.2 Git sync

A forest may have a remote, configured in settings, or none at all.
**⇅ sync now** is the explicit route: it first flushes pending prose,
stages only `*.txt` and `.gitattributes`, and makes one commit for the
whole batch (`notes: update …`) — a fresh repo's first commit is just
`notes: repo setup`. Then it rebases local commits on the remote and
pushes. With the per-forest `auto_sync` toggle on, the same sync also
runs quietly after an editing burst settles, after the last browser tab
closes, and on shutdown — silent on failure, never guessing through a
conflict. No per-keystroke commits, no position-only commits:
`last_position` stays in the local `settings.json`. Remote changes are
also pulled once on startup, but a dirty forest is skipped until the
user syncs. A read-only `fetch` runs in the background every few
minutes — it only refreshes the remote-tracking refs, so settings can
report how far behind the forest is; it never pulls, commits, or pushes.
A conflict aborts the rebase, keeps the local commit, and reports the
problem loudly — resolution is a terminal job, never a guess by the app.
`.gitattributes` pins `*.txt` to LF so Windows checkouts do not
manufacture diffs.

## 5. Non-goals (V1, deliberately absent)

- No tree sidebar and no persistent structure view — the working flow
  stays home + one node at a time. The **optional tree map** (§3.5) is
  the one exception: a screen you switch to, never a pane.
- No cross-tree queries ("all `doing`"), no fuzzy jump palette.
- No due dates, tags, priorities, reminders, recurrence.
- No `dropped` status, no trash, no undelete — a delete is permanent,
  even with git history.
- No Markdown rendering or preview. `.txt` means: write whatever,
  the app renders nothing.
- No folders, no nesting, no timestamps *in* files (mtime is read
  for home order, never written). No multi-user, auth, or mobile.
  **Sync is explicit, with optional quiet autosync:** the user can
  always sync manually; when `auto_sync` is on, settle/close/shutdown
  syncs run the same operation quietly. A background *fetch* only
  refreshes the behind count; no conflict guessing.

## 6. Deferred ideas (not rejected)

- **Decay / recommit views** — "everything untouched for 30 days
  asks: still want this?" Needs a time source; with `updated:` dead,
  that would be git history or mtime — a design question for that
  day.
- **Cross-tree status views** and a **fuzzy jump palette**, once the
  forest outgrows the one-page flow.
- **Committed last-position**, so a second machine resumes where this
  one stopped.

## 7. Open questions

None blocking V1. Defaults baked in while writing, all cheaply
reversible:

- **Home order:** alphabetical (stable — edits must not reorder the
  view; mtime was tried and discarded).
- **Ghost resolution:** clicking a child opens the file or creates
  it — the one rule that gives ghosts, materialization, and orphan
  adoption.
- **Leading whitespace before `- ` is ignored** — indentation is
  cosmetic; a pasted outline flattens into this node's children.
- **Capture key:** `⏎` adds a root (home, an empty file) or a child
  (a node page, only the unwritten dash line — it materializes empty
  when opened). No shift-variant: capture has one behavior.
- **One confirm** on `✕ del`; none anywhere else.
