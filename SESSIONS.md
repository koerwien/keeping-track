# Session log

A dated diary of working sessions: what was done, and why where it
matters. The plan of record stays in `DESIGN.md`; this records how we
got there. Maintained by the agent itself — new steps are added here as
they land, without being asked.

## 2026-12-09

**148. The missing settings separator**
The settings page's rows sit between `settings-sep` rules — but the
pair between "Camera follows keyboard navigation" and "Map texture"
had none (the `hr` was simply missing from the template). Added it;
every row in the main run now has its separator (the sync block's
internal rows keep their own grouping). Verified in the browser: every
`setting-row` outside the sync component shows a separator before it.

**147. The capture input joins the walk**
The capture pill (home's and the panel's) is now the walk's last row:
arrow-down from the last row focuses it, further arrow-downs stay, and
arrow-up returns to the walked card when it still sits on the last row
— else the row's first card. The re-entry point is pure arithmetic in
`familyWalk.js` (`lastRowEntry`, its one home, pinned by three new
tests); the input-focus branches are per-surface DOM (useHomeWalk,
useFamilyPanel). Only the plain arrows walk — modified arrows keep
their native input behavior, and every other key keeps typing (the
editable guard). Enter in the input still submits. Verified in the
browser on both surfaces.

**146. The home view gets the keyboard walk**
Home had no keyboard navigation. The pinned and root cards are now one
set with the panel's walk: a new `useHomeWalk.js` composable (the home
counterpart of the panel's walk in `useFamilyPanel.js`) — the state
and the DOM, reusing the `familyWalk.js` arithmetic (its one home; its
header comment now names both consumers). The card list is the home's
`.cards > li` in DOM order — pinned first, then roots; the first arrow
press enters at the first card, the horizontal wrap crosses the
section boundary, up/down cross it both ways, and both edges stay put
(home has no panel to leave). Enter opens the walked card. The
selection visual is the shared `.cards li:focus` chrome — no CSS
entered. `HomeView.vue` stays thin (a root template ref + the wiring).
Verified in the browser: the full walk across sections and Enter.

**145. The capture inputs join the uniform chrome**
The capture pills (the home's capture and the family panel's
new-child input — one chrome home, `.capture input`) still sat on the
strong shadow and 1.5px border, with no hover. They took the same
treatment as everything else: `--shadow-quiet` + 1px at rest, and the
buttons'/cards' hover lift — `--shadow-lift`, border-strong,
translateY(-1px) — with the transform added to the transition. The
focus outline stays. Verified computed styles in the browser: both
inputs rest at 1px + quiet shadow and hover to the lift.

**144. The segmented controls get the buttons' hover lift**
The segmented controls only tinted the hovered segment; the buttons
lifted to `--shadow-lift`. The `.segmented` chrome home now lifts to
the same `--shadow-lift` on hover (any segment), with the buttons'
0.12s box-shadow transition; the per-segment tint stays. Verified
computed shadows in the browser — mode switch and status switch both
hover to 0 5px 12px rgba(0,0,0,.35).

**143. The prose and the cards join the quiet chrome**
The prose box and the cards sat on the strong chrome (`--shadow`,
1.5px borders) while the controls had gone subtle. The two chrome
homes took the same `--shadow-quiet` + 1px adjustments — `.prose`
(node.css) and `.cards li` (home.css). The cards' home is one home for
roots and subnodes alike (NodeCard renders both), so the home root
cards go subtle with the family panel's children cards. Hover and
focus stay as they were (the lift to `--shadow-lift`, border-strong,
the focus outline). Verified computed styles in the browser: root
card, prose, children card — all 1px + quiet shadow.

**142. The classic controls go subtler**
The buttons and radio controls sat on the cards' strong chrome — the
cards' `--shadow` (0 4px 10px) and 1.5px borders. They now sit on a
quieter `--shadow-quiet` token (0 1px 2px rgba(0,0,0,.3)) with 1px
borders: the new value got one home in base.css next to `--shadow`
(two sheets read it), and the two chrome homes took it — `.btn`
(controls.css: home, up, info, gear, back) and `.segmented` (node.css:
the classic-tree switch and the status switch). Hover effects stayed
as they were (`--shadow-lift`, border-strong). The ⋯ menu panel keeps
its chrome; the family-strip keeps its 1.5px. Verified computed styles
in the browser on home and the node page.

**141. The strip's count label rides the right edge**
The collapsed child panel strip packed everything at the left — capped
at 5 dots — and left ~500px of the 714px strip empty. The first fix
(spread the dots `space-evenly`) the user rejected: "the dots should
still be close to one another as before". The landing: every child gets
its dot, clustered after the caret with the original 6px gap, and the
count label rides the strip's right edge (`.kids + .strip-label` — the
sibling selector, so the childless "add a child" stays next to the
caret). The content spans the strip; the dots keep their spacing.
Verified at 4 children in the browser; the app opens the trail's
current stop, so clear the trail via the API to load on home before
probing.

