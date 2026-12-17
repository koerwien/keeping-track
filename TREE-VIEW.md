# keeping-track — the tree view

> Status: **graduated**. Built on branch `experiment/graphical-tree-view`
> (branched from `main` at `ff47211`), all six build steps done, merged
> to `main` on 2026-12-03 and the branch deleted. `DESIGN.md` §3.5 is
> the design of record; this file stays the record of the trade-offs
> behind the feature.

## 0. What it is

A second way to see the forest: the whole tree as force-laid-out,
connected nodes — pan, zoom, and click a node to expand its prose editor
in place. It is a **view**, not a new format: every edit still goes
through the existing sanctioned writes (the status line, the prose
save), so the files remain the truth and the tree remains a lens.

## 1. Why this bends DESIGN.md

DESIGN.md §3 states there is "no tree sidebar and no global structure
view, not even by implication", and §5 repeats it as a non-goal. The
tree view is a deliberate, scoped exception: **a separate screen you
switch to** — never a persistent sidebar, never a replacement for the
one-node-at-a-time flow. Classic home, node pages, capture, pinned
notes and the orphan sweep are untouched; the tree carries none of that
furniture.

Graduation did exactly this: DESIGN.md gained its own section (§3.5)
and §5's non-goal became "no tree *sidebar*; one optional full-forest
view".

## 2. Mode and navigation

- `view` grows from `'home' | 'node' | 'settings'` to include `'tree'`.
  `'node'` pages stay classic.
- A **classic | tree** switch sits in the classic home header and the
  tree header. The node page reaches the map through the **↗** in the
  prose's upper-right corner, which flushes prose and opens the map at
  that node.
- The switch records the boolean per-forest preference **`tree_view`**
  (default **false**), so it rides the existing mechanism:
  `PREFERENCE_DEFAULTS` in `store.py`, `set_preference`, and
  `PUT /api/preferences/{key}`. No new state machinery.
- **Start:** `last_position` picks the node, `tree_view` picks the view,
  and the per-forest `state` object picks whether the box was open and
  where the camera looked. A recorded node reopens **classic** on one side
  and **expanded in tree** on the other when `state.tree_expanded` says so;
  nothing recorded reopens classic home or the bare tree. In tree mode,
  **the map's click-select records** `last_position` (the watcher in
  `App.vue` is the one home for the write), so a reload lands on the same
  focus; collapsing a box leaves the selection recorded; classic `openStem`
  keeps doing the same.
- **The map's selection is the position the classic side reads back:**
  switching to classic reopens the selected node's page (an expanded box
  is always selected); an empty selection is root level — classic home.
  Entering the tree without a position (the switch from classic home,
  ⌂ home) clears it, so the map starts clean; entering with one (the ↗,
  a startup `last_position`) selects that node. A node that leaves the
  payload — deleted in another tab — cannot stay selected. **The round
  trip is idempotent**: the box's is-open flag and payload survive the
  classic session, so returning to the map is exactly as it was left — a
  box the user collapsed comes back collapsed, and the ↗ from a node page
  the map already holds reopens nothing.
- **No navigation broadcast** when switching modes or expanding a tree
  box: `last_position` is saved for *this* tab's refresh, but other tabs
  must not follow. A mode change in another tab is likewise ignored by
  open tabs. `tree_view` stays synced with the current view: classic
  node → `false`, tree → `true`, classic home → `false`. **⌂ home**
  returns home in the currently synced mode.
- Tree view is **immune to cross-tab navigation announcements**
  (`followStem`): a background tab navigating must not yank a
  surveying tab out of the map. The map live-updates its data instead.
- Switching classic ↔ tree keeps the layout and camera cached for the
  session (memory only while the tab lives; the simulation pauses while
  the view is hidden, so returning is the same place, not a re-run).
  The box's open flag and the camera are flushed per forest into the
  `state` object at a note sync and when the tab goes away, so the next
  app start reopens that place too.

## 3. Data contract

One new read-only endpoint, **no new write paths**:

```
GET /api/forest  →  { roots: [stem…], nodes: [light node…] }
```

```json
{
  "roots": ["Fokus", "Keep in mind", "mystuff"],
  "nodes": [
    { "stem": "Fokus", "name": "Fokus", "parent": null,
      "status": null, "ghost": false, "hint": "the first prose line",
      "n_children": 5, "pinned": false },
    { "stem": "Fokus_today", "name": "today", "parent": "Fokus",
      "status": "doing", "ghost": false, "hint": "",
      "n_children": 3, "pinned": true }
  ]
}
```

