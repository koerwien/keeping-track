# AGENTS.md

## Kill only what you started

Record the PID when you launch a process — server, browser, harness
helper — and when done kill **that PID**. Never `pkill -f <pattern>`,
`killall`, or `lsof -ti :PORT | xargs kill`. `lsof -ti :PORT` lists
**clients** too: a browser tab showing the app holds an established
connection to the server's port, so that pipe kills the user's browser —
that is exactly what took the user's Firefox down twice. Name the
listener explicitly (`lsof -ti :PORT -sTCP:LISTEN`), confirm with
`ps -p <pid> -o command=` that it is the exact process launched in this
session, and only then kill that one PID. If a port is already in use at
launch, stop and ask — never free it by killing its owner.

## Backend changes restart the server

Every backend change restarts the local server before the change counts
as done. The SPA is served from disk, so the UI shows new features
immediately — but the routes only change on restart, so a failing new
endpoint (an "unknown preference" 404, say) is the stale process, not
the code. That "from disk" is the Vite dev server: the backend at 8321
serves the built `frontend/dist`, so verifying a frontend change there
needs `npm run build` from `frontend/` first — a UI change that seems
absent is the stale bundle, not the code. From `backend/`: name the listener
(`lsof -ti :8321 -sTCP:LISTEN`), confirm it is the keeping_track server
(`ps -p <pid> -o command=`), kill that one PID, then start it detached —
`nohup .venv/bin/python -m keeping_track &` — so it survives this
session, and verify `/api` answers before reporting the work done.

## Plan code quality with the feature

Whenever a larger implementation step is planned, the plan includes its
quality shape, not just the feature: which existing single home each
piece extends instead of copying, how big each touched file will get and
whether a second responsibility is entering it, and what one purpose a
new file has. State that in the plan before coding — a 1700-line file or
a second copy discovered afterwards is the failure this prevents. The two
sections below are the rules; this is when to apply them.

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
- `store.py` — the forest's files: the clash auto-rename loop.
- `state.py` (`ForestState`) — the state model: `_current` /
  `_ensure_entry`, the per-forest entries.
- `locations.py` (`ForestLocations`) — a directory's platform spellings
  (`resolve_dir`) and the OS file manager.
- `sync_runtime.py` (`AutoSync`) — the quiet automatic syncs: their
  timers, the one-sync lock, the last result.
- `useTreeDrag.js` — the map's pointer gestures and the click latches.
- `useTreeCamera.js` — where the map looks: fit, focus, reveal, glide.
- `useTreeKeyboard.js` — the map's keys: walk, stars, Enter/Escape/Space.
- `useTreeSimulation.js` — the map's force layout: build, forces, settle, pause.
- `GraphNode.vue` — the map's card: head, inline editors, prose box, chips.
- `NodeCard.vue` — the card, roots and subnodes alike.
- `BrandLine.vue` — the header's brand cluster: the brand, the classic | tree switch, and the settings gear.
- `BulkTitles.vue` — the bulk actions' hover popup: the titles the action would act on.
- `focusOnOpen.js` — an editor's input focuses itself when it appears.
- `visitHistory.js` — the visit trail's arithmetic: push, step, prune,
  normalize (pure, tested); the per-forest trail state and its save live
  in `usePreferences`.
- `loud()` — failure alerts; `confirmDelete()` — delete confirms.
- `tests/conftest.py` — the shared `store` fixture every store test
  builds on.
- `styles/index.css` — the stylesheets' cascade order; a rule moved
  between sheets keeps its place relative to what it can override.
- `styles/tree.css` / `tree-card.css` / `tree-states.css` — the map's
  chrome, the card as a tile, and what the map says about a card.

## One responsibility per file

Source files stay compact: a file that keeps growing is usually several
responsibilities sharing one home, and the cure is to split it by
responsibility — the signal is a second responsibility inside it, not a
line count. App.vue is the live example: navigation, the prose save,
drag & drop, the settings page, and the websocket share one file; each
is a candidate for its own home (a composable, a component), leaving
App.vue as the thin composition layer. The stylesheets follow the same
rule: one sheet per surface (`base`, `controls`, `home`, `chips`,
`node`, `family`, `settings`, `tree`), with the map's card and its
states apart from the chrome. The store tests do too: one file per
operation (capture, rename, move, merge, names, prose, status,
children, forests, preferences, platform, pinned, payload), with the
shared `store` fixture in `conftest.py`.