**140. The ⋯ menu's items go bare**
The node page's ⋯ menu carried card chrome on every item — boundary,
shadow, border — from the shared `.btn`. The items now join the bare
controls home (`controls.css`: the ⋯ dots and the pin's star): no
chrome, just the mild hover tint (`--line`, no lift), the danger item
keeping its red text. The menu panel keeps its own boundary and shadow —
the user asked for the items only. Verified with computed styles (all
four items transparent, 0px, no shadow) and the hover tint read back.

**139. The selection ring paints over the border; the shadows go neutral**
The user saw a light seam between a selected card's ring and its border —
"sometimes", because it depends on the camera's fractional scale. The
ring was a `0 0 0 2px` spread shadow starting at the border edge: two
adjacent shapes of different colours (a root's grey 3px border under a
blue ring), each antialiased at the shared edge, so the canvas bled
through. Screenshots at 4× device scale showed it clearly; the first
probe was unreliable (the card sat off-viewport, the click missed, the
computed styles showed no `selected` class at all — check the class
before trusting a shot). The fix: the tight ring is the border itself
(3px → 4px, the user's suggestion) and an `outline` with a negative
offset paints **over** the border edge — a spread shadow can only start
at that edge, never overlap it, so the seam could not close. A root
keeps its grey trunk edge inside the blue rim. The shadows went neutral
black at the user's values: `0 4px 10px rgba(0, 0, 0, .3)` for cards and
bubbles (`--shadow`), a bit more on the lift, and the selected card its
own `0 6px 14px rgba(0, 0, 0, .4)`. 236 frontend tests green.

**138. The trail survives the old tabs; dead follows reach rename**
The browser verification emptied the trail on every action. Instrumenting
the PUTs (page-side monkey-patch, then a server-side `set_state` stack
trace) split the writers in two: the page's own saves were all correct,
and the wipe came from **other open tabs running the previous bundle** —
their `api.setState(null)` writes hit the new `/api/state`, whose
`StateBody` defaults a missing `visit_history` to `None`, and
`set_state(None)` cleared the trail. Two rules it earned:

- **A partial write never destroys data.** The endpoint now treats a PUT
  without a trail as a no-op (`0`-shaped saves from older clients change
  nothing); `set_state` guards `None` too. `test_trail_less_put_is_a_no_op`
  pins it.
- **A deduped visit saves nothing.** `recordVisit` skipped no save when
  `pushStop` deduped, so every action PUT the unchanged trail — the load
  alone saved an empty one. The push is the test: the same stop twice in
  a row is no record and no save.

The rename also now follows the trail (`_follow_last_position` shared by
move and rename) — a pre-existing gap: a renamed open box used to leave
the saved position stale. Backend 273 passing (the 6 platform failures
pre-date the feature), frontend 236; `tests/debug-visit.cjs` driven the
whole way and removed when it verified.

**137. The visit trail replaces last_position** (this session, ongoing)
Every visited node — any view or mode — is a stop on a per-forest trail
in settings.json: `visit_history: {stems, cursor}`, the cursor on the
current stop. Alt/⌘+←/→ walk it back/forward from the app-global
keyboard (`useKeyboard` — editables keep their native word and line
jumps; the map's handler ignores modified keys, so no double-handling);
the trail replaces the flat `last_position`, migrated on first read.
⌂ records a home stop (`null`), chosen over leaving the trail alone: a
reload after ⌂ still lands on home, and back can step out of it again.
Homes: pure arithmetic in `src/visitHistory.js` (push, step, prune,
normalize — 15 pins), the per-forest state + serialized saves in
`usePreferences` (`recordVisit`, `visitBack`, `visitForward`, `liveVisit`,
`flushVisitHistory`), dead-stop pruning on the live check (a stop whose
note is gone is pruned as the walk passes, never navigated to), and
`walkTo` exposed from the map so a trail step lands through the same
home the arrow keys walk. The obsolete `src/position.js` is deleted —
`liveVisit` is its one replacement. The write sites are the existing
ones: the tree selection watcher (one home for the write) and `openStem`;
`followStem` inlines the live check it used to borrow.

**136. What the force-layout session taught**
The session carried the map's settle from "some ticks and a hope" to one
bounded cold-start pass and one gentle drain (`7b1a2da..65dc66a`, entries
128–135). The rules it earned, in the order they were paid for:

Design:
- **The starting state beats the journey.** The settle kept landing short
  or overlapped while the landing itself was redesigned three times; what
  actually fixed it was moving re-formed layouts' starts closer to
  equilibrium — spread family seeds, depth bands one collision diameter
  apart, corner-reaching circles at the rendered heights. When a settle
  dies short, ask where it starts before adding heat.
- **Hot phases don't separate.** d3's collide works on positions directly
  and ignores alpha; the link, charge and x/y forces work on alpha-scaled
  velocities. The boxes only come apart at low heat, where the link has
  weakened enough for the collision to win — so hot ticks are jostle the
  drain has to undo, not work. A settle that "needs" heat needs a better
  start.
- **A phase that has always been there isn't therefore necessary.** The
  landing's hot phase survived three redesigns; the user's outsider
  question ("the second phase looks perfect — does it not do the job on
  its own?") killed it with one measurement. Test the simpler shape
  before defending the complex one.
- **One home for every settle path.** The load rebuild and the regime
  re-form both land through `land()`; when they diverged (the rebuild
  reheated with the stock decay), the load froze mid-unpack overlapped.
- **Shape the journey; don't clamp the speed.** The session's opening
  attempt capped node velocities and was reverted the same evening — the
  clamp worked on the symptom, not the settle's shape.
- **Fixed budgets, never tolerances.** The margin boundary's limit cycle
  keeps velocities above any epsilon; only a fixed tick count terminates.

Diagnosis:
- **Measure the real app.** Synthetic vitest probes diverged from the
  browser repeatedly (the map is always mounted behind `v-show`, buttons
  own keys, ArrowRight no-ops on an only child). Headless Chromium
  against :8321 is the ground truth; the unit tests pin the math.
- **Instrument before theorizing.** Tick-cost integral math defended a
  landing phase for a round; DBG logs on build/reconcile/land exposed the
  real load sequence (five build calls, each killing the in-flight
  landing) in minutes. Trust the measurement over the model.
- **Measure what the user sees.** Circle-overlap counts with a wrong
  bubble diameter (60 assumed, 40 actual) called legal bubbles
  overlapped; card box intersections from real `offsetWidth`/
  `offsetHeight` with a penetration threshold (touching ≤ 15 px vs deep)
  match the eye.
- **Drive real input.** Dispatching `change` on the slider committed
  nothing — the commit lives in mouseup — and the silent DBG output
  exposed it. A probe that drives no real events measures nothing.
- **Probes have side effects.** The slider preference persists
  server-side; probe drags moved the user's emphasis twice, and it was
  restored via `PUT /api/tree-emphasis` both times.
- **Check the artifact, not the error.** An npm error inside a chained
  build command was transient; the served bundle was fine.

Process: the user's eye is the spec. Every round was symptom →
instrument → measure → fix → verify in the browser → user confirms, and
the three biggest corrections (the dropped decay, the killed load
landings, the unnecessary first phase) came from the user's
observations, not from tests.

**135. The two-phase settle becomes one drain** (`29dddb5`, `65dc66a`)
The landing held fixed heat for a budget, then decayed — and the user saw
the seams: oscillations, then a standstill, then the separation on an
otherwise still map. The mechanics: at constant heat the collision
(position-direct) and the link (alpha-scaled) stalemate, so everything
jostles; when the decay starts the velocities damp ×0.6 per tick, so the
jostle freezes within a few frames, while the collision, unscaled by
alpha, keeps pushing overlapped pairs apart last.

A pure monotonic decay from 0.6 was tried first and **died short** — the
full-forest card re-form landed with 64 overlapping card pairs. Read then
as "not enough total work", answered with the journey floor (`29dddb5`):
the heat ramps 0.6 → 0.25 over the budget, then drains. Clean everywhere;
the 10-child bubble select stopped by ~2.0s in two waves.

The user's question — "why do we need a first phase at all? the second
phase looks perfect" — killed it. The drain alone (start 0.25, decay to
rest) measured clean in every scenario: fresh load at both stops, the
all-cards re-form, and the bubble select stopping by ~0.9s with one
smooth wave (36 → 10 → 3 → 1 → 0 px per 100 ms, no freeze). The ramp's
hot phase was jostle, not work — and it had also been the reason the
pure decay "failed": a decay started hot spends its ticks where the link
still wins and its short low-heat tail cannot finish. The landing is now
one segment — `LAND_ALPHA = 0.25`, decay to rest, time-boxed ticks per
frame; the loop lost its tick budget and `landTicks` with it, and the
journey is roughly half the ticks it was (`65dc66a`). That the gentle
drain suffices is entries 131–134's doing: the re-formed starts are near
equilibrium now. TREE-VIEW.md §4 records the drain and why.

**134. The load path lands; circles size to the rendered box** (`82a2da5`)
The user: at slider 0 still many overlaps, and selecting a node did heavy
oscillation but eventually settled clean — so the landing worked, the
load didn't. DBG logs on build/reconcile/land found it: the load sequence
refreshes the forest about five times, and each layout-changing rebuild
killed the in-flight landing and reheated with the stock d3 decay — one
tick per frame, dying short — so the loaded layout froze mid-unpack,
overlapped (16 intersecting card pairs at saved emphasis 0, worst
134×48 px). A selecting node went through the proper landing, which is
why it settled clean. Rebuilds now re-settle through the same `land()` a
regime re-form uses, and the loaded layout measures zero intersecting
pairs.

Two more causes in the same measurement. Cards grow past their 48 px
floor (hints), and collision reserved `max(w, h)/2` — a tall card's
corners grazed its neighbours. `collisionRadius` is now the
corner-reaching `hypot(w, h)/2`, and the simulation reads each card's
rendered height through a `heightOf` hook the view fills from its
measured boxes. And sibling seeds fanned by hash angle could put two
siblings on one spot; they now fan by the index in the sorted sibling
order — canonical, so payload order never matters.

**133. The landing regains its decay; the depth bands get a collision diameter** (`1dad13d`)
The user: terrible overlap at initial load, in bubble and card mode
alike and when clearing a selection — the layout did not settle at its
equilibrium but stopped much earlier. Two causes, both measured.

First, the landing of entry 131 had dropped the old settle's second
phase. At fixed heat the collision and the link stalemate: 600 ticks left
17 overlapping card pairs, 900/1200/1800 left 15 — more ticks never
resolved them (even three collide iterations per tick only reached 7).
Adding the decay after the budget: 0. **The decay was the convergence** —
the constant-heat phase jostles, the weakening forces settle the boxes
cleanly apart. The landing regained it: fixed heat until the budget, then
the decay to rest.

Second, the depth bands: one tree level targeted 150 px of vertical
distance while two collapsed cards' collision circles need 210 — the band
force pulled adjacent levels' cards closer than their circles allow, so
the equilibrium itself was overlapped. `DEPTH_GAP` is now 220, at least
one collision diameter, and the settled layout measures zero deeply
overlapping pairs (> 15 px penetration) at fresh load and in card mode.

Lesson: when rewriting a settled mechanism, diff it against what it
replaced phase by phase — the dropped phase was invisible in review and
decisive in measurement.

**132. Crowded cards unpack in a second; big families seed spread** (`f454770`)
The landing loop advances several simulation ticks per frame —
time-boxed, so the frame stays responsive — and a big re-formation's
crowded intermediate states pass in about a second instead of five. A
child seeds fanned around its parent, and the ring widens with the number
of pending siblings (`190 / (2·sin(π/siblings))`, floored at the child
radius): a family seeded on one narrow ring left the first paint cramped,
its cards unpacking for seconds; the real forest's cold start now lands
5× closer to the equilibrium. `graph-layout.test.js` pins eight siblings
≥ 200 px out.

**131. The animated landing and the no-restart reconcile** (`db30542`, `dbeab59`, `fe477f9`)
A re-formed regime — a slider stop re-forms the forces (bubbles become
cards, charge shares change) — now lands animated: its own rAF frame
loop, time-boxed at 12 ms of ticks per frame, a 300-tick budget at fixed
heat 0.6 (`db30542`). The old `alpha(0.35).restart()` crawled at one tick
per frame and died short of the new equilibrium, so every later keyboard
navigation kept converging the residue — the card-mode twitch, ~58 px a
navigation. A restored pin map lands the same way (`dbeab59`). And the
whole-forest twitch: the regime watcher runs on every selection change,
and its reconcile fell through to a stock reheat at a card stop — each
reheat re-energized the sim and the forest crept toward the balance a
little more on every keypress. A reconcile that changes no force
(membership unchanged and the reveal signature unchanged) now returns
before touching the sim (`fe477f9`); the settled forest stays exactly
where the last real settle left it. The user confirmed the twitch gone;
`72531f7..fe477f9` pushed (8 commits). `tree-regime.test.js` pins the
landing and the no-restart.

**130. The equilibrium pass and the cold start's bound** (`c3f7742`, `3efae8f`)
The settle now targets the forces' equilibrium rather than a tick count
(`c3f7742`), and the equilibrium pass is bounded to the cold start
(`3efae8f`): 300 ticks at fixed heat 0.6 — the hottest any consumer runs,
so a sustained drag holds the settled layout still — never a tolerance,
because the margin boundary's limit cycle keeps velocities above any
small epsilon and the journey's last pixels are asymptotic. Equilibrium
is alpha-independent, so a reheat at any heat then holds the layout still
until something genuinely perturbs it; what remains after the budget is a
few px, where the stock settle left ~77. Later settles start near
equilibrium, so their drift is their own size.

**129. Drag stability: a bubble carries its tree** (`7b1a2da`, `6b99dec`, `17c104f`)
Three drag fixes opened the session. A dragged bubble now moves its own
tree's spread with it instead of ploughing through it (`7b1a2da`); a card
dragged across another tree carries that tree along instead of cutting
between its cards (`6b99dec`); and the layout wakes only once a drag has
actually travelled, so a click's slop no longer reheats the simulation
and a plain selection leaves the settled forest still (`17c104f`).
`tree-drag-stability.test.js` pins the carry distances.

## 2026-12-08

**128. The speed clamp, tried and reverted** (`25f52c4` → `72531f7`)
The session's opening idea for taming map rearrangements: damp them with
a speed clamp. It was reverted within the hour in favour of shaping the
settle itself — the drag fixes that stuck carried the tree along instead
(entry 129), and everything that worked afterwards shaped the journey
(heat, budget) or the starting state (seeds, bands, circles), never the
velocity. Recorded because the instinct was reasonable and the lever was
wrong: a clamp treats the speed, not the shape of the settle that
produces it.

## 2026-12-04

**127. Quality becomes part of every plan**
The Tier 3 work existed because large files and copied logic were
noticed late. AGENTS.md now makes the quality shape part of a larger
implementation plan up front: which existing home each piece extends,
how big each touched file will get and whether a second responsibility
is entering it, and what one purpose a new file has — stated before
coding, not discovered after. It sits above the DRY and one-
responsibility sections it points at.

**126. The store tests split by operation (Tier 3, part 8)**
`test_store.py` was 1718 lines and 129 tests: capture, rename, move,
merge, prose saves, status, children counts, forests, platform paths,
pins and the tree payload, all in one file with a `store` fixture at
the top. It becomes thirteen files, one per operation:

| test file | tests | lines | what it covers |
| --- | --: | --: | --- |
| `test_store_nodes.py` | 16 | 180 | capture, read a node, resolve, delete (+ size, orphans) |
| `test_store_rename.py` | 7 | 79 | the filename cascade and the parent's dash line |
| `test_store_move.py` | 10 | 118 | re-parenting, root moves, cycles, clashes |
| `test_store_merge.py` | 13 | 155 | dissolve into the parent, verbose form, refusals |
| `test_store_names.py` | 14 | 189 | the name rule, case, illegal chars, WSL spelling |
| `test_store_prose.py` | 16 | 209 | dash-line edits as renames, ghosts, todos, removals |
| `test_store_status.py` | 9 | 112 | set status, archive/delete sweeps, hide-archived view |
| `test_store_children.py` | 9 | 130 | hints, counts, dots, archived peek, the save diff |
| `test_store_forests.py` | 12 | 146 | roots, the forests list, positions, migration, remove |
| `test_store_preferences.py` | 4 | 65 | hide-archived, capture-todo, child panel, emphasis |
| `test_store_platform.py` | 8 | 186 | WSL/Windows spellings and the file manager |
| `test_store_pinned.py` | 4 | 61 | pin toggle, order, renames and deletes |
| `test_store_payload.py` | 7 | 112 | the tree map's payload |

The `store` fixture moved to `tests/conftest.py`, the one home every
store test builds on; the split itself is mechanical — each test block
(decorators included) is copied verbatim, and each file opens with a
charter line. Imports are per file: `test_store_preferences.py` needed
`Store` for its fresh-store check, the others only `pytest`, `forest`,
`os`/`Path` where they use them.

The first cut looked plausible in counts but every file was garbage: I
had written `ordered = sorted(starts)` — the test *names* alphabetized,
not their line numbers — so each block ran from its start to the
next-alphabetical test's line. The sandbox run caught it before the repo
was touched (`test_store_nodes.py` came out 5750 lines for 16 tests).
The corrected cut splits cleanly; the first pytest run then found one
missing import (`Store` in the preferences test, which builds a fresh
store).

Proof: parsing both the old file and the thirteen new ones and
comparing name → block text gives 129 tests on each side, the same
names, and **every body byte-identical**. Backend `pytest -q`: 255
passed, the same 6 known platform failures (3 `open_dir`, the two
case-only rename tests, `resolve_dir`). AGENTS.md gains the fixture's
home and the test layout.

**125. One stylesheet per surface (Tier 3, part 7)**
`style.css` was 1835 lines holding every surface in the app: the
palette and shell, the shared buttons and overflow menu, the classic
rows and cards, the status pill, the node page's status row and prose
box, the family panel, the whole settings page and the tree map. One
file, eleven responsibilities. It becomes ten sheets under
`frontend/src/styles/` plus a 13-line `index.css` that is the one
import the app makes:

| sheet | lines | what it is |
| --- | --- | --- |
| `base.css` | 102 | tokens, reset, canvas, header, view transition |
| `controls.css` | 107 | buttons, overflow menu, links |
| `home.css` | 234 | classic rows/cards, gear, pin, pinned section |
| `chips.css` | 64 | the status pill and its tints |
| `node.css` | 130 | status row, segmented control, prose box |
| `family.css` | 214 | family strip, panel, capture, orphans |
| `settings.css` | 349 | folder row, git sync, browser modal, toggles |
| `tree.css` | 234 | map chrome: header, slider, surface, edges, controls |
| `tree-card.css` | 339 | the card as a tile: head, editors, prose, pin |
| `tree-states.css` | 96 | trunk, open, selected, dragged, kin, targets |

Cascade order is the one thing a CSS split can break, so the split is
contiguous slices of the original file with the import order matching
the old order. Three groups were rehomed and are the only rules that
moved: the view transition (app-level, so base), the home tail (gear,
pin, pinned section — moved next to the classic cards that use them),
and the map's corner controls and empty note (moved from between the
card rules into the chrome). None of the thirteen crosses a selector it
can override.

Proof, not eyeballing: the built CSS is 242 rules before and after; the
thirteen moved rules are still present and the remaining 229 are in
byte-identical order. In the browser the sheet loads all 242 rules with
no failed request, and the classic home and the settings page render as
before (pinned wash, kid dots, toggles, info tips, zip button).

Frontend 131/131, build clean (23.19 kB). `main.js` imports
`styles/index.css`; `style.css` is gone. AGENTS.md gains the cascade
rule and the map's three sheets.

**124. A wider selection ring in the node's own blue, grey trunks**
The tree map's `.selected` ring was still too quiet: a 2.5 px orange
border with a 1 px line and a 4 px halo, and its orange fought the blue
the selected node already wears. It is now the same blue as the node's
level (`--kin-sibling`): a 3 px border, a 2 px solid line and a 9 px
soft halo — the outline, the card and its neighbourhood read as one
colour. Roots get a light warm-grey fill by default (`#f1efec`) behind
their existing dark-grey border, so a trunk is distinguishable from its
children at a glance; a pinned root keeps its star wash.

Looking at the first screenshot showed every root painted **green** with
nothing selected, which hid both changes. The cause was older than this
edit: `childStems` filtered `n.parent === kinStem`, and with no selection
`kinStem` is null — so every root, whose parent is also null, counted as
"the focus's child" and took the green border and wash. It now returns
an empty set without a focus. `siblingStems` was already guarded, and
`parentStem`/`kin-self` compare against real stems, so children was the
only leak.

Verified by screenshots over CDP on a temp forest in four states —
nothing selected, a child selected, a root selected, an expanded root
selected — plus computed border/background/shadow for every card: grey
trunks, the pinned wash intact, red parent / green children / blue
siblings, and the wide blue ring on collapsed and open cards. Frontend
131/131, build clean (CSS 23.19 kB). TREE-VIEW.md's node-visuals and
kin-colour notes follow.

**123. The map's card is a component (Tier 3, part 6)**
`TreeView.vue` still drew every card inline: the head with the rename
input and the action buttons, the add-child line, the prose box, the
hint, the status chip and the pin star — six states and two editors in
one template, repeated for every node in the `v-for`. It moves to
`GraphNode.vue` (189 lines); the view keeps what is the map's business:
the geometry (`nodeStyle`), the state classes (drag, re-parent target,
kin, selection) and `data-stem`, which the fit and the drag both read.
The card is a renderer: it gets its node and the open payload, and emits
what the map then routes to the app.

The two editors are the shared `useLineEditor` machines, so the card
renders whichever one is open on its node and commits the name itself
(⏎, blur, esc); the header's add-root editor stays in the view, and the
one-at-a-time rule still lives in the machine's `siblings`.

That move exposed a second duty inside `useLineEditor`: it held the
input's template ref to focus it after opening, which only works while
the input is in the same component. Focusing is what the element does
when it appears, so it becomes `v-focus-on-open` (`focusOnOpen.js`):
focus, plus select-all for a rename. `useLineEditor` is now pure state
(57 → 48 lines), its three focus tests moved to the directive's, and the
directive defers to `nextTick` because a `v-model`'s own mounted hook
writes `el.value` afterwards and would collapse the selection to a caret
at the end — the one behavioural trap in the whole change, caught by the
CDP check that reads `selectionStart`.

Frontend 131/131, build clean (171.96 kB). Over CDP 32/32 on a temp
forest: the render contract (every card a `.graph-node` with
`data-stem`, roots classed, pinned star, todo chip, ghost chip, inline
position and width); click to select, click again to open, select
another to collapse, double-click to open with the prose focused; the
rename opening with the name preselected, esc cancelling, ⏎ committing
and clicking away committing; the `+` line focused and committing; prose
typing saved; the status chip rotating and the unwritten chip
materializing; the pin toggle unpinning in the DOM and the store; a
ctrl-drag re-parenting a card; and the ✕ confirming and deleting with
the stem gone from the forest and the parent's dash line. The same
script on the pre-refactor bundle is also 32/32.

Harness corrections, all assumptions of mine: a plain drag only places
a card — re-parenting needs ctrl (the UI's rule, not a regression); an
added child is a ghost until a status makes it real, and a ghost can be
neither re-parented nor deleted; a re-parent re-settles the whole map,
so a click at a measured centre must wait for the cards to stop (the map
had moved 100px between measuring and clicking); and
`GET /api/node/<missing>` answers 200 with an empty ghost payload, not
404, so "is it deleted" is a forest-and-parent question.

**122. One home for the map's keys and its force layout (Tier 3, part 5)**
`TreeView.vue` still carried two unrelated concerns. The first was the
keyboard: the forest walk (↑ to the parent, ↓ to the first child, ←/→
through siblings and around), Enter to open, Escape to close even from
the prose editor, Tab and Shift+Tab rotating the stars, Space deciding
between centring the selection and fitting the forest, the editable
guard, and the window listener that must stay silent while the map is
hidden. The second was the force layout: the simulation's construction,
the size-dependent collide and link forces an open box changes, the
first settle that ticks out before paint, the gentle reheat a later
payload gets, the pause a hidden view needs, and `build`'s rule that
known cards keep their spots and a newcomer spawns beside its parent.

They move to `useTreeKeyboard` (148 lines) and `useTreeSimulation`
(158). The view keeps the data — `simNodes`, `links`, the template that
draws them — and drops from 992 to 771 lines. The keyboard takes the
camera's `revealStem`/`focusStem`/`fitView` and the viewport, so the
walk still glides an off-screen target in; `ownsKeys` and `atFocus` leave
the view entirely. The simulation takes the payload and hands back
`build`, `boxResized`, `hide`, `show`, `stop`, `getSim`, with the view's
`emitRootPositions` as `onSettled` and its measure-and-fit as
`onFirstLayout`; the watchers now read `simulation.boxResized()` and
`simulation.show()` instead of reaching into the sim.

Frontend 131/131 and the build is clean. Over CDP 26/26 on a temp
forest with a three-child root, a grandchild, a second root, and two
stars: the whole walk including both wraps, Enter expanding and focusing
the prose, arrows typed in the editor not walking, Tab in the editor
jumping to the first star, Tab/Shift+Tab rotating collapsed, Escape
closing from the editor, a settled map not drifting, an expansion
re-settling the neighbours, a hidden map freezing, the return keeping
the open box and its 1:1 camera without a reshuffle, and a captured
child landing near its parent while the known cards stay put. The same
script on the pre-refactor bundle is also 26/26, with identical numbers.

Three harness corrections, all mine: a collapse's reheat runs about four
seconds, so "idle" now waits for the cards to stop moving instead of
sleeping a fixed 500 ms; "classic" is the node page, so returning is
"show this node on the tree map", not the map header's toggle (which is
zero-sized while hidden — `clickButton` now refuses a boxless button);
and `POST /api/capture` without a status only appends a dash line, so
the new-card check asks for `status: 'todo'` to materialize the file.

**121. One home for the tree map's camera (Tier 3, part 4)**
`TreeView.vue` still held the camera inline on top of `usePanZoom`'s pure
transform: the glide cancel that a drag or a direct move must pre-empt,
the wheel handler, the zoom buttons, fit and 1:1 reset, the first-paint
fit, centring a node or the open box, the reveal that nudges a
keyboard-jump target back on screen, and the `fitted` latch that keeps a
payload from yanking the camera back to the overview. That is one
concern, so it moves to `useTreeCamera`; the view drops to 992 lines.

The composable composes `usePanZoom` rather than replacing it, and takes
what only the view knows: the surface (wheel coordinates), the viewport,
the nodes, the expanded and selected stems, reduced motion, and three
box readers — `boxes()` for the fit, `boxFor(stem)` for the reveal, and
`measureBoxes()` because a card's height is what the browser rendered,
not a guess. It returns the camera plus every deliberate move:
`pan`/`zoomAtPoint` (glide-cancelling), `onWheel`, `zoomBy`, `fitView`,
`resetView`, `focusStem`/`focusExpanded`/`focusSelected`, `revealStem`,
`maybeFit`, and `stopGlide` for the drag.

One measured box now has a name (`boxFor`), so the reveal's arithmetic —
world position, width, the measured height when there is one — is one
small function instead of a block inside it.

Frontend 131/131 (no new unit tests: the camera's pure math is already
`usePanZoom`'s and pinned; this is its policy over the DOM). Over CDP
17/17 on a temp forest with two spaced roots: the first paint fits every
card on screen; 1:1 resets to exactly 1; the buttons and the wheel zoom;
a background double-click fits again; opening a box centres it at 1:1 to
within 4px; the wheel over the prose leaves the camera alone; Space on a
focused box fits, on an unfocused selection centres it; and at 3.8× a
sibling root is off screen until → reveals it by panning with the zoom
untouched. The same script on the pre-refactor bundle is also 17/17.

**120. One home for the tree map's pointer gestures (Tier 3, part 3)**
`TreeView.vue` (1365 lines) still carried the map's whole pointer machine
inline: the background pan, the card drag with its click slop and
placement pin, the Ctrl/⌘ re-parent drag with target detection and a
frozen layout, the edge pan that carries the card while the map moves,
and the two latches that tell a card handler "this click is the tail of a
drag" or "this click just committed the rename". That is one concern, so
it moves to `useTreeDrag`; the view drops to 1090 lines.

The composable takes the DOM and data it works over (`surface`, `camera`,
`simNodes`, `getSim`), the callbacks it must fire (`pan`,
`stopCameraGlide`, `onReparent`, `onPlace`, `onBackgroundClick`), and the
two questions only the view can answer (`isRenaming(stem)`,
`isPinned(node)`). It returns the refs the template paints (`panning`,
`draggingStem`, the re-parent target trio) and the pointer handlers.

The two click latches collapse into one call: `consumedByGesture(stem)`
answers "swallow this click" for all three card handlers (title, click,
double-click), so the order of the two rules — drag tail before rename
commit — has one home instead of three.

Two small consolidations fell out: the camera glide's cancel is now
`stopCameraGlide()`, used by pan, zoom, fit, reset, animate, the drag and
unmount (six literal `cancelAnimationFrame(cameraRaf)` calls before), and
the composable's `stop()` is what unmount calls for the edge-pan frame —
the literal `stopEdgePan()` was left behind by the move, and neither the
build nor the CDP run unmounts, so only reading the diff caught it.

Frontend 131/131 (no new unit tests: the gesture machine is DOM work, and
its pure parts — `canReparent`, `movedBeyond`, `toWorld` — were already
pinned). Over CDP 20/20 on a temp forest: the background pans and a
background click clears the selection; a card drag moves it, produces a
real click and that click neither selects nor opens; the dropped root
position is persisted; an illegal Ctrl-drop (onto its own child) shows the
refusal and changes nothing; a legal Ctrl-drop re-parents (`alpha` under
`beta`, the map showing the new stem); the click that blurs a rename
commits it and leaves the box open. The same script on the pre-refactor
bundle is also 20/20.

**119. One home for the automatic syncs (Tier 3, part 2)**
`main.py` (576 lines) carried the quiet sync runtime inline: the settle
timer every edit pushes back, the close timer a returning tab cancels,
the shutdown sync, the leave sync against a snapshot of the forest being
switched away from, the launch pull, the periodic fetch, the
one-sync-at-a-time lock shared with the explicit routes, and the last
result the settings page reads. That is one concern, so it moves to
`sync_runtime.py` as `AutoSync`; `main.py` drops to 466 lines — the
store, the routes, the watcher, and the WebSocket.

`AutoSync` takes the store and the broadcast, owns its timers, jobs and
lock, and exposes triggers rather than internals: `start` (pull +
fetch), `stop` (no more timers, one last sync), `schedule_settle`,
`cancel_settle`, `schedule_close`, `cancel_close`, `leave(settings_file)`,
`run(trigger, target)`, `forget_result`. `leave` builds the
`SnapshotStore` itself, so the order that matters — snapshot **before**
`set_nodes_dir` — is inside the class, where main can no longer get it
wrong. The explicit sync and reset routes share `auto.lock`; the status
route reads `auto.result`.

The delay constants moved with the syncs, so the three tests that shrink
`SETTLE_DELAY`/`CLOSE_GRACE` now patch `keeping_track.sync_runtime` —
patching the module that owns the code, as with `locations`. Backend 255
passed with the same 6 platform-specific failures; the settle, close,
shutdown, leave, toggle and status tests all exercise the moved code
through the real API.

**118. `store.py` keeps the forest's files, not its state (Tier 3, part 1)**
`store.py` (1379 lines) was two responsibilities under one roof: the
forest's files (paths, dash-line surgery, prose, moves, orphans, the zip)
and the app's state — `settings.json`, the forests list, each forest's
last position, remote, pinned stems, tree layout and preferences. The
second half also dragged in the platform work: WSL/Windows spellings of a
path and the OS file manager. So it split three ways:

- `state.py` — `ForestState`: `_read_state`/`_write_state`, `_current`,
  `_dir_key`, `_ensure_entry`, `get_state`/`set_state`, the preferences,
  the remote, the emphasis and root-position writers, `set_nodes_dir`,
  `remove_forest`, plus `PREFERENCE_DEFAULTS` and `snap_emphasis`.
- `locations.py` — `ForestLocations`: `_wsl_distro`, `_windows_dir`,
  `_plain_dir`, `resolve_dir`, and `open_dir` with its Explorer/PowerShell
  focus dance.
- `store.py` — 1379 → 941 lines: the forest's files only. `roots`,
  `forest_payload`, `orphans`, `sweep` and `promote_orphan` stay: they
  blindly walk the forest's files.

`Store` inherits both mixins, so every public call site is unchanged; the
seam is internal. Mixins, not composition, because the only non-public
callers are tests (`_plain_dir`, `_read_state`, `_write_state`) — moving
the state into a `self.state = ForestState(...)` object would churn ~35
call sites in `main.py` for no behavioural gain. `SnapshotStore` still
overrides `_current`, which the MRO resolves as before. `PREFERENCE_DEFAULTS`
moved with its meaning: `main.py` imports it from `.state` (the `PUT
/api/preferences/{key}` whitelist), and `PREFERENCE_KEYS = tuple(...)`
already derived it rather than repeating the names.

The tests that patch platform modules (`sys.platform`, `shutil.which`,
`subprocess.Popen`, `Path`) now patch `keeping_track.locations` — the
module that owns those calls — which is what they were reaching for.
Backend 255 passed with the same 6 platform-specific failures as before
the split (3 Explorer focus tests, 2 case-only-rename, 1 WSL spelling),
proving the move is behaviour-preserving. `/api` re-checked live after a
server restart: state, home, forest, orphans, sync status, a preference
write and a tree-positions write all 200.

**117. One home for the node page's family panel (Tier 2, part 3)**
`NodePage.vue` (583 lines) still carried the family panel inline: the
collapsed-until-hovered strip and its close latch, the scroll choreography
that reveals the capture when the panel opens (after the 0.18s grid
transition) and puts the prose back when it closes, the keyboard walk over
the cards, and the archived peek with its reload-on-un-archive. That is one
concern — the panel — so it now lives in `useFamilyPanel`, and `NodePage`
drops to 342 lines of template plus the menu, the status row and the prose
drop target.

The walk's arithmetic moved to `src/familyWalk.js` — `groupCards` (a
wrapping grid's visual rows), `verticalStep` (keep the column, clamp it to a
shorter row, leave the list from the top, stay at the bottom) and
`horizontalStep` (wrap, and start at the first card from either key). It is
pure, so it is the part tests can pin without a DOM; the composable is the
DOM and the state around it.

Two subtle behaviours were kept deliberately, not simplified away: the
vertical walk starts from the **focused** card (a chip rotate focuses its
card without touching the walked index), while ←/→ and ⏎ use the walked
index. The panel is opened by drag without the reveal scroll, because the
pointer is committed to its drop.

Frontend 131/131 (16 new `familyWalk` tests; dropping the column clamp fails
two of them, dropping the top-edge exit fails the first-row test). Over CDP
16/16 on a temp forest: collapsed at start, hover opens, ↑ closes before it
navigates and a closed ↑ navigates, ArrowDown opens on the first card, → then
⏎ lands on that child, the peek names and lists the archived card, the
capture box adds a child, and the pinned-open preference turns ↑ into
navigation. The same script on the pre-refactor bundle is also 16/16 —
behaviour preserved, as a pure move should be.

**116. A saved position never outlives its note**
The app reopens where you were: `last_position` is opened on mount, after a
forest switch, and when another tab navigates. Opening a missing stem
materializes it (the ghost rule), so a saved position that outlived its note —
deleted or renamed elsewhere — was **reopened into an empty file no dash line
declares**, an orphan, on every load. The tree's own close path made it
likelier: when the box's stem vanished from a broadcast the box closed but the
dead position stayed in settings.

`src/position.js` now holds the rule: `livePosition(stem)` asks the server
whether the note is still there, passes a live stem through, and forgets a dead
one (`setState(null)`); the caller decides where to go instead. All three
reopen sites go through it, and the tree's delete-elsewhere close forgets the
position as it closes the box. The ghost rule is untouched: a dash line's
ghost still materializes when you open it.

Frontend 115/115 (3 new tests: a live stem passes through unchanged, a dead one
returns null and is forgotten, no position asks nothing; the always-reopen
mutation fails exactly the dead-position test).

Verified over CDP (11/11, two runs): a dead position lands on home (classic)
and on the map (tree) with no file invented and `last_position` cleared, a live
position still reopens its node and is kept, and a declared ghost still
materializes on click. The same script against the pre-fix bundle scores 6/11 —
it opens the invented node page and leaves the dead position in place — so the
check discriminates. The forest-switch site uses the same helper.

**115. A corrected dash line no longer strands its neighbour (where the orphan came from)**
An orphan `mystuff_test` appeared in the forest: an empty file no dash line
declares. The filesystem said which edit made it — `mystuff_testing1.txt`
was born 10:15:07 but its ctime moved at 10:15:33 (renamed), the orphan was
born 10:15:23 and never touched, and the parent `mystuff.txt` was rewritten
at 10:15:33. So one save renamed `testing` → `testing1` and dropped a
neighbouring `- test` line, leaving that child's file behind.

`diff_dash_lines` pairs renames inside a `replace` opcode by taking
`min(old, new)` names: `["testing", "test"] → ["testing1"]` pairs the first
and silently discards the second — it is neither a rename nor a deletion, so
`write_prose` never removes its file. The prose save reported nothing to
confirm, and the child's file became an orphan the map cannot show. Correcting
a name over a neighbouring line is enough to trigger it, which is why it
recurs.

The unpaired old names are now deletions when they are genuinely absent from
the new prose — the same guard the `delete` branch already uses, so a line
that merely moved is still not deleted. The preview endpoint returns the same
plan, so the existing "you removed the subnode line(s)" confirm now names the
stranded child before the save lands.

Regression test: `["testing", "test"] → ["testing1"]` renames the first and
deletes the second, `orphans() == []`. Backend 255 passed (the six known
platform failures unchanged; nothing else touched).

**114. One home for the map's edits (Tier 2, part 2)**
`App.vue` carried the tree map's seven edits inline — add a child, add a
root, rename in place, re-parent by drag, delete a card, and the header's
two bulk actions — together with the `repointing` counter that keeps a
rename or re-parent from reading its own broadcast as a deletion. The
edits are one responsibility and the counter belongs to them, so both now
live in `useTreeMapActions`.

The boundary is the map's *edits*, not its navigation: `expandInTree`,
`collapseInTree` and `showOnMap` stay in `App.vue`, and so does `makeTodo`,
which classic cards and the map's ghosts share. The composable reports
`repointing` back (the same shape as `dirty` from `useProseSave`), because
the reader is `refresh()` — the websocket branch that decides whether an
absent stem means "deleted elsewhere".

Nothing about the behaviour moved: the same `flushSave`-before-write
ordering, the same `followMovedStem` re-pointing, the same `dirty` guard.
`App.vue` drops three imports (`followMovedStem`, `archiveDoneChildren`,
`deleteArchivedChildren`) and its top-level `repointing` ref.

Frontend 112/112 (13 new tests). The counter is tested as a counter, not a
flag — overlapping rename and re-parent, each landing in turn — and the
open-box rules cover re-pointing on the renamed stem, a descendant's box
following, pending prose never clobbered, a deletion of the open node
closing the box and of another node leaving it, a declined confirm writing
nothing, and the two bulk actions refreshing only when they changed
something. Two mutations confirm the tests bite: `repointing.value += 1`
reduced to `= 1` fails exactly the overlapping-moves test, and dropping
`dirty.value` from the guard fails exactly the prose test.

Verified over CDP (11/11): the header's `+` adds a root, the expanded
card's `+` adds a child, a rename leaves the box open on the new stem with
its child following, a real Ctrl-drag re-parent moves `Alfa` under `Omega`
with the box following to `Omega_Alfa` (its two children included), a
declined `confirm` keeps the card, and the ✕ deletes it and closes the
box. The map's ✕ is `.node-del` and exists only on the expanded card, so
the deleted card is always the open one. Automated drags need a real
window: `Emulation.setDeviceMetricsOverride` changes `innerWidth` but
leaves hit-testing at the launch size, so a synthetic press past that
clamp resolves to `<html>` and no drag ever starts.

**113. An interrupted navigation is not a failure**
`withTransition` called `document.startViewTransition` and dropped the
promise it returns, so navigating again before the cross-fade had settled
logged `AbortError: Transition was skipped` as an unhandled rejection.
Two card clicks in one task reproduce it every time — a superseded
transition is skipped and the browser rejects one of its promises.

The first fix guarded the wrong promise. Measuring it in Chrome 158 (start
a transition, start another immediately, watch both) showed the split: the
superseded transition's **`ready`** rejects with AbortError while its
`finished` still fulfils. Guarding `finished` alone changed nothing; the
noise is `ready`. `withTransition` now settles both, ignoring only an
`AbortError` and rethrowing anything else, so an update callback that threw
(or an unexpected start failure) still rejects the returned promise — which
callers ignore, leaving it loud.

`withTransition` moved to `src/viewTransition.js`: it is its own concern,
App.vue drops the `nextTick` import with it, and the rule is now testable
without a component harness. Six tests: the no-API path, the update running
inside the callback, `ready` aborting (the real shape) and both aborting
quietly, and a real error on either promise still surfacing.

Verified over CDP: two card clicks in one task, three rounds each —
**pre-fix 3 and 4 unhandled rejections**, counted per round; **fixed 0 and
0**, with the same final node either way. Six further runs of the
30ms-apart card-then-settings interruption were clean, and every interrupted
navigation still landed. Frontend 97/97.

**112. One home for the per-forest preferences (Tier 2, part 1)**
`App.vue` listed the same nine per-forest fields three times: as refs, as
a toggle table, and in the startup hydration — plus a fourth, partial copy
in the forest switch. That fourth copy was wrong. `leaveSettings`'s
`dirSwitched` branch restored the position, `tree_view`, the root
placements and the focus strength, but left the six booleans on the forest
just left. The backend had already switched (so a forest opening cards
with archived shown handed back archived children inline) while `App.vue`
still said `hideArchived`, so the node page showed that archived child
inline *and* kept the "N archived" peek for it; the capture hint and every
settings switch showed the old forest's values too. It only healed on a
reload.

`usePreferences` now owns the nine fields plus everything that acts on
them. The load-bearing part is one table, `booleanRefs` (server preference
name → ref): `applyState(state)` walks it, and the toggle factory is built
from it, so `onMounted` and the forest switch share a single hydration and
a new preference is one line rather than a ref, a toggle and two lists
that drift. The toggles are keyed by the server's names, so the settings
template binds `toggles.hide_archived` and there are no six near-identical
wrappers. `setTreeView` holds the explicit `tree_view` writes (the mode
toggle and the ← classic / ↗ map paths) and returns what the server
stored; the map's `saveRootPositions` / `saveTreeEmphasis` moved in.
`openClassicFromTree` goes through `loud` now, so a failed preference write
alerts instead of escaping as an unhandled rejection.

The refs start `false`: the defaults are the backend's `PREFERENCE_DEFAULTS`
and arrive with the first `/api/state`, so there is no second copy of them
here. The old `autoSync = ref(true)` was a snapshot of one of those
defaults; the pre-hydration paint is HomeView, which never reads them.

Verified: frontend 91/91 (10 new tests — hydration from one payload, the
fallbacks, that a partial payload *clears* fields rather than carrying them
over, the toggle table's keys, adopting the server's answer over the local
flip, and the loud failure path). Over CDP with two temp forests that
disagree on `hide_archived` and `capture_todo`, 17/17: each forest's hint
text, peek and switches are its own, switching back restores the first
forest's values (not defaults), and flipping a switch persists and reaches
the view. The same script against the old build scores 11/15 — hint stuck
on todo, peek stuck open, both switches reading the previous forest — which
is the bug, and its "archived child listed inline" check passes there while
the peek is *also* open. A second run covers the two rewired `tree_view`
paths (the seg toggle and the map's ↗): 5/5.

One pre-existing issue surfaced by the run, not fixed: `withTransition`
ignores `startViewTransition`'s promise, so navigating twice inside the
160ms animation logs `AbortError: Transition was skipped`. Reproduced with
two bare calls in the page, so it is the call shape at HEAD, not this
refactor; the update callback still runs, so the view is correct. The fix
is two lines (catch `finished`'s `AbortError`, leave `updateCallbackDone`
unhandled so real failures stay loud).

**111. The open box survives its own rename**
The map's rename closed the box it was renaming. The cause was a race
between the action and its own broadcast: `api.rename` makes the backend
broadcast *before* the response, so `refresh()` (tree branch) refetched the
map while `node` still held the old stem, found that stem absent, and read
it as "deleted elsewhere: the box closes" — after which `renameTreeNode`'s
`node.value?.stem === stem` guard was false and the box stayed shut. The
same request order made `reparentNode` flicker: the broadcast closed the
box, then the action reopened it at the new stem.

`App.vue` now counts stem moves in flight (`repointing`) for the map's two
cascading actions, and `refresh()` skips the deletion verdict while any is
running — that absence is the action's own doing, and the action re-points
the box when it lands. Rename uses `followMovedStem` like the re-parent
does, so a descendant's box would follow too, and it keeps the `dirty`
guard so pending prose is never clobbered. A deletion elsewhere still
closes the box, which is the behaviour the guard must not swallow.

Verified over CDP (10/10): rename → box open on `Alfa` with its prose and
`last_position` updated; a real ⌘/Ctrl re-parent gesture on the open node →
box open on `Omega_Beta` with its prose; then deleting that node from
another client → the box closes. Run against the pre-fix build, the same
script reports the rename case as `{stem: null, open: false}`, so the check
genuinely discriminates. Frontend 81/81, backend untouched.

**110. Tier 1: one line editor, one status list, one key-ownership rule**
The three code-quality fixes that were cheap and safe after the audit.

- **One line editor.** `TreeView` had three copies of the same state machine
  — add a child on an expanded card, add a root in the header, rename the
  expanded title in place — each with its own `stem`/`name`/`input` trio and
  a web of cross-cancels. `useLineEditor(input, { select })` is the machine:
  `open`, `focus` (straight into typing, preselecting for a rename), `cancel`,
  and `submit(commit)`. The rule that `⏎` with an empty name leaves the editor
  open (esc is the way out) now lives in one place, as does "close before
  committing", which is what stops the input's own blur from re-submitting a
  name the commit already sent. TreeView's editor block drops from ~140 lines
  to ~40, and each call site is one line: `addChild.open(n.stem)`.

  "One editor at a time" is now structural, not a list of cross-cancels: the
  three share an `editors` group and `open` cancels the others (skipping
  itself). Building it proved the point — the old hand-written cross-cancels
  looked complete but left two inputs on screen in the add-root-while-renaming
  case, which the CDP run caught. Both directions are now covered.
- **One status list.** `status.js` exports `STATUS_ORDER` and the node page's
  status row walks it; the literal array in the template was the third copy
  of the vocabulary and the only one that would have missed a new status.
- **One key-ownership rule.** `useKeyboard` gains `ownsKeys(target)` — one
  selector for "this element or an ancestor owns the key" (typing plus the
  map's card buttons), replacing the inline `closest('input, textarea,
  select, button, [contenteditable]')` in `TreeView`. `isEditable` stays the
  narrower typing question, because the family panel deliberately treats a
  click-granted button focus as "not typing" and lets the hover close.
- Free cleanups: `useForestGraph` no longer keeps a `roots` list nothing
  read, and `store._child_summary` is now the one read of a node's direct
  children (visible rows *and* the preference-blind done/archived counts),
  so `forest_payload` no longer re-implements the hide-and-count loop.

Verified: frontend 81/81 (9 new `useLineEditor` tests, two of them for the
group rule), backend 254 passed with the same 6 macOS platform failures.
Over CDP on a temp forest, all three editors add/rename/cancel/close
correctly (17/17: esc, empty-`⏎`, both exclusivity directions, and arrows
being ignored on a focused card button while still navigating from a
focused card), and the node page's status row still reads
`todo, doing, done, archived, —`.

One pre-existing quirk noticed, not fixed: renaming the node whose box is
open closes the box. The rename's broadcast refreshes the map before
`renameTreeNode` can re-point `node` at the new stem, so the "the open box
follows to the new stem" comment loses the race. Same in the old code —
worth a follow-up of its own.

**109. One home per meaning: the child walk, the preference keys, the payload fields, the palette**
An audit of the tree for oversized files, natural responsibility splits and
multiple sources of truth. The files are not bloated for no reason — the
sections marked in the code are real responsibilities — but four pieces of
same-knowledge had drifted, and three of them were observable bugs:

- **One child walk.** The rule — list the dash lines, collapse
  case-duplicates by `forest.identity`, read each status, optionally hide
  archived — existed in nine places with two different answers. A classic card counted
  `len(child_names) - n_hidden` (no dedupe) while its dots came from a
  deduping walk, so `- A / - a / - B` showed **3 children and 2 dots** on the
  same card; the archived peek listed the same file twice; and
  `subtree_size` walked duplicate lines twice, so a delete confirm could say
  **5 nodes while delete removed 3**. `store.py` now has `_child_stems`,
  `_child_rows` (a `ChildRow` tuple), `_visible_child_rows` and `_card`, and
  `read_node`, `roots`, `forest_payload`, `archived_children`,
  `delete_archived_children`, `subtree_size`, `_delete_subtree_files` and
  `orphans` all build on them. The card's count and its dots now come from
  one list, so they cannot disagree. Four regression tests pin the drift
  down, including the exact-duplicate and case-duplicate cases.
- **One preference list.** `main.PREFERENCE_KEYS` was a byte-for-byte copy
  of `store.PREFERENCE_DEFAULTS`. It is now `tuple(PREFERENCE_DEFAULTS)`, so
  a new preference is declared once.
- **One payload field list.** The map's ten fields were re-listed by hand in
  `TreeView.build`'s clone and in `sameForest`. `layout.js` exports
  `NODE_FIELDS`; `sameForest` compares it and `build` takes the payload whole
  (`Object.assign(prev, n)`), so a new field cannot reach two of the three
  and silently miss the others.
- **One palette.** The same dozen colours were hand-typed up to six times
  (`#c04b42`/`#fdf3f1` danger, `#33754a`/`#ecf7f0` ok, `#fff8e1`/`#d8b870`
  pinned, …). `:root` now carries `--danger`, `--ok`, `--warn`, `--star`,
  `--kin-sibling` and their tints; every literal is gone from the rules.

Verified: backend 254 passed (4 new, the same 6 macOS platform failures),
frontend 72/72 and the build. Over CDP against a temp forest, all six
computed colours are byte-identical to before (pinned border/wash, star,
kin red/green/blue), Beta's card on Alpha's page says "2 direct children"
with exactly 2 dots although its prose names Delta twice, and the API-level
drift checks (card, dots, page, map, peek, subtree-vs-delete) agree.

The audit's larger findings were deliberately left for later: TreeView's
editor/drag/camera/keyboard seams, `store.py`'s app-state half, `App.vue`'s
map actions and preferences, `main.py`'s auto-sync runtime, and the CSS
file split. The duplication that is genuine variation (per-endpoint
broadcast stems, per-view bulk titles, `subtree_size` as the read-only twin
of `_delete_subtree_files`) stays per-site on purpose.

**108. v0.8.0**
The tree map's interaction layer rounds out. Since v0.7.0 the header gained the classic
bulk actions for the selected node (`archive done` / `delete archived`, direct children
only), the focus slider became **five discrete stops** (off, quarters, full) with a
visible tick per stop and the **middle** as default, **Tab / Shift+Tab** now rotate the
selection through the pinned notes in map order without expanding them, and **Space**
fits the forest unless the selected node already sits centred at 1:1 (checked within 2 px
and a 0.005 zoom slop), in which case it zooms out; a lower-right target button focuses
the selection on demand. The kin colouring grew a level: siblings are blue and the
selected or expanded node wears the same blue under its orange selection ring, with the
parent still red and children green. All of it is covered by CDP runs and 72 frontend
tests; the backend suite stays at 250 passed (the same 6 macOS platform failures).
Tagged `v0.8.0`.

**107. The selected node takes the level's blue itself**
Siblings were blue but the selected node stayed white under its orange ring, which broke
the level into "me" and "my peers". The focused node — selected or expanded — now wears
`kin-self`, the same blue border `#5b86c9` and wash `#eef3fc` as its siblings, with the
accent **selection ring still on top** (the one-pixel orange ring plus its soft glow), so
selection stays unmistakable. It applies to every focused node, roots included; other
roots are still not painted, since separate trees are not treated as siblings. The class
rides on `kinStem` (selected or expanded), so it needs no extra state. Verified over CDP
on the seven-node forest: the selected middle node is blue itself and exactly the same
computed blue as its siblings while the orange shadow remains; a selected root is blue
with green children and the other root plain; an only child is blue with its red parent;
an expanded node keeps the blue under its lift — **9/9 checks**. Frontend 72/72; backend
untouched.

**106. Siblings join the kin colours, in blue**
The map's relation colours covered the immediate parent (red) and children (green);
siblings were unmarked. Now the **other children of the same parent** take blue —
border `#5b86c9`, wash `#eef3fc`, class `kin-sibling` — computed beside the parent and
child sets in `TreeView.vue` (`siblingStems`, excluding the selected node). Roots still
have no siblings: each root is its own tree, so selecting one does not paint every other
root blue. The colour is relation only; siblings remain **2 tree hops** for the focus
fade, so they still recede slightly with the slider — the blue marks the relation, hop
distance still decides size (recorded in TREE-VIEW.md). Verified over CDP on a
seven-node forest: selecting a middle node gives red parent, green child and both
siblings blue with the exact computed washes; the selected card wears none; a selected
root colours only its children and another root stays plain; the second tree behaves
alone; a leaf shows only its red parent — **10/10 checks**. Frontend 72/72; backend
untouched.

**105. Space decides from the camera, not from a toggle flag**
Space's fit/focus alternation was remembering its own previous press (`focusedStem`),
which went stale whenever the camera moved in another way. It now asks the camera:
`atFocus(camera, point, viewport)` (usePanZoom.js) is true when the node sits within
**2 px** of the viewport centre at **1:1** with a **0.005** zoom slop. Space fits when
that holds and focuses otherwise, so an open box that already arrived at 1:1, a zoom
left a hair off centre, or any other camera origin reads correctly without bookkeeping.
The stale-state clears and `focusedStem` are gone; the direct-move animation cancels
stay. With no selection Space still only ever fits, and the lower-right target button
is unchanged. Verified over CDP against a six-node forest: after focusing, a tiny wheel
zoom (`k = 1.0015`, still centred) makes Space fit, a real zoom (`k = 0.970`) makes it
focus, a 7 px pan makes it re-centre, opening a box focuses and the next Space (after
blurring the prose) fits, and no-selection presses still fit and never focus —
**18/18 checks**. Five new pure `atFocus` tests cover the exact centre, drift inside
and outside the pixel/zoom bounds, a zero viewport, and caller-tightened bounds.
Frontend **72/72**; backend untouched.

**104. Space toggles a node's 1:1 focus with the whole-forest fit**
Space on the tree map now alternates between two cameras: with a node selected, the
first press centres it at **100 %** (`centerOn(point, viewport, 1)`, the same move that
opening a box makes) and the next fits the whole forest; subsequent presses toggle the
same way. With **no selection** there is no focus to toggle, so every press simply
fits — the second stroke changes nothing. The lower-right controls gained a matching
**focus selected** button (the ◎ target): it does the same centring, is disabled while
nothing is selected, and arms the same toggle. The toggle's memory is `focusedStem`,
set by any 1:1 focus — Space, the button, or expanding/returning to an open box — and
cleared by every user camera move (pan, wheel/zoom, fit, reset, a reveal that has to
shift, a completed card drag); direct moves also cancel an in-flight glide so the two
cannot fight over the camera. Focus and fit share the existing `fitView` / `centerOn`
paths, and the Space branch sits behind the editable guard, so the prose editor keeps
Space as typing. Verified over CDP against a six-node forest: no-selection fits are
byte-identical across presses, Space centres the selection at `k = 1` with the card
centre 0.01 px from the viewport centre, the next press restores the fit zoom
(`k = 1.311`), a third focuses again, a wheel zoom makes the following Space focus
(rather than fit), selecting another node focuses that node, the button focuses and
arms the toggle, clearing the selection disables it, and Space in the open prose editor
is not prevented — **18/18 checks**. Frontend 67/67; backend untouched.

**103. Tab walks the map's starred notes**
Tab on the tree map now jumps the selection through the **pinned notes** in the map's
own payload order (Tab forward, Shift+Tab backward, cyclic). The rotation is one pure
function, `nextStarred(stems, current, direction)` in `graph/starred.js`: no star
selected (or a non-star selected) starts at the first star forward / the last one
backward, and a single star stays put. The view feeds it `simNodes.filter(n =>
n.pinned)`, not the home pinned list's manual order — the payload carries only a
`pinned` flag. Each jump reuses `moveKeyboardSelection`, so it collapses any open box
and glides an off-screen target into view exactly like the arrows; when the target is
the box that is already open (the one-star case), the view emits the collapse itself.
Because expanding a note focuses its prose textarea, that editor hands Tab to the star
walk while every other input (rename, add child, the slider) keeps native Tab; with no
stars at all, Tab is not captured. Known trade-off, recorded in TREE-VIEW.md: while
stars exist, keyboard-only users cannot Tab to the header controls. Verified over CDP
against a forest copy with the real five pins: no-selection and non-star starts, both
directions, a full cycle, expansion collapsing, the prose-editor path, a flung-away
star gliding back into view (card centre off screen at x ≈ −1075 → on screen at
x ≈ 703 after Tab), the lone-star collapse, and no-star Tab staying native — **19/19
checks**. Frontend 67/67 (five new `nextStarred` tests), backend untouched.

**102. The focus slider starts in the middle, and its five stops are visible**
The default drops from the fourth stop (0.75) to the middle one (**0.5**): a visible
focus that leaves the map readable. Both homes move together —
`DEFAULT_EMPHASIS` (proximity.js) and `TREE_EMPHASIS_DEFAULT` (store.py) — and the
backend tests' expectations follow. The slider also **shows where it can land**: five
notches under the track, one per stop. A native `datalist` was tried first, but Blink
only draws its ticks and Safari/Firefox draw none, so the marks are ours: a
`.near-ticks` row spanning the thumb's travel, inset by half a thumb (the input's UA
margin is zeroed so the 104 px width is the travel's own). The 2 px notches sit just
below the track, out of the thumb's way, in the palette's beige (`#d3c3ae`) — so they
read the same in every browser and the thumb hides the stop it is on. Verified over CDP
by pixel measurement: with the slider at 0 the thumb's centre is 1122.75 px and the
first notch's centre 1122.63 px (0.12 px apart), at 1 the pair is 1210.75 / 1210.63 —
the notches are exactly on the reachable positions. The slider opens at the middle
notch (0.5) and still snaps on the server. Backend 250 passed (same 6 macOS failures),
frontend 62/62.

**101. The focus slider has five positions, not a continuum**
A continuous 0..1 slider let the map sit at any in-between strength, which made the
setting hard to describe or return to. It now has **five stops** — off, 0.25, 0.5, 0.75
and the full curve at 1 — so `EMPHASIS_STEP = 0.25` (proximity.js) drives the range's
`step`, and the default moves from 0.7 to **0.75**, the fourth stop. The stop set has one
home per side: the view's step attribute on the frontend, and `snap_emphasis` on the
backend, which rounds any stored or asked value to the nearest quarter and clamps — so a
hand-edited state file or an old 0.7 lands on 0.75 instead of breaking the slider, and
the API answers with the stop it actually stored. Verified over CDP against a forest
copy: the input reports `min 0 max 1 step 0.25` and opens at 0.75; each of the five stops
round-trips through the UI, persists and paints exactly its curve; an in-between ask
(0.6) snaps to 0.5 in the UI and on disk, and `PUT 0.35` answers 0.25; a reload restores
the saved stop. Backend tests now cover the snapping (0.35 → 0.25, 0.6 → 0.5, 0.9 → 1,
4 → 1, −2 → 0, a stored 0.7 read back as 0.75); frontend tests pin the five stops and
that the default is one of them. Backend 250 passed (same 6 macOS failures), frontend
62/62.

**100. The map header carries the classic bulk actions, aimed at the selection**
`archive done` and `delete archived` were node-page-only; the map now offers both beside
the focus slider, acting on the **selected** node's direct children. The wording, the
confirm and the endpoints were already one meaning in `useTreeActions`, so they moved to
`bulkStatus.js` (`archiveDoneChildren`, `deleteArchivedChildren`) and the classic status
row calls the same functions — the views only decide what to re-read (the node page
reloads the node, the map refreshes the forest). Each button appears only when the
selected card has such children, and the counts are **preference-blind**: the payload's
new `n_done` / `n_archived` (store.py counts direct children by status before the
`hide_archived` filter) let a hidden archived child still be deleted from the map. The
delete flushes pending prose first, since it rewrites dash lines. Two stale-copy bugs
surfaced while verifying: `build()` copies a payload node's fields onto the existing
sim node and `sameForest()` compares them — both needed the new counts, or the buttons
kept yesterday's numbers until a reload. Verified over CDP on a controlled forest: no
selection → no buttons; selecting the parent shows `archive done (2)` and
`delete archived (1)`; archive-done moves them across to `delete archived (3)` (the
archived children are off the map but counted); the confirm names all three, and
accepting leaves only the live child, the dash lines gone and the server's archived list
empty; a childless card offers neither; the classic status row still shows and performs
the same action. The header also gained a narrow-window fix — the brand keeps its name
and the controls wrap instead of running off the right edge (620 px: no overflow, ⚙
visible). Backend 250 passed (same 6 macOS failures); frontend 60/60.

**99. v0.7.0**
The tree map ships. Since v0.6.0 the forest became a pannable, zoomable map of cards
(`fa62687` onward) and then grew into the place the work happens: content-sized cards
with a prose hint, an unwritten chip that materializes as a todo, in-place rename with
auto-suffix on a clash, status chips that rotate (right-click steps back), **+ child**
and **✕**, the boxed **↗** leading the action row, Ctrl/⌘-drag re-parenting with the
layout frozen mid-drag, and pinned cards. Selection is separate from expansion; the
selected or open node's kin are washed red and green, the map recedes from the
selection on a per-forest **focus** slider whose farthest cards and edges fade to a
ghost, faded cards stay fully opaque, keyboard arrows walk the forest and glide an
off-screen card into view, and the layout, camera and focus strength survive the
session (positions and focus persist per forest; the camera is disposable). Tagged
`v0.7.0`.

**98. Arrow navigation brings the card it lands on into view**
Keyboard walking could select a card the camera had left off screen — the ring moved,
the map did not, so the user had to find it. `revealShift` (pure, in `usePanZoom.js`)
now answers the question "how far must the camera slide, without re-zooming, to show
this box?": a box wholly off screen is centred (that is where the eye lands), one merely
clipped at an edge is nudged 40 px clear (the surrounding map keeps its place), and a box
already in view asks for no move at all — so stepping between two visible cards never
makes the map swim. `TreeView` calls `revealStem` after every keyboard selection, using
the same measured box the fit uses, and glides through the existing `animateCamera`
(260 ms; a reduced-motion user gets the jump). Verified over CDP at ~2× zoom on a forest
copy: 18 arrow steps, of which 12 targets were wholly off screen — each panned in and
landed centred — 6 were visible and moved the camera by 0 px, no step changed the zoom,
and every step ended with the selection fully visible. Five pure tests cover the null
case, the edge nudge, the centre, the oversized box and the zoom scaling. Frontend 60/60.

**97. The maximum focus now really bites: a steeper curve and fading edges**
Even at slider 1 the map only felt slightly dimmed, because distance 2+ still kept most
of its size and every edge stayed at full strength — the lines kept the whole forest
looking connected. Two changes. The curve's maximum steepens again: distance 2 →
0.81/0.84, 3 → 0.68/0.60, 4 → 0.54/0.38, and 5+/other trees → 0.42/0.20 (scale/opacity;
kin still 1.00/1.00), so at the top the far trees are clearly background. And every edge
now fades with its **farther** end (`linkOpacity` in `TreeView`, bound as
`:stroke-opacity` with a `stroke-opacity` transition that respects reduced motion), so
the focus cluster keeps its own links while the lines leaving it dissolve — the single
biggest reason the old map stayed legible as a whole. Still paint-only and still opaque
cards. Verified over CDP against a forest copy at slider 1: all 62 cards match the new
curve, every card stays opacity 1, the far floor is 0.42/0.20, each of the 59 edges
matches its farther end's emphasis (4 full, 25 below 0.5), and the 1:1 screenshot shows
the receded trees with their edges gone from the eye.

**96. A faded card stays opaque: the emphasis washes its fill, never its opacity**
Entry 94 painted the proximity emphasis with `opacity` on the card, which made every
faded card translucent — the SVG edges behind it showed straight through the fill. The
card's opacity is now always 1: an inner `::after` wash (the canvas's solid middle tone,
`--canvas`, at `1 - emphasis`) fades the fill while staying above the card's own
background and below its content (negative `z-index` in the card's transform-created
stacking context), and the card's direct children fade on their own via
`--near-content`. Both are opaque layers over an opaque fill, so no edge can ever show
through; the wash also blends the pinned/kin fills toward the canvas without touching
their rules. Verified over CDP: every card computes to opacity 1, the wash opacity is
exactly `1 - emphasis`, the content opacity exactly `emphasis`, and a screenshot at full
strength shows the receded trees without any line crossing a card. The curve, slider
and persistence are unchanged.

**95. The focus slider persists per forest, and its full curve now bites**
The slider added in entry 94 was session-only and its maximum was too polite. It now
saves per forest, mirroring `tree_root_positions` end to end: `Store.get_state()` carries
`tree_emphasis` (default `TREE_EMPHASIS_DEFAULT` 0.7), `PUT /api/tree-emphasis` clamps to
0..1 and refuses a non-number, `api.setTreeEmphasis` mirrors it, and `App.vue` holds the
value, restores it on start and forest switch, and commits it on slider release (the
`change` event, so a drag writes once, not per pixel). The local copy in `TreeView` keeps
dragging smooth and follows the prop when a forest switch lands. The curve's maximum is
now stronger: distance 2 → 0.88/0.92, 3 → 0.78/0.75, 4 → 0.66/0.55, and 5+/other trees
→ 0.55/0.35 (scale/opacity) — a visible focus at 1 while the default 0.7 stays readable.
Tests: the store round-trips the value (and a fresh `Store` over the same state finds
it), clamps 4 → 1 and −2 → 0, raises on NaN and text, and falls back to 0.7 on a
hand-broken state entry; the API persists, survives a `last_position` write, clamps, and
422s a string. Verified end to end over CDP against a copy of the real forest: selecting
Fokus paints the new curve, slider 1 reaches 0.55/0.35 on the other trees, release writes
the value, and a reload restores it.

**94. The map recedes from the selected node, and a header slider sets how much**
Selecting a node now dims and shrinks the map away from it: undirected tree hops decide
the step (0–1 full size, 2 → 0.92, 3 → 0.84, 4 → 0.76, 5+ and other trees → 0.70),
with opacity falling alongside (1 → 0.55 at the floor). The selected node and its kin
stay full size deliberately: the ring and the red/green kin borders already own the
"near" signal, and a distance-1 card that also shrank would contradict them. The
effect is painted only — a CSS `scale()` about each card's centre plus `opacity` — so
the force layout, the fit, the measured content heights and every drag position stay
put; `boxes()` never sees it. Distances are BFS over parent links, so siblings are 2
(up and down) and another tree's nodes are absent (read as the floor); the same map is
kept apart from the slider so dragging it never re-walks the forest. The header gains a
session-only **focus** slider (default 0.7, 0 = off, 1 = the full curve) that lerps
every card's step and dims itself until a node is selected. The policy lives in the new
`graph/proximity.js` (`graphDistances`, `emphasisFor`, 11 unit tests) rather than
growing `TreeView.vue`; keyboard arrows on the focused slider adjust it and do not move
the map selection. Verified over CDP against a 62-node copy of the real forest: the
slider sits in the header at 0..1; no selection paints nothing; selecting Fokus puts
every card on the 0.7 curve (kin full, distance-2 bent, the other 17 nodes on the
floor); selecting moves no card's centre or size; 0 restores every card; 1 matches the
full curve exactly; the slider's own ArrowLeft moves it to 0.95 while selection stays;
a background click clears and restores; and the expanded box stays 340×270 at scale 1
with its editor open.

## 2026-12-03

**93. The map's cards are content-sized: the chip stays inside, no dead space below**
Entry 91 gave every hinted card a fixed 190×108 box and left stubs at 190×48.
Measured over the real forest, that box was wrong at both ends: a ghost with an
`unwritten` chip needed ~51px of content in the 48px stub (the chip spilled past the
border, e.g. "Lisa Praktikumplan", "Work on second module"), and a 2-line hint left
~40px of dead space at the bottom of the 108px card (e.g. "Fokus"). Cards are now
content-sized: `COLLAPSED_SIZE` fixes only the 190px width plus a 48px min-height
floor, `nodeStyle` leaves the height to CSS for every collapsed card (the expanded
box keeps its explicit 340×270), and the browser grows the box to hold name, hint and
chip. So the chip can never cross the bottom and a short hint leaves only its padding.
The fit needs the real heights, so `measureBoxes()` reads the rendered
`.graph-node` heights by stem into `measured`, `boxes()` prefers them over the
constant, and the first fit runs after `nextTick` (the cards must exist) — fit and 1:1
measure first too. Collision and link circles stay width-dominated — the width (190, or
340 expanded) always exceeds the height — so the forces did not need the measured
height and `boxSize` went back to two arguments; `HINT_SIZE` is gone. Verified over CDP
against a 63-node copy of the real forest: zero chips past a card, zero dead space on
any card taller than the 48px floor, one title offset across all 63, Fokus 69px
instead of 108, GraphRAG's 3-line hint intact, the expanded card 340×270 with the
editor filling it and the hint gone, and the initial fit's camera showing all 63 cards.

**92. The map's card content is top-aligned: one title line across the forest**
The hint-sized cards made an old habit visible: `.graph-node` centred its content, so
the leftover height landed half above the title. Measured over the real forest, titles
sat anywhere between 1px and 25px below their card's edge — a 3-line hint filled its
box (18px), a 2-line hint floated down (21–25px), a bare stub sat at 8px. The card now
aligns to the top like a classic card and pins its chip to the bottom edge
(`margin-top: auto`, the classic card's foot), so every title starts at the same offset
and the slack falls below, where a card's padding belongs. Verified over CDP on a copy
of the forest: the title offset collapsed to one value (the remaining 2px spread is
1.5px borders rounding differently per card edge), the chip sits 1px off every card's
bottom, and the expanded box is unchanged — its editor still fills the card, with the
hint still stepping aside.

**91. The map's cards show the prose hint, three lines, like the classic cards**
A classic child card carries the first three prose lines; a map card carried only
name and chip. The forest payload now rides along `hint` — the very same
`store._hint(prose)`, so the map never grows a second notion of "what this note says" —
and the card renders it through the existing `.card-hint` (newlines kept, clamped to
three lines, the full excerpt as the title), hidden while the node is expanded because
the editor shows the prose itself. `sameForest` compares the hint, so an external edit
reaches the map like any other change. One size question mattered: a uniform taller box
would have made 48 of the 65 cards in the real forest taller for no content, so
`boxSize(stem, expandedStem, hint)` picks `HINT_SIZE` (190×108) only when there is a
hint and keeps `COLLAPSED_SIZE` (190×48) for stubs — every size-consuming place
(collision radius, link distance, node style, fit) already routed through `boxSize`, so
the map still lays itself out from one home. Verified over CDP against a throwaway
forest: six cards, four hints (ghost and stub none), the excerpt exactly the first
three prose lines, a long line clamped with the ellipsis instead of spilling, a hint
card 108 tall against a stub's 48, no card's content crossing its box, the hint
swapped for the editor on expand, and a prose `PUT` landing on the map's hint; then
the real 65-node forest for the look and a zero-overflow check.

**90. The unwritten chip writes the ghost it names as a todo, in place**
The chip was a label; in classic cards and on the tree map it is now a button: the
ghost's empty file is written with `status: todo`, nothing navigates and no box opens.
The write is the store's existing `resolve`, given an optional status — its home is
"materialize this ghost", and capture was the wrong home: `capture` appends a dash line,
and a name that is already a child would gain a second one (the duplicate-dash-line
state is deliberate — `test_delete_scratches_first_dash_line` pins it). So `resolve(stem,
status=None)` writes `join_content(status, "")` when the file is missing, and
`POST /api/node/{stem}/resolve` takes an optional `{status}` (the existing `StatusBody`),
broadcasting only when a status was asked for — opening a ghost still just resolves.
`App.makeTodo` flushes pending prose, resolves, then refreshes what the click changed:
the map's forest, or the classic parent's node — never both. The hover is a preview, not
decoration: the chip borrows the todo pill's own colors and turns its dashed ghost border
solid, so the button shows exactly what it writes (one home for the pill's look; the tree
map had to drop its `cursor: default` and its brightness filter for this chip). Verified
over CDP against a throwaway forest — never the real notes: in both views the computed
hover style flips to the todo pill, the click flips the card to `todo`, the page stays
put and no map box opens, and the disk shows `status: todo` in the new file with the
parent's prose untouched.

**89. The child panel's scroll: the capture on open, the prose on close**
Opening the child panel (strip hover, the strip's click, ArrowDown) left the capture
input below the fold whenever the prose was tall; collapsing it left the page scrolled
past the prose. `NodePage` now owns both scrolls: on open it scrolls the panel's bottom
(plus a 24px margin) to the viewport's bottom edge, and on close the prose's top back to
12px from the top. Each only scrolls when there is something to gain, so neither ever
pulls the other way. The reveal waits 200ms — the panel opens over a 0.18s grid
transition, so the capture's true bottom is only known once it ends; the `familyOpen`
guard drops the timer of a panel closed in the meantime. The restore measures at once:
the prose does not move while the panel collapses. Two deliberate variations: a
drag-opened panel scrolls nothing (the pointer is committed to its drop, and moving the
page under it would move the drop targets), and reduced motion swaps the glide for an
instant jump. Verified over CDP in headless Chrome at 900×500: all three open triggers
land the capture in view with the panel bottom 24px off the edge, hover-out and ArrowUp
both bring the whole prose back, drag-open holds the page still, and the reduced-motion
scroll is at the target 300ms in where the smooth one is still gliding.

**88. The trampoline runs its event loop: the first dock click stops bouncing**
The first dock click after startup bounced forever; later clicks never did. The
`lsappinfo` sampler caught the mechanism: the trampoline's `finishLaunching` lands as a
check-in 70 ms in, but the dock clears its launching bounce only when a checked-in app
actually runs its event loop — and the trampoline `execv`s its own image away
microseconds later. Every launch leaves its LaunchServices record behind (the server it
starts keeps the coalition alive), so later clicks see "already running" and take the
activation path; the fresh-launch path — and with it the bounce — shows only after a
boot. Fix: fork, let the child exec the launch script, and pump the parent's loop (the
same `nextEventMatchingMask` + `sendEvent` calls `-run` makes) until the child exits.
An offline test caught the first attempt: `-stop:` from an NSTimer never leaves `-run` —
it only applies after an event has been fully processed, and a timer callback is not
one. The regenerated bundle re-asks the TCC grant once (new ad-hoc signature); allow
once, as in entry 64. Verified over a manual click: fresh state → prompt → allow →
bounce stops within seconds. No test seam exists for dock-side behavior; the manual
click is the verification.

**87. The tree view graduates to `main`**
The experiment ends as a feature: `experiment/graphical-tree-view` merged
to `main` (fast-forward — `main` never diverged from `ff47211`, 34 commits
since), pushed, and the branch deleted. Green before the merge: 38 vitest
and 241 pytest passing — the five `open_dir` failures are the pre-existing
WSL/Explorer tests, failing identically on `main` (they assume Windows'
`which`; macOS finds `open`). `TREE-VIEW.md` now says **graduated**;
`DESIGN.md` §3.5 already carried the design of record and needed no edit.

## 2026-12-02

**86. classic from tree reopens the open node**
With a box expanded in the tree, clicking **classic** used to drop you
on classic home. `goClassic` now captures the expanded stem and reopens
it as a classic node page (without re-broadcasting); home is only the
fallback when nothing is open. Symmetric with the tree's own ↗ back.

**85. `last_position` applies to both views**
A resuming tab used to prefer `last_position`, which could reopen a
classic node page even with `tree_view: true`. The first fix checked
`tree_view` first and cleared `last_position`, but that broke the
symmetry. Now `last_position` picks the node and `tree_view` picks the
view: a recorded node reopens classic on one side and expanded-in-tree
on the other. `expandInTree` records `last_position`, `collapseInTree`
clears it, `showOnMap` keeps it, and switching modes doesn't clear it;
only home (`goHome`) does. No navigation is broadcast — tree stays
immune to cross-tab `followStem`. `TREE-VIEW.md` §2 and `DESIGN.md`
§3.5 record it. Frontend-only.

**84. The prose arrow becomes a visible button**
The ↗ in the classic prose corner was the tree's faint inline open
link dropped onto a textarea; it disappeared against the prose. It now
has its own treatment — 16 px ink glyph on a white pill with the warm
border and a soft shadow — and an accent hover. The textarea's extra
right padding is gone: the arrow is foreground, and prose may run under
it. The tree's own ↗ keeps its quiet inline look; only the shared glyph
rule remains common.

**83. The prose corner gets the tree arrow**
Getting from a classic node page to the map meant opening the ⋯ menu
and choosing **◇ tree**. That item is gone: the prose now carries a
small **↗** in its upper-right corner (the same symbol the tree box
uses to reach the node page), which flushes the prose and opens the map
at this node. Both arrows share one visual rule; each keeps its own
placement. The textarea gains right padding so prose never runs under
the button. `showOnMap` is unchanged, including its orphan check.
`TREE-VIEW.md` §2/§8/§10 and `DESIGN.md` §3.2/§3.5 record the new
route.

**82. The node menu sits flush over the dots**
The ⋯ menu used to open 8 px to the left of the dots, with an invisible
`::after` bridge across the gap. A diagonal mouse path could still slip
through and fire the zone's `mouseleave`, closing the menu on the way
in. The panel is now right-aligned with the dots (`right: 0`) and simply
covers them, so there is no gap to cross; the bridge is gone. The menu
still extends leftward, since the dots sit at the header's right edge.

**81. Stiffer links so a dragged card takes its kin along**
Dragging a card left its parent and children behind while the edges
stretched, so the link force is now **0.9** (was 0.65), a named
`LINK_STRENGTH` beside the depth band. An offline sweep over single
trees at several breadth/depth shapes put the direct neighbours' travel
at about 45–77 % of the drag at 0.9 versus roughly 42–66 % at 0.65,
without changing the resting link length (`linkGap`). `TREE-VIEW.md` §4
and `DESIGN.md` §3.5 record the stiffness.

**80. The map's pinned star grows up into the home theme**
A 12 px star read as a speck, so the map now leans on the home screen's
pinned cards for the whole look: the same `#fff8e1` wash and `#d8b870`
border (`graph-node.pinned`), and a 17 px gold star in the lower-right
corner. The star disappears while the box is expanded — the ↗ open owns
the upper right and the prose needs the room — but the warm theme stays,
so the pin is still legible. `TREE-VIEW.md` §4 and `DESIGN.md` §3.5
record the theme; no backend change.

**79. Pinned notes wear a yellow star on the map**
The tree view now shows the pin state the classic home already knew:
`forest_payload()` reads the pin list **once** per request (a
`_pinned_keys()` set, also behind `is_pinned`) and stamps each light
node with `pinned`. `TreeView` renders a small yellow ★ in the card's
lower-right corner — the ↗ open owns the upper right — with
`pointer-events: none`, so it never steals a click or a drag. The star
is display-only; pinning still happens on the node page, and no write
path was added. `sameForest` compares the flag, so a pin toggle rebuilds
the map's nodes instead of being mistaken for an identical payload.
`TREE-VIEW.md` §3/§4/§9 and `DESIGN.md` §3.5 record it; the payload test
covers the flag.

**78. A dropped card rejoins the forces, unless the preference says stay**
Dragging used to pin every dropped card for the session. That was
deliberate — it stopped the forces undoing a placement — but it also
froze the card out of every later layout change. So pinning is now the
per-forest preference **`pin_dragged_nodes`**, default **off**: on
release the card gets `fx`/`fy` cleared (and its velocity zeroed) and
the forces reclaim it; the expanded box stays pinned regardless so the
camera can find it. The toggle sits on the settings page beside the
other view preferences. Backend: one key in `PREFERENCE_DEFAULTS` and
`PREFERENCE_KEYS`, with an API test; frontend: `App.vue` state and
wiring, a `TreeView` prop, and the release branch. `TREE-VIEW.md`
§4/§7, `DESIGN.md` §3.5 and its preference list record it. Server
restarted per AGENTS.md.

**77. Different trees repel each other**
The map's trees no longer mingle: a custom pairwise force (`graph/forces.js`)
pushes nodes whose root stems differ apart within a 2000 px radius, with
strength 4 and the same alpha scaling as d3's forces. Same-tree pairs
are untouched, so each tree still takes its shape from link, charge and
collision. The offline sweep set the expectations: local repulsion at a
900 px radius barely moved the needle, a cross-map radius separated
perfectly but roughly doubled the width; the chosen middle ground cut
the share of nodes whose nearest neighbour sits in another tree from
62/93 to 17/93 at ~20 % extra width. The parent walk is now one pure
`ancestry()` helper returning depth *and* root, used by the depth bands
and the new force alike. `TREE-VIEW.md` §4/§8/§9 and `DESIGN.md` §3.5
record the repulsion; vitest covers the force itself.

**76. The open node's kin wear the hierarchy's colors**
Expanding a card now colors its immediate relations: the parent gets a
red border and a faint red wash, the children green ones, so "up" and
"down" read without tracing the edges. One level only — the color
marks relation, not status; the dot and chip keep status. The classes
are computed from the existing payload (`parent` plus the children
filter), no new data, and the styles sit after the ghost/root rules so
a ghost child keeps its dashed outline in green. `TREE-VIEW.md` §4 and
`DESIGN.md` §3.5 record the cue.

**75. Depth bands put parents above their children**
The map's edges no longer read directionless: every node's `forceY`
targets `depth × 200 px`, roots at the top and each level below its
parent, with a firm 0.5 strength so the link force cannot drag a child
above it. X stays free, so it is still a force-directed map — just a
top-down one. Depth is a pure `depths()` helper in `graph/layout.js`
(roots 0, missing parent treated as a root, order irrelevant) with
vitest coverage. An offline sweep of synthetic forests showed the
strength matters: 0.08 left a quarter of children above their parents,
0.4–0.5 put nearly all of them below. A very wide, dense level can
still lose the odd pair to collision; dragging can always place a card
by hand. The §12 open question about a y-band fallback is resolved and
removed; `TREE-VIEW.md` §4/§8/§9 and `DESIGN.md` §3.5 record the bands.

**74. A card can be dragged to place it**
The map's cards are no longer inert: a press past the same 4 px slop
that separates a background click from a pan promotes the press to a
placement drag, pins the card under the pointer, warms the sim so the
neighbours make room, and leaves the card where it was dropped (session
memory only, like the camera). The drag writes nothing and changes no
parent; a press that stays inside the slop is still the click that
opens or collapses the box, and the click the browser fires at the end
of a real drag is swallowed so it cannot open the card it just moved.
The chip, the ↗ and the prose editor keep their own gestures.
`TREE-VIEW.md` §4/§5/§7/§11 and `DESIGN.md` §3.5 lose "nodes are inert".

**73. "No new writes" becomes "no new write paths"**
The docs claimed the map added no file writes anywhere, but clicking a
ghost card calls the existing `resolve` and materializes its empty file
— exactly what opening a ghost does everywhere. `TREE-VIEW.md` §3 and
`DESIGN.md` §3.5 now say **no new write paths**: the map adds no
endpoint, and the one write it can itself cause is ghost
materialization through a sanctioned door. The payload stays read-only;
the clicks do not. Earlier entries keep their wording; this one records
the refinement.

**72. DESIGN.md learns about the map**
The experiment's design lands where a graduated feature's would live:
`DESIGN.md` §3 gains **3.5 The tree view — an optional whole-forest
lens** (the switch and `tree_view`, the read-only `/api/forest` payload,
the force layout and camera, expansion-as-opening, no new writes, and
what deliberately stays off the map), and §3's opening no longer claims
there is no structure view at all — it says no tree sidebar, with the
map as the one screen you switch to. §5's non-goal is amended the way
the plan promised. The stack section lists the new endpoint, and the
per-forest preference list names the home mode; §3.1's first-screen
rule says the remembered mode decides. `TREE-VIEW.md`'s status line now says
*build* rather than *plan*, and points at §3.5 as the design of record
if it merges — `main` still has no tree view, which is the point of a
branch.

**71. The map keeps its place, and the node page can point at it**
The mode switch no longer rebuilds anything. `TreeView` is always
mounted and `v-show` hides it, so the simulation, the positions and the
camera survive the round trip; the sim is stopped while hidden and
resumed only if its settle was cut short, and the first build now ticks
to the sim's own `alphaMin` so a finished map is never nudged again.
`sameForest` (pure, tested) rejects an unchanged payload, so a trip with
nothing new runs no ticks at all — CDP showed the same camera and the
same 54 positions before and after. Entering the view measures the
surface explicitly, because a `ResizeObserver` cannot see a
`display:none` box; with a box left open, the camera centres it again.
The node page's ⋯ menu gains **◇ tree**: flush, refresh the forest,
record the mode, and open that node in place. Orphans are refused loudly
(§3 keeps them off the map) instead of showing a map that cannot point
at them. The window Escape handler ignores keys while the map is
hidden — otherwise it would collapse the node page's node out from
under it. Verified over CDP, not just a screenshot: ◇ tree centres the
box at k=1 with the editor readable, a node click expands it, Escape
closes it, Escape on the node page still goes up, and classic → tree
changes nothing.

**70. The tree view opens a node's prose in place**
Clicking a card on the map opens that node's prose as a fixed-height
textarea inside the card — one at a time, per the plan. The box is the
classic node's own payload: `expandInTree` fetches it (a ghost
materializes first, as everywhere) and `setNode` shares it, so
`dirty`/`flushSave` are the same guard the node page uses. Collapsing
flushes; clicking another card flushes, closes, and opens; a background
click or Escape collapses; the card itself toggles. Expansion pins the
card at `fx`/`fy` and re-applies the size-dependent forces
(`applySizes`) — d3 reads collision radii and link distances only once,
so without that the grown box would overlap its neighbours. The camera
animates to the card at 100 %, and the editor scrolls internally so
typing never resizes the card or reheats the sim under the cursor. The
↗ opens the full node page. A tree refresh closes the box when its node
vanished and otherwise updates it unless the prose is dirty. The
header comment no longer calls the view read-only.

**69. The tree view appears: a force-laid forest you can pan and zoom**
`GET /api/forest`'s payload becomes a map: `TreeView.vue` renders nodes
as HTML cards and edges as SVG under one camera transform, with
`d3-force` charging, linking and colliding them. The first build ticks
280 times before paint, so the map appears settled instead of
exploding; a later payload (a chip rotate, a watcher event) keeps every
known stem's place and reheats gently. Panning is background-drag only
— nodes are inert, as planned — zoom is anchored at the cursor, and
the controls are fit / + / − / 1:1. Ghosts are dashed, roots carry a
stronger border, and the chip rotates in place. The classic|tree switch
landed early: `tree_view` joins `PREFERENCE_DEFAULTS` and
`PREFERENCE_KEYS`, ⌂ home opens the remembered mode, and the map
ignores cross-tab navigation while live-updating its data. Clicking a
node does nothing yet — expanding its prose is next. Headless Chrome
confirmed 53 nodes render and two cold loads paint the same picture.

**68. The tree view's math, before its pixels**
Two pure modules land ahead of the view. `src/graph/layout.js`: FNV
seeding from the stem, so a reload or a remount paints the same forest;
`mergePositions` keeps known stems where they are across watcher
payloads and spawns newcomers next to their parent; box sizes,
collision radii, and link distances for collapsed and expanded nodes.
`usePanZoom.js`: world↔screen transforms, zoom anchored at the cursor
(the clamped ratio keeps the anchor honest at the limits), the wheel
factor, fit with a 1.6 cap so a lone node never balloons, and the 4 px
slop that separates a background click from a pan. 22 vitest cases;
with the prose-save race test, 27 green.

**67. The tree view gets a plan and its first brick**
The graph experiment is pinned down in `TREE-VIEW.md` on its own branch
(never merged) as a deliberate, scoped exception to DESIGN.md's "no
global structure view": a separate force-laid-out screen that expands
one node's prose at a time, never a sidebar. First brick:
`store.forest_payload()` and `GET /api/forest` return the whole forest
in one light read — roots in home order, every dash-line-reachable
node, ghosts included, `hide_archived` filtered at the source, orphans
absent. The walk follows the same truth path as home (dash lines
declare children, only existing files are descended into), so the map
can never disagree with the cards; no new writes. Payload and endpoint
are covered by five store tests and one API test.

## 2026-12-01

**66. Background fetch keeps the behind count fresh**
A server-side loop fetches origin for the current forest every few
minutes (`KT_FETCH_SECONDS`, default 300). Fetch is read-only: no
commit, no pull, no push. When the behind count changes, a `sync`
WebSocket event makes settings re-read the status without touching the
remote draft. A dirty startup forest now fetches too, so settings can
show it is behind even while the startup pull is skipped. A shared
lock serializes fetch with sync and reset.

**65. v0.6.0**
The drag-onto-prose feature and the macOS launch-icon overhaul (real
icon, carried PATH, binary trampoline, loud failures) ship together.
Tagged `v0.6.0`.

**64. A binary trampoline gives the launch a TCC identity**
A script as the bundle's executable leaves the process as /bin/sh — TCC
never attributes it to the app, so no grant ever applied. `init` now
compiles a tiny C trampoline (`cc`, ad-hoc signed) as the executable,
which execs the launch script; with an identity, macOS prompts properly.
Gotcha: a Deny on that prompt is recorded and suppresses the prompt
forever — toggling Full Disk Access does not clear it. `tccutil reset
All local.keeping-track` wipes every record for the bundle, and the next
click asks again. Verified working: icon click → prompt → allow (or a
fresh Full Disk Access entry) → server starts, browser opens.

**63. GUI launches fail loudly, and the real blocker: Documents access**
Clicking the icon never ran the launcher at all: the repo lives in
`~/Documents`, which macOS TCC-protects — the unsigned app was never
granted consent, so every exec/read inside the repo died with an
invisible EPERM (a GUI launch discards stderr). The app script now
appends its launch output to the server log and pops a dialog on
failure; the fix for the user is a one-time Documents grant (System
Settings → Privacy & Security → Files and Folders, or Full Disk Access).

**62. The Dock launch works: PATH is carried, npm is no longer required to start**
GUI launches (Dock/double-click) run the app script with LaunchServices'
minimal PATH (/usr/bin:/bin:…), so `kt` failed at the npm check — node
lives in ~/.volta/bin, invisible to the launch. Two fixes: the macOS app
script now embeds the PATH of the shell that ran init (plus the standard
fallbacks), and `bootstrap()` requires npm only when the frontend needs
installing or rebuilding — starting an already-built checkout never does.

**61. A real macOS app icon**
`bin/keeping-track.icns` (built once from the bundled favicon.svg via a
headless-Chrome raster + `iconutil`) ships with the repo. `_create_macos_app`
copies it into `Contents/Resources` and sets `CFBundleIconFile`, so
Finder/Spotlight/Dock show the keeping-track icon instead of the generic
executable icon. A one-time render only: `init` never rasterizes, it just
copies the committed file.

**60. Drag a child onto the prose to move it up one level**
The node page's prose is a drop target: the dropped child re-parents one
level up, a sibling of its parent (root level on a root page). The view
emits the existing `drop` event with `{ stem: node.parent ?? null }`, so
`useDragDrop` stays the one home for re-parenting drops; native text drags
keep their default (only card drags are hijacked). No backend change —
`store.move()` already handles the clash auto-rename, the dash-line
surgery, and the cascade file rename.

## 2026-11-30

**59. Pinned notes reorder by dragging**
Pinned cards are draggable for reorder only; `POST /api/pinned/order`
stores a permutation of the exact pinned set. No re-parenting from the
pinned list.

**58. Pinned notes**
A per-forest local `pinned_stems` list, orthogonal to `status`. `★`
toggles pin (`P`); home gets a Pinned section; `GET /api/pinned`;
`POST /api/node/{stem}/pin`. Stems are canonical and case/accent-
insensitive; pins remap on rename/move/cascade and drop on delete.
No note-file format change; settings.json stays local.

**57. Windows server console minimizes itself**
On Windows, `python -m keeping_track` calls `GetConsoleWindow` +
`ShowWindow(SW_MINIMIZE)` on its own console — no `pythonw.exe`, no
`CREATE_NO_WINDOW`, no child process, no flicker.

**56. A launch icon on `init`**
`init` now creates a cross-platform launch icon that runs `kt`: a
`keeping-track.desktop` on Linux, `keeping-track.lnk` on Windows, or
`keeping-track.app` on macOS, using the bundled favicon where the
platform supports it. It never overwrites an existing `keeping-track`
icon, honors `KT_NO_LAUNCH_ICON=1`, and `init` cleanup removes the
generated icon before recreating it. A real `.ico` is bundled for
Windows.

**55. v0.4.0**
The launcher, locale/naming fixes, per-forest child-panel preference,
and explicit git sync ship together. Tagged `v0.4.0`.

**54. A git remote per forest, pushed by hand**
Each forest can now have its own optional remote, set from settings;
`settings.json` stays local and is never committed. The notes and a
`.gitattributes` live in the forest's repo. Sync is explicit: one
commit for the whole batch, rebase on the remote, then push. The app
also pulls the current forest on startup, skipping a dirty tree; a
conflict aborts the rebase and asks for a terminal. No timer-driven
pushes, no position-only commits.

**53. The child panel can stay open**
A fourth per-forest preference, `child_panel_always_open` (off by
default), pins the subnode panel open on every node page: mouse-leave
and the close-first ↑ dance no longer apply — ↑ and ArrowUp at the top
navigate straight up instead.

**52. `init` makes a fresh clone really fresh**
A root-level `init` / `init.cmd` stops any running server, removes kt
shims, the user-PATH entry, the PowerShell function and the server log
left by *every* previous checkout, then relinks this clone and runs the
launcher. Without it a stale shim silently shadows a fresh clone, and
`link()` will not overwrite a shim that points somewhere else.

**51. One name, whatever its case or accent**
Names now have one identity: NFC-normalized and case-folded, so `Foo`
and `foo` (and `café` in either accent spelling) are the same node on
every filesystem. The stored stem keeps the spelling the user typed; a
case-only rename corrects that spelling instead of creating a clash.
Directory listings are deduplicated by identity, dash-line matching
ignores case, and the Explorer window match uses an ordinal prefix
instead of a PowerShell wildcard.

**50. No more translated output in the launcher**
A full locale audit found three more language-dependent paths. PowerShell
printed `TotalSeconds` with German comma decimals, so `code_stale()`
silently returned False and `kt` kept serving old backend code after a
pull; it now asks for integer Unix seconds. The `ps lstart` fallback
mixed localized month names with C-locale `strptime`; it now parses the
numeric `etime` with `LC_ALL=C`. Auxiliary launcher files (settings,
shell profiles, shims) now read and write UTF-8 explicitly. Live on the
German machine, `code_stale()` now sees the freshly pulled source as
stale. No frontend logic depends on locale.

**49. `kt stop` stopped lying**
On German Windows `netstat` reports `ABHÖREN`, not `LISTENING`, so the
launcher found no PID to kill, waited ten seconds, then printed
"stopped" while the server kept serving. Listener detection now keys off
the foreign address `0.0.0.0:0` / `[::]:0`, which is locale-independent
and cannot match the browser's established connections. `kill_listeners`
reports whether the port actually freed, and `stop`/`restart` fail loudly
otherwise. Verified on the live Windows machine: the listener is now
found as pid 3676.

**48. The two orphans were never orphans**
Dash lines with `?` and `:` created files while the app ran under WSL;
NTFS stores those characters as private-use U+F03F and U+F03A, so the
Windows app rebuilt the expected stems from the literal characters and
could not match its own files. `forest.py` now encodes Windows-illegal
characters into those same private-use forms and decodes them for
display, with `canonical_stem()` normalizing WSL's ASCII directory
listings. Names stay exactly as typed, and both files are reachable on
Windows and WSL with no deletion.

**47. The native Windows app gets the same reveal**
The focus fix lived only in the WSL branch, so the Windows app still
launched `explorer.exe` straight from the daemon and opened behind
Firefox. Explorer lookup and PowerShell activation moved into one
`_reveal_in_explorer` home used on both platforms, with a fallback to
the Windows directory when PATH omits either executable.

**46. Focus, even when the browser holds it**
`AppActivate` alone worked from a shell but not from a detached call
while Firefox held focus — Windows guards foreground changes. The
reveal now finds the exact Explorer window by its folder URL, sends a
brief synthetic Alt key so the background process may set foreground,
then activates that window. Verified with Firefox foreground before
the request and "nodes - Datei-Explorer" after it.

**45. The revealed folder comes forward**
Launching `explorer.exe` directly from the detached backend opened the
folder behind whatever had focus. On WSL, the reveal now goes through
`powershell.exe` `Start-Process`, with `AppActivate` on the folder's
name as a second nudge, and a Windows-native cwd so no UNC warning
appears. A live check after `/api/open-dir` found "nodes - Datei-
Explorer" in the foreground.

**44. A chosen path keeps its spelling; open works without xdg-open**
Adopting a forest by location also rewrote its `nodes_dir` to the
resolved POSIX path, so a `\\wsl.localhost` entry turned into `/home/…`
— useless to Windows Explorer and to a settings file shared across the
boundary. `set_nodes_dir` now stores the path exactly as chosen; the
entry is adopted under its own spelling. Revealing a folder from WSL
prefers `explorer.exe` with the Windows view of that path when
`xdg-open` is missing — it was here, and the open button returned 500.

**43. WSL paths stopped growing a new entry on every click**
A `\\wsl.localhost\Ubuntu\…` path in `settings.json` names the same
folder as its POSIX `/home/…` spelling under WSL. The resolver took it
for a relative path, so selecting it appended a bogus entry and
open/delete missed the one on screen. `resolve_dir` now translates
Windows spellings on POSIX; every forest-list lookup goes through one
`_dir_key`, so choosing an entry adopts it with its saved position and
open/delete find it by path rather than by spelling.

**42. The merge item, hidden while the note is empty**
Merging an empty note makes no sense at all — the change of mind
reversed 643ab75: the verbose merge again special-cases an empty
prose (the line is scratched, no label), and the node menu no longer
offers ⤓ merge until there is prose. The item follows the typing
live. Off-mode merges are untouched.

**41. Even empty notes leave the labeled block**
The verbose merge no longer special-cases an empty prose: the caption
and the --- separator appear for it too, set off by blank lines. Off,
an empty note still just scratches the line.

**40. The prose box grows with the note**
`field-sizing: content` sizes the textarea to its lines — short notes
keep the 180px default, longer ones grow, capped at 60vh so the page
keeps its shape. Browsers without the property keep the fixed box.

**39. The settings separators, tightened**
The dashed separators carried 30px/26px margins around each setting
row; now 20px/16px — the page keeps its rhythm with less air.

**38. The verbose merge**
A per-forest setting — off by default — makes merging leave the prose
as its own labeled block: the node's name with a colon, a ---
separator, then the prose, set off by blank lines. Off, the prose
joins the parent's bare, as before. The --- line is plain prose (dash
lines require "- "), so it parses as nothing; an empty note still
just scratches the line. `PREFERENCE_DEFAULTS` gains the key, the API
flips it, and the settings page carries the row. The real-browser
check merges through the UI and inspects the parent's note — the
first run taught it the merge's confirm dialog (Playwright dismisses
dialogs by default, silently cancelling the merge).

**37. The captions capitalized**
The three setting rows read "Hide archived children", "New children
are todo", and "The notes as one zip" — an uppercase first letter,
like every sentence on the page.

**36. The explanations behind an info icon**
The four hint paragraphs are gone: each caption carries a subtle ⓘ
(`InfoTip.vue`, one home — icon, hover bridge, panel) whose tooltip
holds the explanation, hover or focus revealing a 340px panel that
keeps the bold formatting. The wrapper is the hover bridge — the
pointer reaches the panel across the gap without losing it — and the
panel's span is display: block: an inline span ignores width and
max-width, which is why the first render spilled one long line past
the viewport.

**35. The settings page, titleless where a row speaks**
The three simple sections dropped their titles — "hide archived
children", "new children are todo", and "the notes as one zip" are
self-explanatory on their own line, and the dashed separators carry
the rhythm. The nodes folder section keeps its title: it is the one
with real structure — path, chooser, forest list.

**34. The preferences on by default**
Both per-forest toggles — hide archived children, new children are
todo — were off unless switched by hand; now they default on, per
forest, when nothing is recorded (`PREFERENCE_DEFAULTS`, one home in
store.py that `_preference` and `get_state` read). A forest the user
has already toggled keeps its recorded value. The capture default
ripples into the prose save: hand-typed dash lines materialize as todo
unless the preference is off — the ghost-path tests now set it off
explicitly, and the hide default tests assert the payload hides the
archived child.

**33. The corpus zip**
Settings gains a backup section: ⤓ zip downloads every note in the
current forest as `keeping-track-notes-<date>.zip` — a backup copy, or
a corpus to attach to an email. `GET /api/zip`, the bytes built by the
store's `zip_archive()`: every `*.txt` in the nodes dir, orphans
included, flat at the zip root — the forest's own shape. Ghosts stay
out: an unwritten child has no file to back up. The download is a
plain anchor, no JS — a download is a navigation.

**32. kt restarts on stale backend code**
The chipless-archived-card confusion: the frontend bundle is served
from disk (a reload picks it up), but the backend imports the Python
source at start — a running server keeps the old code until someone
restarts it. `kt start` now compares the newest backend source against
the running process's start time (`find -newermt` on the `ps lstart`)
and restarts when a source file is newer, so a stale import can't
outlive its own fix. The kill-and-wait moved into one `kill_listener`
home — start's two shutdown branches and stop share it.

**31. The archived peek**
With the global hide on, a node's archived children were invisible —
un-archiving one meant flipping the preference off and back. The family
panel now shows a quiet disclosure under the cards — "1 archived" —
when the hide is on and the node has archived children; expanding
reveals them as full cards (dimmed), so the chip rotate un-archives
(archived → todo: the card joins the normal list and the row
disappears), and open, delete, and drag & drop all work as on any
card. `/api/node/<stem>/archived` — the delete-archived confirm's
source — now returns the full card shape (one `_child_entry` home for
both `read_node`'s children and the peek; the confirm ignores the
extra fields). The card walk went DOM-driven: the wrap bound and
Enter's stem read from the panel's cards (a `data-stem` per card), so
arrowing into the peeked cards opens the right child. Verified against
the real-browser loop: reveal, un-archive, hide-off all green.

**30. The chip-click close, restored**
Rotating a child's status from the family panel pinned it open: the
keyboard walk's `tabindex="-1"` cards accept click focus — clicking the
non-focusable chip span focuses the card's `li` — and the mouse-leave
guard read any focus inside the panel as typing in progress. The guard
now holds the panel only for editable focus: "is this element editable"
moved into `useKeyboard.js` as `isEditable(el)` (one home, with
`editableTarget` delegating to it), so click-granted card focus closes
the panel on mouse-leave again while the capture box still holds it
mid-sentence. Verified against a real-browser loop (headless Chrome
driving the built app over an isolated fixture forest): hover-open,
chip click, mouse-leave must close; capture focus must hold. The loop
lives outside the repo — the frontend has no test harness yet.

## 2026-11-27

**14. The family, collapsed** (`720be54`)
The node page reads as *this node* now: the subnodes and the capture
box hide behind a quiet one-line strip under the prose — the family's
dots plus a child count, or an "add a child" hint when there are none
(dots read from the children's own statuses, not a second dot
language). Hover, click, or drag over opens the panel and the strip
retracts into it (CSS grid-rows transitions, one pattern for both);
`mouseenter` never fires mid-drag, so the strip listens for
`dragenter` too — a dragged card expands its future siblings on the
way in. Moving the mouse out of the zone — back above the dot hint —
collapses it again, except while the panel holds the focus: typing in
the capture box never gets yanked away. The hidden panel is `inert`,
so the capture input never takes an invisible keyboard focus. A new
node starts closed again (`familyOpen` resets on the stem).

**15. Merge into the parent** (`e6368d7`)
`⤓ merge` dissolves the current node into its parent — the inverse of
capture: the prose block (dash lines and all, so the subnodes
re-parent) joins the parent's prose on its own lines, the dash line is
scratched, the file deleted, and materialized subnodes cascade-rename
to the new lineage. Name clashes auto-rename like a move — the check
covers both sibling names and files already sitting at the target stem
(so the rename never clobbers), while the node's own stem is excluded:
it is freed by the unlink, and the file goes **before** the cascade so
a subnode named like the node itself can take the stem over. The
status is dropped — two chips into one has no honest answer; the
confirm says so. One `POST /api/node/<stem>/merge`, the UI lands on
the parent afterwards. The merge's own broadcast targets the node
being left, so `refresh()` now drops a response whose stem no longer
matches — a stale ghost must never clobber the navigation (delete and
rename broadcast the same way). DESIGN.md gains §3.4 and the write
list; the stale "re-parenting stays out" non-goal is gone (move has
existed since drag & drop). 126 tests passing.

**16. Merge fills the dash line's place** (`80a673b`)
The merged prose no longer lands at the end of the parent's text: it
takes the place of the node's own dash line (`forest.
replace_dash_line_with_block` — the block joins where the line was,
the rest keeps its order), so a note merges into the middle of its
parent's prose exactly where it was declared. An empty note just
scratches the line, as before. 128 tests passing.

**17. A quieter strip** (`75b8810`)
Two polish passes on the family strip: the caret glyph became a proper
SVG chevron (currentColor, so it follows the strip's faint ink), and
the strip's background is the body's base gradient without the stripes
(`--base-bg`, one home shared with the body) sampled with a fixed
attachment — the pattern no longer shines through. The collapse-on-leave
also gained a generous hover-only margin below the panel (an absolute
`::after`, no layout shift): moving the mouse below the capture box
keeps the family open; only past the margin — or back above the hint —
does it close.

**18. The node menu** (`b74539c`)
The top-right header buttons (root, merge, rename, del, settings)
collapsed behind a ⋯ icon — the crumbs get the room back. Hovering the
icon expands the buttons as a floating panel right below it (a fade,
`inert` when hidden so nothing hidden takes focus); moving the mouse
out of the menu closes it, and a node change resets it. The menu is an
overlay rather than an in-place swap: swapping would compress the
crumbs on every hover. The same hover model as the family strip, one
pattern twice.

**19. The name rule, hardened** (`93562ca`)
A dash-line name becomes a filename, so the rule grew teeth. `valid_
name` rejects control characters (NUL and the C0 range — illegal on
every filesystem), and `_path` — the one home every path goes through
— refuses a filename over 255 units (measured as UTF-16 code units for
APFS/NTFS and UTF-8 bytes for ext4, since escaping doubles underscores
and underscore-heavy names hit the cap fastest). What used to be an
unhandled `OSError` 500 is now a loud 400. Two interactions handled
with it: prose saves validate every dash-line name up front — the
whole save is rejected, never a partial cascade — and merges validate
both sides of every rename before anything is written. A hand-edited
illegal line can be deleted but never resolves, and the delete confirm
counts zero files for it; the sweep skips files it cannot name
instead of aborting. 139 tests passing.

**20. The focus ring, unclipped** (`commit pending`)
The capture input's focus ring was drawn outside its border box and
clipped by the family panel's `overflow: hidden` — the collapse trick
— on the left and bottom. The panel's content now sits in 4px of
padding, so the ring renders inside the clip and the cards stay
aligned with the input; the padding leaks invisibly when collapsed
(the panel is transparent).

**21. A favicon** (`01e249e`)
The seedling mark, hand-drawn as an SVG in the app's own palette — the
paper-green rounded square of the cards, the stem in the link green
(`#33754a`), the leaves in the done-dot green (`#6fb389`). Linked from
`index.html` and served from `public/`; vector, so it stays crisp from
the 96px bookmark down to the 16px tab.

**22. Capture keys, restored** (`commit pending`)
The child input's two-part act is back: ⏎ captures the unwritten child
(a note-to-self, the ghost), ⇧⏎ materializes it right away as a task —
a real file with `status: todo`, adopted as-is if a file is already
there. The placeholder reads `+ new child …`, the hint
`⏎ add child · ⇧⏎ add todo`. One rule in `capture`:
a status materializes the captured node wherever its file is created
(`join_content(None, "")` is the empty string, so the root branch is
unchanged when no status is asked for). The drift it fixes: App.vue's
comment still described the old two-part act while the code had lost
it, and the capture docstring claimed ghosts "materialize as todo" —
they materialize statusless. Also: the strip's count appeared twice
when the dots were capped (the `.kids-n` number next to them repeated
the label) — the number is gone, the label carries the count. 143
tests passing.

Postscript: shift-enter "didn't work" at first — the running server's
backend process predated the change, and its old CaptureBody silently
dropped the status the fresh frontend sent (pydantic ignores unknown
fields). The tell: the served `openapi.json` still lacked `status`.
Backend changes need `KT_NO_OPEN=1 bin/kt restart`, not just a rebuild.

**23. The plain dots, grayed** (`78bbb57`)
The non-status bullets were `var(--line-strong)` — light brown, easy to
misread as a status. Now a neutral gray (`#c9c9c9`), clearly "no
status" beside the todo/doing/done colors; one rule, strip and card
dots alike. Also restored: the card's `.kids-n` style, deleted with the
strip's count in 22 but still used by the card — its only count
display.

**24. The archived status** (`e2a9e9d`)
The vocabulary grows to a fixed 4: `todo · doing · done · archived` —
the put-away state for nodes that are finished but kept. One home
(`forest.STATUS_VOCABULARY`), so `split_content`/`join_content` accept
it immediately; the UI gains the segment in the control, a gray dot
and chip (`#8f8f8f` — darker than the plain dot's light gray, so the
two don't blur), and the rotate cycle extends to wrap: todo →
doing → done → archived → todo. DESIGN.md's "fixed 3, forever" is now
"fixed 4" with the change noted, and its stale "capture keys are gone"
line was corrected to the restored two-key act. 147 tests passing.

**25. The archive-done button** (`e2a9e9d`)
The status row gains **archive done** — quiet text, pushed to the
row's right end — which turns every direct child with status done into
archived in one click. Direct children only, no cascade: a done
grandchild stays done. It shows only when a direct child is done, and
disappears once nothing is. One home in the store
(`archive_done_children`), one endpoint (`POST …/archive-done`), and
DESIGN.md's write list now notes it as way 1 in bulk (set the status
line). 150 tests passing.

**26. The delete-archived button** (`278c650`)
To the right of archive done, **delete archived** — only when a direct
child is archived — deletes them all, each with its whole subtree (the
clean two-file delete, way 3 in bulk). It confirms the same way a
single delete does: the names or count, what the subtrees hold, and
that it cannot be undone; on hover it takes the danger tint. One home
in the store (`delete_archived_children`), one endpoint (`POST …/
delete-archived`). The row's buttons sit in one right-aligned group
(`.row-actions`) — the auto margin lives on the group, so the pair
pushes right whichever of the two is visible. 153 tests passing.

**27. The hide-archived toggle** (`e266d5a`)
The settings page gains a toggle switch: **hide archived children** —
a view preference stored per forest in the settings file (the whole
file is written back, so the kt launcher's keys survive). When on, the
store filters at the source — `read_node` and `roots()` skip archived
children and their dots via one shared helper (`_visible_statuses`),
and the counts shrink to the visible — so bullets, cards, and counts
agree everywhere. The payload still reports the true count
(`n_archived`), so **delete archived** keeps its signal, and the
delete path reads statuses directly from the prose: the preference
hides children from the view, never from the files. A `GET …/archived`
listing (preference-blind) feeds the confirm. 159 tests passing. The
row's bulk buttons carry their counts — **archive done (2)**, **delete
archived (1)** — and the settings page groups its two items behind a
dashed separator, headlines bumped to 14px ink.

**28. The capture-as-todo toggle** (`73838d9`)
A third settings item: **new children are todo** — when on, the
capture keys swap: ⏎ creates a todo child, ⇧⏎ an unwritten note; when
off, today's act (⏎ ghost, ⇧⏎ todo). The input's hint mirrors the
setting. With two per-forest preferences sharing one shape, the
mechanism generalized: one `set_preference`/`_preference` pair in the
store, one whitelisted `PUT /api/preferences/{key}` route (unknown
keys 404), and one toggle factory in App.vue. Roots are unaffected —
they have no dash line to promote. 161 tests passing.

Follow-up: the preference now reaches the prose path too. A save that
**inserts** a new dash line materializes it as todo — `diff_dash_
lines` reports insertions (new names the old prose never declared,
rename targets excluded), and `write_prose` materializes them before
the prose write, adopting existing files as-is. Unchanged lines keep
their children's states; off, insertions stay ghosts. 166 tests
passing.

**29. Keyboard controls** (`3ee2268`, `2f5582d`)
ArrowUp and Escape navigate up — to the parent, home at a root — and
they work only when no input or textarea is focused: the keydown fires
on the focused element, so an editable target (or a contenteditable,
or a modified key) swallows the event and typing wins. Escape also
leaves the settings page, returning to wherever the gear was opened
from, and navigates regardless of the panel. The family panel's keys
are NodePage's local state, all in one `onPanelKey` window listener:
closed, ArrowDown opens and ArrowUp navigates; open, ArrowLeft/Right
walk the cards (real focus on the card via `tabindex`, wrapping both
ways), ArrowDown enters the list and moves a row down, ArrowUp moves a
row up — closing the panel from the first row or with nothing
selected — and Enter navigates to the selection. Rows are measured
from the DOM (`cardRows`, a wrapped grid is a run of cards sharing an
`offsetTop`); the vertical move keeps the column where the target row
has one, and ArrowDown stays at the bottom. ArrowDown on a closed
panel opens it with the first card already selected (`nextTick`, the
cards render with the open). Every selection act has one home
(`select(i)`: real focus plus the walked index). A node with no
children still closes on ArrowUp (`moveVertical` handles the empty
list). The
↑ button shares the close-first act (`onUpClick`); the arrow keys no
longer route through App.vue at all. The ↑ close wins over the
hover: after a deliberate close,
the strip's mouseenter is ignored until the mouse leaves the zone —
Chrome re-fires mouseenter when the layout reflows under a stationary
cursor, which would otherwise undo the close. The editable-guard is
one shared helper (`editableTarget`, exported from `useKeyboard`); the
composable keeps only Escape — re-adding ArrowDown there once made
every keypress act twice (both window listeners fired; the row-walk
check went RED with the selection two steps ahead until the arrows
lived in NodePage alone). 166 tests passing.

Postscript: the switch "didn't react" at first — the capture section
had been added to the template without declaring its prop and emit in
`SettingsView` (`captureTodo`, `toggle-capture-todo`), so the handler
fired and the server state flipped while the visual never did: the
template's `captureTodo` was `undefined`, rendering `aria-checked` as
absent. The tell: `aria-checked: null` on the one switch and
`"false" → "true"` on the other. Declared, the real click flips it.

## 2026-11-26

**1. Smooth navigation transitions**
Opening a node, going up, going home, and the jump after a delete now
cross-fade via the View Transition API — the browser snapshots the old
and new states, so there is no enter/exit keyframe bookkeeping, and
unsupported browsers fall back to instant. Only view-level navigations
transition; chip rotations and card operations stay instant on purpose.

**2. All new nodes start statusless** (`fced69d`)
The last asymmetry is gone: opening an unwritten child (and a parent
materialized by capturing into it) creates an **empty** file, same as
new roots — the segmented control or a chip rotation decides the
status later. One rule for every node: nothing is ever born as a task.

**3. Child-count dots on cards** (`9859001`, refined `8168564` → `ccc567d`)
Each card's foot shows a row of tiny dots — one per direct child,
ghosts included; beyond five the number takes over. Visual, not a
text statement: you can see a node's spread at a glance. The foot is
right-aligned and reaches into the card's padding so it lines up
exactly with the corner cross.

**4. A `kt` launcher command** (`commit pending`)
Starting the app was: open a shell, cd into backend, run a venv
command, open the browser. Now: `bin/kt` in the repo, symlinked once
into `~/.local/bin` (already on PATH) — `kt` from anywhere starts the
server detached (nohup, logged to /tmp/kt-server.log) if needed and
opens the app; `kt stop` kills only the `:8000` listener (the Firefox
safety rule, stated in the script's own comment); `kt restart`,
`kt status` round it out.

**5. A quieter port** (`99e10bb`)
8000 is the most-clashed dev port there is, and the env var was the
generic `PORT` — settable by other tools. The app now lives on **8321**
(a quiet corner of the registered range, no well-known service, below
the OS's ephemeral range), overridable with the app-specific `KT_PORT`;
the launcher, the dev proxy, and the README follow.

**6. `kt` bootstraps a fresh clone** (`8bf478a`)
The launcher now installs whatever is missing: it creates the backend
virtualenv and the pip dependencies, runs npm install, and rebuilds
the SPA when source is newer than dist — then starts and opens. A
fresh clone needs nothing but `bin/kt`; the README's from-clone
section leads with it, and `KT_NO_OPEN=1` starts without a browser
(for boot scripts). The install includes the dev extras, so tests run
in a bootstrapped clone.

**7. Status-colored child dots** (`57941a1`)
Each dot in a card's foot is now one direct child, colored by that
child's status — blue todo, amber doing, green done, neutral for
statusless and unwritten. A card shows the family's health at a
glance; the backend supplies the aligned statuses list.

**8. A switchable nodes directory** (`b070160`, rehomed `commit pending`)
The forest's location is now a setting: a "nodes folder" row takes a
path (relative paths resolve against the repo root, ~ works) and
switches forests — created if missing, remembered in the state, the
file watcher restarted on the new directory. The state lives in a
FIXED place (repo `.settings/state.json`) so switching doesn't
scatter it, and a switch resets the last position — meaningless in
another forest. The API test fixture now isolates the state dir too.
The old `last-position.json` and its migration fallback are gone:
`state.json` is the one state file.

**9. A settings page** (`643c3fe`, rehomed `2d6d41b` → `6646d9a`)
The nodes folder moved onto its own view: a ⚙ in the home header —
and on node pages — navigates there and becomes a ← back symbol on
the page. Settings returns to where it came from, unless a forest
switch happened during the visit; pending prose edits flush before
navigating.

**10. A backend-driven folder browser for the forest** (`b93ca0c`, chooser
`026675b`, real navigation `9d35fc0`)
The path display is non-editable text; **choose** opens a modal that
walks the real filesystem through the backend (`GET /api/browse` —
absolute paths walk anywhere, relative resolve against the repo root,
unreadable dirs return an empty list, nonexistent paths are a 400).
The walk starts in the current forest; ↑ up climbs, rows descend,
"choose this folder" switches immediately. This replaces the
`webkitdirectory` chooser: browsers never reveal absolute paths, so
the filesystem walk happens server-side — every folder on disk is now
reachable, empty ones included.

**11. The forests list** (`4a64398`, crosses `commit pending`)
The state grew from a flat `{last_position, nodes_dir}` into a list of
every forest ever chosen, each carrying **its own last position**,
plus which one is current (`{current, forests}` in `state.json`,
migrated once from the flat shape). The settings page lists every
choice as a selectable row — current highlighted, each showing its
saved position — and clicking one switches immediately. Leaving
settings after a switch behaves like an app start: the new forest's
own last position decides where you land. 101 tests passing. Every
row now carries a ✕ (`DELETE /api/nodes-dir`, resolved by the shared
`resolve_dir`): forgetting drops the list entry only — the files on
disk stay untouched — and the forest in use refuses to be forgotten
until you switch away. 104 tests passing.

**12. `kt` installs its own link, and the README catches up** (`dc40877`,
reworked `commit pending`)
The launcher puts the command in the user's own directory: every `kt`
run ensures `~/.local/bin/kt` points at the repo's `bin/kt` — created
if missing, refreshed if the repo moves, silent when already correct;
`kt link` (re)creates it explicitly. The README states that a link
will be created in the user's directory, where it is, and that it is
ensured on every run; the app-state line now describes the forests
list. The repo was pushed to GitLab — `origin/main` tracks everything
through `4ac9ca9` plus this.

**13. One settings file** (`add44fa`)
`.settings/` — a directory holding `state.json` plus the launcher's
`instance` token — collapsed into a single gitignored `settings.json`
at the repo root: `{instance, current, forests}`. Two writers share
the file now, so each preserves the other's keys: the app's state
methods read the whole file, mutate, and write it back whole
(`_read_state`/`_write_state`), and `bin/kt` reads and sets the token
through python3 (`settings_instance`/`write_settings_instance`)
instead of a plain file write. Relative paths still anchor at the repo
root — now the settings file's parent. The flat-state migration keeps
unknown keys too. A test pins the token's survival; 117 tests passing.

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

**10. Drag & drop re-parenting** (`cacd15a`)
Cards on home and node pages are draggable; dropping one onto another
makes the dragged node a child of the target — a real re-parent in the
file model: the dash line scratched from the old parent, referenced in
the new parent's (adopting a matching ghost line instead of duplicating
it), and the file cascade-renames to the new lineage. Refused into the
node's own subtree; ghosts are neither draggable nor targets. The saved
last position follows into the moved subtree — a stale stem would
materialize as a stray on the next open.

**11. The inverse move as a button** (`1194425`)
`⤒ root` on the node page moves the current node to the root level —
one `move` code path now takes `None` for the root level, shared by
drag & drop and the button.

**12. Clashes auto-rename** (`1c84848`)
Moving past a name clash is not an error: the moved node's name gets
numeric suffixes (`x`, `x 2`, `x 3`, …) skipping taken suffixes, so
names stay unique without a dead end. The own-subtree refusal stays —
that is logic, not naming.

**Throughout:** every step committed and tested (70 → 88 passing),
server restarts always killed only the `:8000` listener, and `nodes/`
stayed the raw truth to verify behavior against.

**Open offers:** scrubbing the old committed `nodes/*` files from git
history, pushing to GitLab, or watcher-based diffing of external editor
edits.