- Built by a new `store.forest_payload()` that walks the **same truth
  path as home and the node page**: `roots()` for the root list, then
  `forest.child_names(prose)` per node, recursing only into existing
  files. Dedupe by `forest.identity` exactly as `read_node` does.
- **The card's hint rides along.** `hint` is `store._hint(prose)` — the
  same three-line excerpt the classic cards show, so the map never has a
  second, drifting notion of "what this note says". The card clamps it to
  three lines and carries the full excerpt as its title; the card is
  content-sized — `COLLAPSED_SIZE` fixes only the 190px width and the
  48px floor, and the browser grows the box to hold the name, hint and
  chip, so the chip never spills and no card keeps dead space at the
  bottom. The fit measures the rendered cards' heights; the collision
  and link circles read those same heights (with the width) through
  `heightOf` — width-dominated circles left tall cards' corners grazing
  their neighbours. An expanded node drops the hint
  (the editor shows the prose itself).
- **Ghosts included**: a declared child with no file appears with
  `ghost: true`, `status: null`, `hint: ""`, `n_children: 0`, and is expandable
  like any node (opening materializes it through `resolve`, as today).
- **`hide_archived` applies** exactly as in `read_node`/`roots()` —
  archived children are filtered at the source, so the map agrees with
  the cards.
- **Orphans are not in the payload.** The tree shows the forest the dash
  lines declare; the orphan count and sweep stay on classic home.
- **No new forest-write paths.** Everything uses sanctioned writes: the status
  `PATCH`, the prose save, `POST /api/capture` for a **+ child** on an
  expanded node, `DELETE /api/node/{stem}` for the **✕** cross, and a
  ghost's `resolve` when its card is clicked, which materializes the
  empty file exactly as opening a ghost does everywhere else — or when
  its **unwritten chip** is clicked, the same `resolve` asked for a
  todo, in place: no box opens, nothing navigates. Principle
  4 ("the app writes only in sanctioned ways") holds; "read-only"
  describes the payload, not every click. **✕** uses the same
  `confirmDelete` — subtree count, `flushSave`, `api.remove`, no
  undo — as classic child cards.
- **Card positions are saved only for kept drops.** With per-forest
  **`pin_dragged_nodes`**, a completed normal drop records the card's
  exact `x`/`y` in per-forest `pinned_positions`, keyed by stem; without
  it the layout re-seeds and re-settles and a drag moves a card for this
  session only. Saved spots are restored while `pin_dragged_nodes` is
  on; off re-settles without discarding them. Ctrl/⌘ re-parent drops,
  cancelled drags, and the temporary pin an open box holds are not
  placements; a stem with no matching card simply never applies. The
  session's open box and camera live in the entry's `state` object (§2).

## 4. The map

- Force-directed via **`d3-force`** — the only new dependency. No
  `d3-selection`, no `d3-zoom`, no canvas: the app stays SVG + Vue.
- **Force-directed costs, accepted:**
  - sibling *line order* is invisible in the map (it remains in the
    files and on the node page);
  - the layout is not authored, so stability has to be engineered:
    - **deterministic seeding**: initial x/y from `hash(stem)` — parents
      seeded before children, siblings spread by their index — so cold
      starts and reloads reproduce the same picture;
    - **positions keyed by stem** across payload refreshes; new nodes
      spawn near their parent; a refresh reheats gently
      (`alpha ≈ 0.3`) instead of restarting at 1;
    - **pre-tick ~250 iterations** before first paint, so the graph
      appears settled instead of exploding;
    - respect `prefers-reduced-motion` for the settle animation.
- **Depth bands make the hierarchy readable.** Each node's `forceY`
  targets `depth × 150 px` (roots at 0, a child one band below its
  parent), with a firm strength so the link force cannot pull a child
  above its parent. X stays free, so the layout remains force-directed;
  the result is a top-down forest rather than a directionless hairball.
  Depth is a pure `graph/layout.js` helper, tested before it steers a
  pixel. A strong band still loses an occasional pair in a very wide,
  dense level; accepted, and a drag can always place a card by hand.
- **Every settle ends at the forces' equilibrium.** The stock d3 settle
  dies with alpha before the weak forces finish, so the layout sat short
  of equilibrium and every later reheat kept drifting toward it — a
  sustained drag compressed the whole forest toward the middle, a regime
  re-form twitched it, a box resize nudged it. The cold start therefore
  finishes the journey with a bounded convergence pass: 300 ticks at a
  fixed heat (0.6, the hottest any consumer runs), never a tolerance —
  the margin boundary's limit cycle keeps velocities above any small
  epsilon, and the journey's last pixels are asymptotic. **A visible
  cold start ends in the drain**: the plateau the pass leaves is
  overlapped, and with no selection nothing else would kick the drain
  off — the regime watcher below only reconciles when a proximity
  exists, so the build itself lands when it is animated. A hidden view
  settles the same way, synchronously. Equilibrium is
  alpha-independent, so a reheat at any heat then holds the layout still
  until something genuinely perturbs it; what remains of the journey
  after the budget is a few px, where the stock settle left ~77. Later
  settles start near equilibrium, so their drift is their own size.
  **A re-formed regime settles the same way, animated:** a stop crossing
  re-forms the forces (bubbles become cards, charge shares change) and
  the new equilibrium is a journey the decay dies short of — every later
  keyboard navigation kept converging the residue (the card-mode twitch,
  ~58 px a navigation). The re-settle therefore animates a gentle drain:
  the heat starts at 0.25 and decays to rest, several ticks per frame —
  nothing blocks
  the main thread, and the navigations that follow hold still (sub-px).
  **A restored pin map lands the same way**: the pins snap in after the
  cold start's convergence ran, so their equilibrium was never landed —
  the first keyboard navigation after load moved nodes ~110 px finishing
  it. Applying or releasing pins now settles through the same landing.
  **A reconcile that changes no force restarts no simulation**: the regime
  watcher runs on every selection change (the distances recompute), and
  its reconcile used to fall through to a stock reheat on every keyboard
  navigation at a card stop — each reheat re-energized the sim at alpha
  0.35, and the forest crept toward the balance a little more on every
  keypress (the whole-forest twitch). A selection change that alters no
  reveal, size or membership now returns before touching the sim; the
  settled forest stays exactly where the last real settle left it. A
  regime whose signature — the reveals — did change still lands
  (animated), and a membership change re-settles through the same
  landing: the load sequence refreshes the forest several times, and
  each layout-changing rebuild used to reheat with the stock d3 decay,
  which crawls at one tick per frame and dies short of the equilibrium —
  the loaded layout froze mid-unpack, overlapped, in either mode. The
  landing advances several ticks per frame — time-boxed, and one
  segment: the heat starts at 0.25 and drains to rest. Earlier landings
  held a hot phase first (fixed 0.6, then a ramp down to a floor) —
  but the hot phase never separated anything: the collision works on
  positions directly while the link works on alpha-scaled velocities, so
  the boxes only come apart at low heat, where the link has weakened
  enough for the collision to win. Hot ticks jostled and then froze —
  an oscillation phase, an abrupt standstill, then a separation on a
  still map — and a decay started hot (0.6) measured an overlapped end:
  its ticks ran in the regime where the link still wins and its short
  low-heat tail could not finish. Starting low spends the whole journey
  in the regime where the boxes separate, and the settle is one smooth
  wave (the heaviest measured stops by ~0.9s). That the gentle drain
  suffices is the recent fixes' doing: spread family seeds, depth bands
  at a collision diameter, corner-reaching circles at the rendered
  heights, and the cold start's converge all moved the re-formed
  layouts' start close to equilibrium, so the settled layout has none.
  **Seeds spread big families.** A child seeds fanned around its parent —
  its index in the sorted sibling order sets the angle (canonical, so
  payload order never matters), and the ring widens with the family,
  wide enough that the family's collision circles fit around the parent.
  A family seeded stacked on one narrow ring left the first paint
  cramped, its cards unpacking for seconds; the real forest's 300-tick
  cold start now lands 5× closer to the equilibrium.
- **Stiff links.** The link force runs at strength 0.9: when a card is
  dragged, its parent and children travel with it instead of the edges
  stretching as the card slides out of its branch. `linkGap` still sets
  the resting length; the stiffness decides how quickly kin follow.
- **Different trees repel each other.** Two mechanisms split the rule by
  reveal. **Cards push per node pair** — a custom force pushes nodes whose
  root stems differ apart across a 2000 px radius, fading to nothing
  beyond it (the effect is deliberately moderate; more strength separates
  more but zooms the cards smaller). **A regime with structure balls
  separates whole trees instead**: each tree keeps a circle proportionate
  to its live spread — centroid plus farthest node — and two trees whose
  circles come closer than a 140 px margin push apart, every member
  sharing the push, so a small tree holds its own space. The per-node
  count would leave it overpowered by a big tree's pair mass and drifting
  into its neighbours. **A carried node — the one a drag holds — is in
  transit**: it counts toward no tree's spread and receives no tree's
  push; its tree holds no circle claim while it is carried, and its
  full-strength charge is lifted off its own tree (its push on other
  trees stays — the target tree makes room). Dragging a bubble towards
  or past another tree therefore neither inflates its own tree's circle
  into the target, nor shoves the tree away from the carried node, nor
  holds the kin behind: the tree travels with the drag and the trees can
  swap positions, and the dropped node rejoins the layout. Kin stays in
  one tree, so no
  cross-tree pair is
  ever both card and ball: exactly one mechanism fires on a pair. The
  cross-tree charge is pair-weighed in both regimes: same-tree pairs at
  full strength, cross-tree pairs by the endpoints' shares. The roots (a
  pure `ancestry` walk, tested) are what tell every force whose tree is
  whose.
- A rename that cascades changes stems; the renamed node keeps its
  place: a newcomer that re-occupies a vanished stem's slot (same
  parent, same line index) inherits its spot, and the whole cascaded
  subtree follows (`mergePositions`'s `renameSpots`, tested). When the
  refresh moved no node at all (`sameSpots`), the rebuilt sim stops
  where the old one settled instead of re-running the forces — the
  plateau drift would twitch the whole map for nothing.
- **Dragging is placement, unless Ctrl/⌘ says otherwise.** A plain card
  drag can be pulled anywhere on the map: it follows the pointer, and
  the layout wakes only once the drag has travelled (40 px) — below that
  the map holds still, so starting to drag does nothing to the whole
  layout. Once awake the simulation runs hot (`alphaTarget` 0.6) so the
  link chain keeps up with the pointer — the kin travel with the carried
  card instead of trailing behind it while the links stretch. On release
  it rejoins
  the forces by default; the per-forest **`pin_dragged_nodes`**
  preference keeps it exactly where it was dropped, saving the spot in
  per-forest `pinned_positions`; saved spots are restored while the
  preference is on, off re-settles, and off-preference drags leave the
  saved map untouched (the last pinned spot wins). An open box always stays pinned so the
  camera can find it. A press that never passes the 4 px click slop is
  still a click, so dragging never swallows the selection or
  expand/collapse gesture. Plain dragging changes no parent and rewrites
  nothing in the forest; a kept drop only records `pinned_positions`.
- **Ctrl/⌘-drag re-parents.** Holding Ctrl (⌘ on macOS) during the drag
  switches the mode: the cursor becomes a copy cursor, the dragged card
  wears a dashed ring, and the card or bubble under the pointer lights
  up green
  when it can receive the node. Releasing over it moves the node under
  that target — any level, unlike classic's child-onto-child. The node
  itself, its own descendants and its current parent are not valid
  targets (red instead of green); a drop there is not a move. **Ghosts
  are valid on both sides**: a dragged ghost moves as its dash line
  alone — no file renaming — and a drop on a ghost materializes it
  first, the ghost rule as everywhere. The backend's existing `move`
  does the work: dash lines are rewritten, the file cascade follows the
  new lineage, and a name clash auto-renames (`x, x 2, …`). While
  re-parent mode is active the force simulation is
  paused, so a target cannot drift away; only the dragged card moves.
  Dragging near a map edge pans the camera in that direction, so a
  target outside the current view is reachable without dropping first;
  the dragged card stays under the pointer.
- **Rendering:** nodes are absolutely-positioned HTML divs, edges are
  SVG; both live under one `translate(x, y) scale(k)` transform. The
  expanded editor is therefore native HTML — no `foreignObject`.
- **Node visuals:** truncated name (≈22–26 chars, full name on hover);
  the header shows the selected node's path as **clickable crumbs** next
  to the branding — each one a click that walks the map to that stem.
  Status is a chip, no redundant dot. Ghosts drawn dashed. An
  unexpanded **root** gets a thicker (3 px) solid dark-gray border, a
  light grey fill and a bold name — a **starred root keeps that trunk
  look**, the pinned ★ glyph aside.
  A pinned note takes the home pinned section's warm wash and darker
  border, with a yellow ★ in the card's lower-right corner (the ↗ open
  owns the upper right); the expanded box drops the star. The flag comes
  from the same pin list as the classic pinned section. `n_children` is
  not re-rendered as a count — the map shows structure; the cards own
  the counts.
- **The selected or open node's level is colored.** While a node is
  selected (or expanded), the node itself takes blue — the level colour,
  and the selection ring wears that same blue (a wide line plus a soft
  halo) — its immediate parent takes a red border and faint red wash, its
  children green ones, and its **siblings the same blue**. Siblings are
  the other children of the same parent; roots have none, since each root
  is its own tree. **A root keeps its trunk colouring through the kin
  states** — the grey is the root's identity, so the relation colours
  yield to it; a selected root still wears the soft halo, and a starred
  root its ★ glyph. Each colour marks a relation, never status: the dot
  and chip keep that job.
- **The map recedes away from the selected node.** Distance is
  undirected tree hops: the selected node, its parent and its children
  (0–1) stay full size; from 2 hops outward cards shrink and fade, with a
  floor from 5 hops on and for nodes in another tree (no path over parent
  links). **Siblings are blue but sit at 2 hops** — the colour marks the
  relation, the hop distance still decides the fade. The edges recede too,
  each with its **farther** end, so the lines leaving the focus fade away
  instead of holding the whole map together.
  The recede itself is **painted only** — a scale about each card's
  centre, an inner canvas wash and faded contents, never card opacity, so
  the map's edges can never shine through a card. The two highest stops go
  further and **reshape the layout**: at the highest, the simulation
  considers only the **kin** — the selected node, its parent, its
  children and its siblings, the same set Space's kin-fit fits, so the
  siblings show even though they sit at 2 hops (the hidden forest
  freezes where it is and re-enters, with a reheat, when the emphasis
  falls); at the second-highest, the rest of the
  forest is painted as **structure bubbles** — the distant cards yield
  entirely to small balls (a radial-gradient sphere) that sit on their
  node's position, so every
  edge meets its ball. A ball is the node's stand-in: **clicking one
  selects it** (the regime re-forms around the new selection, and the
  ball becomes its card), **dragging one places its node** — the same
  drag a card runs, pinning per the preference and re-parenting onto a
  card with Ctrl/⌘ — and it carries the node's **full title as a
  tooltip**. The balls speak the card's states at ball scale: a **root
   ball is a pill** — the one ball that carries its title: the ball's
   own 2 px faint rim over a light wash, the tree's name clipped to an
   ellipsis inside the pill's max width. A **pinned ball takes the star
   wash and rim** — a starred root pill keeping the star wash, as the
   card does. A regular ball is a warm grey sphere
    over a 2 px rim, one step lighter than a root and one darker than a
    ghost, so the balls read on the textured canvas. A clear shadow lifts
    every ball off the canvas; a ghost keeps none, staying ethereal. The balls actually participate in the layout,
  colliding at their ball size so they pack denser around the kin, and
  the edges among them still paint, fading with their farther end. A **focus slider** in the header (persisted per
  forest, default 0.25) offers **five positions** that read as a zoom-in
  from overview to focus, and the three card stops apply the recede by
  their amount — the higher the slider, the more of the curve paints:
  0.25 five-eighths of it, 0.5 the full curve. The reserved circles follow the
  recede: a card's circle is the one its painted size implies, so the
  dimmed cards pack denser, and a selection change or a commit that
  moves the scales re-settles the layout at the new sizes — at emphasis
  0, where no card recedes, a walk still moves no force;
  **a tick under the track marks each stop**, and the slider dims until a
  node is selected, since there is nothing to focus on — without one,
  the whole forest renders as cards **and the simulation runs the whole
  forest**: a regime only exists with a selection. The stops live in
  `graph/proximity.js`
  (`EMPHASIS_STEP`, `DEFAULT_EMPHASIS`, `revealFor`), and the backend
  snaps whatever it is handed to the nearest stop.
- **The header carries the classic bulk actions.** `archive done` and
  `delete archived` sit by the focus slider and act on the **selected**
  node's direct children — the same two operations the node page's
  status row offers, so the wording, the confirm and the endpoints live
  once in `bulkStatus.js` and both views call it. Each button appears
  only when the selected node has such children (`n_done` /
  `n_archived` on the card), and those counts are **preference-blind**:
  an archived child hidden by `hide_archived` is still counted, and so
  still deletable from here. Deleting flushes pending prose first — the
  removal rewrites dash lines.
- **Status chip** rotates through `todo → doing → done → archived → todo`
  with `@click.stop`, using the existing optimistic `PATCH` and letting
  the push reconcile. A right-click steps back
  (`archived → done → doing → todo`, then `todo` removes the status
  line); archived is never reached backwards. Ghosts have no chip (no file, no
  status line).
- **Labels are the legibility risk:** collision is sized to the rendered
  box, not the dot, so long names do not overlap. The depth band (above)
  is the guidance that keeps deep forests from hairballing; it still
  leaves x to the simulation. The band's vertical rhythm is at least one
  collision diameter (220 px for collapsed cards) — tighter, and the
  bands force adjacent levels' cards closer than their circles allow and
  the equilibrium itself settles overlapped.

## 5. Pan and zoom

Hand-rolled on the shared transform — ~40 lines, all math testable:

- **Pan:** drag on the background; `touch-action: none` on the surface.
  Background shows `grab` / `grabbing`; cards show `grab` too — a card
  drags itself, the surface drags the map.
- **Zoom:** wheel anchored at the cursor —
  `x' = mx − (mx − x) · (k'/k)`, same for y — clamped to roughly
  `0.2 … 4`. Trackpad pinch arrives as `ctrl + wheel` and is handled.
- **The surface has a material:** a photographic paper scan keyed by the
  **`map_texture` preference** (the settings switch: none / paper /
  kraft, per forest, default paper). The scan multiplies over the canvas,
  so the canvas tint shines through the paper's whites, and the overlay
  paints under the forest — the cards stay clean. The material itself —
  the texture classes — lives in `tree.css`; a new texture is an asset,
  a class there and an option in the switch.
- Buttons **+ / − / fit / reset**; double-click on the background fits
  the whole forest.
- Wheel over the expanded textarea scrolls the text (stop propagation),
  never zooms the map.

## 6. Expansion

**One node expanded at a time**, always. Selection is separate from
expansion; expanding *is* opening that node, so the existing machinery
is reused unchanged:

- First click on any node → `selectedStem`, a visible `.selected` ring;
  it does not expand or move the camera. Selecting another node while
  one is open flushes + collapses the open one.
- Click the selected node, or double-click any node → `api.node(stem)`,
  set `node.value`, `markSaved`, and animate the camera to centre it at
  zoom ≈ 1. Ghosts materialize first via the existing `resolve`.
- Non-drag background click → clear `selectedStem`, flush + collapse any
  open node.
- The box contains the **prose textarea**, the **status chip**, and a
  boxed **↗ open** that navigates to the classic node page (merge,
  delete archived and everything else live there). It sits first in
  the action row, ahead of the **+**, so the way out is the most
  visible control. The **title** is click-to-rename in place: a
  one-line input takes its spot, ⏎ or a click away saves, and esc
  cancels — the add-child input's flow. A click elsewhere on the card
  commits without counting as the rename-commit click; only a background
  click clears selection. A name already occupied auto-renames (`x, x 2, …`), as
  moves do, so a file the tree cannot show (an orphan) never dead-ends
  the rename.
- The textarea keeps the **fixed height** it gets on expand and scrolls
  internally: typing never resizes the box, never reheats the sim, and
  the map never shivers under the cursor.
- Save, flush, rename cascade, the delete confirm and the
  deleted-elsewhere restore prompt all come from `useProseSave` — the
  tree binds the same `node` ref and emits the same
  `prose-input` / `prose-blur` events. One home for save semantics.
- **Collapse rules:**
  - outside click: clear selection + flush + collapse — but only a
    *click*, not a pan (4 px movement threshold);
  - click another node: select it + flush + collapse the open one;
    click the selected node again to expand;
  - double-click any node: select + expand;
  - click the expanded node itself: toggle collapse;
  - clicks **inside** the box never collapse (textarea, chip, ↗);
  - Escape collapses (instead of navigating up) while a node is
    expanded in tree mode; with nothing expanded it clears a selected
    collapsed node;
  - switching to classic or ↗ open flushes first.
- Box size feeds collision (`radius = hypot(w, h) / 2`, the
  corner-reaching circle, at the card's rendered height via `heightOf`);
  edges get `distance = r₁ + r₂ + gap` so they never hide under boxes.
  Reheat on expand/collapse or when layout-relevant fields change;
  prose-only `hint` updates never reheat.
- If the expanded node is deleted or renamed in another view, the next
  payload collapses the box; a pending prose save still asks
  restore-or-discard, exactly as today.
- **Arrows walk the forest** — ↑ parent, ↓ most x-aligned child, ← / → cyclic
  siblings — and with **no selection and no open box, any arrow enters at
  the first root** (`nodes[0]`): the walk's implicit current at the first
  root made ↓ step past the forest's natural first item into its child
  and ←/→ cycle from the second root. The camera follows only when it
  has to: a target wholly
  off screen is glided to the middle, one clipped at an edge is nudged
  clear, and a target already in view moves nothing. Revealing never
  re-zooms, so the map's scale stays the user's (`revealShift` in
  `usePanZoom.js`). In the **two regimes that reshape on a walk, the walk
  ends in a fit**: the move re-settles the layout around the new
  selection, and the camera **follows the converging fit** — easing
  toward it frame by frame from the moment the walk lands, landing
  exactly fitted on the **selected node's neighbourhood** when the
  simulation settles — kin-only and the bubble stop alike. A user pan,
  zoom, drag or fit breaks the follow; leaving the regime (a slider
  stop, a cleared selection) or the **`follow_layout` preference** (a
  settings toggle, default on) drops it. A walk that stayed put
  re-settles nothing and asks for no fit.
- **Alt/⌘+←/→ walk the visit trail** — an app-global story, not the map's:
  every visited node (any view or mode) is a stop on a per-forest trail in
  settings.json, with a cursor on the current one. Back steps to the stop
  before it, forward replays the tail; a new visit truncates the forward
  tail. A stop is a stem or `null` — ⌂ records a home stop, so a reload
  after ⌂ still lands on home and back can step out of it again. Dead
  stems (deleted or renamed elsewhere) are pruned as the walk passes them,
  never navigated to; a move or rename in the subtree follows every stop
  (`_follow_last_position`). An input keeps its native alt/⌘-arrow word and
  line jumps; the map's handler ignores modified keys, so no keypress is
  acted on twice. The arithmetic is pure (`src/visitHistory.js`), the
  per-forest state lives in `usePreferences` (`recordVisit`, `visitBack`,
  `visitForward`, `liveVisit`), and the trail replaces the flat
  `last_position` (migrated on first read).
- **Tab walks the stars** — Tab selects the next pinned note, Shift+Tab
  the previous one, in the map's payload order and cyclic. It works from
  any state: with nothing selected it starts at the first star (Shift+Tab
  at the last), from a non-star it also starts at the first, and it always
  lands collapsed — an open box closes even when the target is the open
  node itself. The expanded prose editor is the one input that hands Tab
  to the map (expanding focuses it); other inputs keep their native Tab.
  With no stars, Tab is left alone. The rotation is `nextStarred` in
  `graph/starred.js` (pure, tested).
- **Space checks the camera, then toggles.** With a selection, if
  kin is already fitted (within 2 px / 0.005 zoom slop), Space fits the
  whole forest; otherwise it fits **kin**: selected + immediate parent +
  children + siblings. Repeating alternates. The lower-right target
  button performs kin-fit itself, and because the check reads the
  camera, a user pan, zoom, fit, reset or card drag simply means the
  next Space focuses again. With nothing selected every press fits —
  only ever a fit. The prose editor keeps Space as typing. The check is
  `atFit` in `usePanZoom.js`; kin is `kinStems`, measured with
  `boxFor`; kin-fit shares `fitCamera`.

## 7. Interaction reference

| Gesture | Effect |
|---|---|
| click unselected node | select it (visible ring), not expand |
| click selected node | expand it, camera to node at zoom ≈ 1 |
| double-click node | select + expand it |
| click expanded card (not its title) | collapse (flush), unless the rename input is open — then it commits |
| click expanded title | rename it in place (⏎ / click away save · esc cancel) |
| click outside (no drag) | clear selection + collapse (flush) |
| drag node | place the card; it rejoins the forces unless pinned (never re-parents) |
| Ctrl/⌘-drag node onto a node | re-parent the dragged node under the target — a card or a bubble alike; green = valid, red = blocked; ghosts valid on both sides — a ghost moves as its dash line, a drop on one materializes it first |
| drag near a map edge | pan the camera in that direction while the drag continues |
| drag background | pan |
| wheel / pinch | zoom at cursor |
| double-click background | fit the forest |
| click chip | rotate status (never opens/collapses) |
| right-click chip | step the status back; `todo` removes the status line |
| click ↗ | open the classic node page |
| Escape | collapse the expanded node, keep selection; on a selected collapsed node, clear selection |
| Enter | select + expand the currently selected node |
| H | the classic home screen — the mode goes classic and the position clears; works from a node page too, not while typing or with Ctrl/⌘/Alt |
| S | act on selected node's status chip like a left click; empty status becomes todo |
| Shift+S | act on selected node's status chip like a right click; `todo` removes the status line |
| A | toggle the per-forest hide-archived setting (`hide_archived`); works with lowercase or uppercase A, not while typing or with Ctrl/⌘/Alt |
| Tab | select the next starred (pinned) note in map order, collapsed; starts at the first star from nothing or a non-star, wraps cyclically |
| Shift+Tab | the same walk backwards: starts at the last star, wraps cyclically |
| Space | if kin is already fitted (2 px / 0.005 zoom slop), fit the whole forest; otherwise fit kin (selected + parent + children + siblings). With no selection: fit every press |
| ↑ | move selection to parent |
| ↓ | move selection to most x-aligned child |
| ← / → | move selection to previous / next sibling, cyclic, ordered by horizontal position |
| any arrow onto an off-screen card | glide the map until it shows: centred when wholly off screen, nudged clear when merely clipped; a visible target leaves the camera alone |
| focus slider (header) | five regimes: the kin alone → the kin with the rest of the forest as bubbles → the recede curve at full → half → none; crossing a stop re-settles the layout |
| archive done (header) | turn the selected node's done children into archived — direct children only, no cascade; shown when it has any; hover lists their titles |
| delete archived (header) | delete the selected node's archived children, each with its whole subtree, after a confirm; shown when it has any; hover lists their titles |
| focus selected (lower right) | fit the selected node, parent, children and siblings; disabled without a selection |
| + / − / fit / reset | camera controls |

## 8. Frontend shape

- `views/TreeView.vue` — the map: surface, edges, the node boxes
  themselves (label, dot, chip, expanded textarea + ↗), camera controls,
  empty-forest hint ("capture your first root on the classic home"),
  header switch + ⚙. One file; a `GraphNode.vue` split waits until the
  box owns a second responsibility, not for a line count.
- `composables/useForestGraph.js` — fetch + refresh the payload.
- `bulkStatus.js` — the two bulk status operations on a node's direct
  children (archive done, delete archived with its confirm), shared by
  the classic status row and the map's header.
- `components/BulkTitles.vue` — the two buttons' hover popup: the titles
  the action would act on (the payload's `done_names` /
  `archived_names`), shared by the status row and the header.
- `graph/layout.js` — deterministic seeding, position merging, `ancestry`
  (depth bands + tree roots), box sizing, and the payload comparison that
  skips a no-op rebuild (pure).
- `graph/forces.js` — the cross-tree repulsion (a pure d3 force; the
  alpha scaling and pairwise push are tested).
- `graph/proximity.js` — tree-hop distances from the selected node and
  the scale/opacity curve the header slider lerps (pure, tested).
- `graph/starred.js` — Tab's rotation through the pinned notes: the next
  star in map order, either way, cyclically (pure, tested).
- `composables/usePanZoom.js` — transform state and math (pure helpers
  + reactive camera).
- `App.vue` — the `'tree'` branch, flush wiring, `tree_view` toggle,
  websocket refresh (forest always; expanded node only while not
  `dirty`), follow/announce immunity.
- `HomeView.vue` — the classic | tree switch; `NodePage.vue` — the
  ↗ in the prose corner.
- `style.css` — node, edge, surface and control styling in the existing
  paper-and-ink palette.

Simulation state is plain reactive data — `d3-force` mutates the node
objects and Vue renders them; the camera is one reactive object. At this
forest size, reactivity costs nothing and keeps the render honest.

## 9. Testing

- **pytest** — `GET /api/forest`: roots order, parent/child wiring,
  depth, ghosts present, non-existent files excluded, duplicate and
  case-variant dash lines collapse, `hide_archived` filtering, the
  `pinned` flag, empty forest.
- **vitest** — the pure math:
  - deterministic seeding: same stems → same coordinates, parents
    before children;
  - ancestry: roots at depth 0, each child one below its parent, the
    root named for every node, order irrelevant, a missing parent counts
    as a root;
  - cross-tree repulsion: same-tree pairs untouched, different trees
    pushed apart symmetrically, no push beyond the radius;
  - zoom-at-cursor keeps the point under the pointer fixed, across
    clamps;
  - fit computes a viewport containing every node;
  - box-size collision radii.
- A real-browser pass for the feel: pan, zoom, drag placement, expand,
  type, outside click, chip rotate, ghost materialization, switch
  round-trip.

## 10. Build order

1. `store.forest_payload()` + `GET /api/forest` + pytest. Backend
   changes restart the server (AGENTS.md).
2. `graph/layout.js` and `usePanZoom.js` with vitest — the math proven
   before any pixels.
3. Read-only `TreeView.vue`: force layout, edges, nodes, labels, status
   dots, ghosts, pan/zoom, camera controls, chip rotation.
4. Expansion: fetch node, camera move, prose editor, ↗ open,
   collapse/flush wiring.
5. The switch: `tree_view` preference, `App.vue` branch, caching,
   websocket/follow wiring, node-page prose ↗.
6. Docs: DESIGN.md section + §5 amendment, SESSIONS.md entry.

Each step committed on the branch; the finished branch merged to
`main` in one piece.

## 11. Not in V1

- Multiple expanded nodes at once.
- Capture, pinned markers, the orphan pill or settings shortcuts in the
  map — all stay on classic home.
- Search, filtering, minimap, cross-tree status views.
- **Full-layout snapshots are out.** Not every card's `x`/`y` is saved —
  only deliberate placements in `pinned_positions` are; every other
  card, root or child, re-seeds/re-settles.
- Canvas/WebGL; a full keyboard story for the header controls (Tab is
  spent on the star walk while stars exist).

## 12. Open questions

- Should the expanded box later grow the segmented control and the bulk
  buttons, or does the ↗ node page remain the only place for them?
- Does the map need a keyboard story (Tab across nodes, Enter expand)?
  Arrows, Enter and the Tab star walk answer the map itself; the header's
  controls still need the mouse, since Tab is spoken for.
