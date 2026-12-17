// The map's force layout: one simulation built from a forest payload, the
// size-dependent forces an open box changes, the settle after an expansion,
// and the pause/resume a hidden view needs. The nodes and links stay the
// view's data — the template draws them; this owns the simulation over them.
import { nextTick, reactive } from 'vue'
import { forceCollide, forceLink, forceSimulation, forceX, forceY } from 'd3-force'
import {
  COLLAPSED_SIZE,
  DEPTH_GAP,
  ancestry,
  boxSize,
  collisionRadius,
  linkDistance,
  mergePositions,
  sameLayout,
  sameSpots,
} from '../graph/layout'
import { forceTreeCircles, forceTreeCharge, forceTreeRepel } from '../graph/forces'

// A firm depth band: parents settle above their children, while x stays
// free — the map keeps its force-directed feel but the hierarchy reads
// top-down. Too weak and children scatter above their parents.
const DEPTH_STRENGTH = 0.4

// A stiff link keeps a dragged card's kin travelling with it; too weak
// and the edges stretch while the card slides away.
const LINK_STRENGTH = 0.9

// The bubble's reserved circle: bigger than the painted ball so the
// balls never touch, but small enough that distant nodes pack far
// denser than full cards ever could.
const BUBBLE_RADIUS = 20

// The frame scheduler: requestAnimationFrame where it exists (the
// browser), a timer elsewhere (the tests) — the landing animates either
// way, and no environment has to stub globals.
const scheduleFrame =
  typeof requestAnimationFrame === 'function'
    ? (fn) => requestAnimationFrame(fn)
    : (fn) => setTimeout(fn, 16)
const cancelFrame =
  typeof cancelAnimationFrame === 'function'
    ? (id) => cancelAnimationFrame(id)
    : (id) => clearTimeout(id)

// The heat the equilibrium is computed at: the hottest any consumer runs
// (the drag's), so a sustained drag holds the settled layout still.
const CONVERGE_ALPHA = 0.6
// The convergence budget: a fixed number of ticks at fixed heat. A
// tolerance never terminates — the margin boundary's limit cycle keeps
// velocities above any small epsilon — and the journey's last pixels are
// asymptotic: what remains after the budget only completes under
// sustained heat, and is a few px where the stock settle left ~77.
const CONVERGE_TICKS = 300
// The heat the animated landing starts at, decaying to rest from there.
// Low on purpose: the boxes separate only at low heat, where the
// collision (position-direct) finally beats the alpha-scaled link and
// charge — a hotter start measured an overlapped end (decay from 0.6
// left the full-forest card re-form with 64 overlapping pairs), because
// its ticks run in the regime where the link still wins and its short
// low-heat tail cannot finish. Every recent fix moved the re-formed
// layouts' start closer to equilibrium (spread family seeds, depth
// bands at a collision diameter, corner-reaching circles, the cold
// start's converge), so this gentle journey suffices.
const LAND_ALPHA = 0.25

// A cross-tree pair's charge share: a ball reserves a fifth of a card's
// circle, so the charge between trees weighs by the endpoints' mean share.
// The within-tree charge stays at full strength whatever the reveal says.
const BUBBLE_REPEL_SHARE = 0.2
const CHARGE_STRENGTH = -620

export function useTreeSimulation({
  nodes,
  links,
  expandedStem,
  reduceMotion,
  visible,
  onFirstLayout,
  onLayoutSettled,
  revealOf,
  scaleOf = () => 1,
  draggedStem = () => null,
  heightOf = () => COLLAPSED_SIZE.h,
}) {
  let sim = null
  // the nodes the simulation currently runs over: the whole forest at the
  // card stops, the focus's neighbourhood in kin-only mode
  let simulated = []
  // what the forces last ran with: the reveal and recede scale of every
  // simulated node — the sizes, link lengths and charge shares. A change
  // means the equilibrium moved and the re-settle must land at it.
  let lastRegime = null
  // the animated landing's loop: its rAF handle and whether one is in flight
  let landRaf = null
  let landing = false
  // the two facts the layout needs from the parent chain — set with the
  // payload, read by the depth bands and the tree repulsion
  let depth = new Map()
  let rootOf = new Map()

  // the size- and reveal-dependent forces read the open box, the slider
  // and the recede: d3 initializes collision radii and link distances
  // once, so an expand/collapse or a stop crossing must re-apply them.
  // Width always dominates the cards' circles (190 vs at most the
  // expanded 340), so the collapsed card's content-driven height never
  // moves them. A bubble reserves its small circle instead — distant
  // nodes pack denser. A card's circle follows its recede scale
  // (scaleOf): the size a card is painted at is the size the layout
  // packs it at, so the dimmed cards hold no space they do not paint.
  const collideRadius = (d) =>
    revealOf(d.stem) === 'bubble'
      ? BUBBLE_RADIUS
      : (collisionRadius({ w: boxSize(d.stem, expandedStem.value).w, h: heightOf(d.stem) }) + 10) *
        scaleOf(d.stem)
  // a cross-tree pair's charge share, by reveal and recede: a ball pushes
  // a fifth as hard as a card, so the charge between trees goes soft in
  // bubble mode, and a pair weighs by the size its endpoints paint at
  const repelScale = (stem) =>
    (revealOf(stem) === 'bubble' ? BUBBLE_REPEL_SHARE : 1) * scaleOf(stem)
  // a link's endpoint is a stem until its force resolves it to the node
  const endpointStem = (endpoint) => (typeof endpoint === 'object' ? endpoint.stem : endpoint)
  // one endpoint's reserved radius: a bubble's small circle, or the card's
  // corner-reaching one at its rendered height and recede scale
  const endpointRadius = (stem) =>
    revealOf(stem) === 'bubble'
      ? BUBBLE_RADIUS
      : collisionRadius({ w: boxSize(stem, expandedStem.value).w, h: heightOf(stem) }) *
        scaleOf(stem)
  // the edge's rest length: the two endpoints' circles touching (layout.js)
  const linkGap = (l) =>
    linkDistance(endpointRadius(endpointStem(l.source)), endpointRadius(endpointStem(l.target)))

  function applySizes() {
    if (!sim) return
    sim.force('collide').radius(collideRadius)
    sim.force('link').distance(linkGap)
  }

  // the regime's simulation input: the nodes the slider reveals, and the
  // edges among them — the link force misreads an edge whose endpoint is
  // not in its node list
  function regimeLinks(list) {
    const stems = new Set(list.map((n) => n.stem))
    return links.value.filter(
      (l) => stems.has(endpointStem(l.source)) && stems.has(endpointStem(l.target)),
    )
  }

  // Every settle's completion is reported, however it finished: the camera
  // may fit what settled.
  function settled() {
    onLayoutSettled?.()
  }

  // A settled layout must sit at the forces' equilibrium: the stock settle
  // dies with alpha before the weak forces finish, so every later reheat
  // kept drifting toward the true equilibrium — a sustained drag compressed
  // the whole forest toward the middle and a regime re-form twitched it.
  // The cold start finishes the journey with a bounded pass at fixed heat;
  // later settles start near equilibrium, so their drift is their own size.
  function converge() {
    if (!sim) return
    sim.alpha(CONVERGE_ALPHA).alphaTarget(CONVERGE_ALPHA)
    for (let i = 0; i < CONVERGE_TICKS; i++) sim.tick()
    sim.alphaTarget(0)
    sim.stop()
  }

  // The animated landing's per-frame work budget: as many simulation
  // ticks as fit, so the journey to the equilibrium finishes in a
  // fraction of the wall-clock without starving the frame.
  const LAND_MS_PER_FRAME = 12

  // A re-formed regime's settle: one gentle decay — the heat starts at
  // LAND_ALPHA and drains to rest. The boxes separate during the motion:
  // the whole journey runs in the regime where the collision beats the
  // link, so there is no hot phase to jostle and no boundary to freeze
  // at. The loop advances several ticks per frame — time-boxed, so a
  // settle finishes in about a second without blocking the main thread.
  // A drag holds the heat for its follow: the loop waits.
  function land() {
    if (!sim) return
    stopLandLoop()
    sim.stop()
    sim.alpha(LAND_ALPHA).alphaTarget(0)
    landing = true
    startLandLoop()
  }

  function startLandLoop() {
    if (landRaf != null || !sim || !landing) return
    const step = () => {
      landRaf = scheduleFrame(step)
      // a drag holds the heat for its follow; do not spend it
      if (draggedStem()) return
      const deadline = performance.now() + LAND_MS_PER_FRAME
      while (performance.now() < deadline) {
        if (sim.alpha() > sim.alphaMin()) {
          sim.tick()
        } else {
          landing = false
          sim.stop()
          stopLandLoop()
          settled()
          return
        }
      }
    }
    landRaf = scheduleFrame(step)
  }

  function stopLandLoop() {
    if (landRaf != null) cancelFrame(landRaf)
    landRaf = null
  }

  // settling a disturbed layout — an applied or released pin map: the
  // visible view lands animated at fixed heat, a hidden one settles
  // synchronously and reports the settle by hand
  function settleJourney() {
    if (!sim) return
    if (reduceMotion || !visible()) {
      converge()
      onLayoutSettled?.()
    } else {
      land()
    }
  }

  // Restore saved placements: every matching stem with a finite `x`/`y`
  // is re-pinned (`fx/fy`) where it was saved and re-settled around;
  // stems with no saved spot, or no longer in the forest, are untouched.
  // The caller checks pin_dragged_nodes; this just applies `pins`.
  function applyPinnedPositions(pins = {}, { skipStem = null } = {}) {
    if (!pins || typeof pins !== 'object') return
    let changed = false
    for (const n of nodes) {
      if (n.stem === skipStem) continue
      const pin = pins[n.stem]
      if (!pin || typeof pin !== 'object') continue
      const x = pin.x
      const y = pin.y
      if (!Number.isFinite(x) || !Number.isFinite(y)) continue
      n.x = x
      n.y = y
      n.fx = x
      n.fy = y
      n.vx = 0
      n.vy = 0
      changed = true
    }
    if (changed) settleJourney()
  }

  // Release spatial pins back to the forces (pin_dragged_nodes switched
  // off): matching stems re-settle; `keepStem` — the open box's own pin
  // — stays. Nothing on disk changes; the saved map is kept.
  function releasePinnedPositions({ keepStem = null } = {}) {
    let changed = false
    for (const n of nodes) {
      if (n.stem === keepStem) continue
      if (n.fx == null && n.fy == null) continue
      n.fx = null
      n.fy = null
      n.vx = 0
      n.vy = 0
      changed = true
    }
    if (changed) settleJourney()
  }

  function makeSim(list, regime) {
    return forceSimulation(list)
      .velocityDecay(0.55)
      .alphaDecay(0.035)
      .force('link', forceLink(regime).id((d) => d.stem).distance(linkGap).strength(LINK_STRENGTH))
      .force(
        'charge',
        forceTreeCharge(rootOf, {
          strength: CHARGE_STRENGTH,
          distanceMax: 1100,
          shareOf: (d) => repelScale(d.stem),
          // the bubble a drag carries claims nothing from its own tree:
          // its full-strength push would hold the kin behind the drag
          carryOf: (d) => draggedStem() === d.stem,
        }),
      )
      .force('collide', forceCollide().radius(collideRadius).strength(1))
      .force('x', forceX(0).strength(0.035))
      .force('y', forceY((d) => depth.get(d.stem) * DEPTH_GAP).strength(DEPTH_STRENGTH))
      // nodes of different trees push apart; a tree's own shape still comes
      // from link, charge and collision. The regime picks the mechanism:
      // card pairs push per node, a regime with balls separates whole trees
      // by their live spreads — kin stays in one tree, so the two never
      // both fire on a pair. Each pair weighs by the size its endpoints
      // paint at (scaleOf), so the space between trees follows the recede
      .force(
        'trees',
        forceTreeRepel(rootOf, {
          cardOf: (d) => revealOf(d.stem) === 'card',
          shareOf: (d) => scaleOf(d.stem),
        }),
      )
      .force(
        'treeCircles',
        forceTreeCircles(rootOf, {
          bubbleOf: (d) => revealOf(d.stem) === 'bubble',
          // the bubble a drag carries is in transit: its tree's circle
          // neither chases it towards the target tree nor flees it
          carryOf: (d) => draggedStem() === d.stem,
        }),
      )
      .on('end', settled)
      .stop()
  }

  // Rebuild the simulation for a payload: known stems keep their spots, a
  // newcomer spawns beside its parent, and the map nudges rather than
  // reshuffles. The first build ticks out the settle before paint; later
  // payloads re-settle through the animated landing. A content-only
  // payload earns no rebuild at all — its fields still merge into the
  // rendered nodes.
  function build(payload, { animate = false } = {}) {
    const first = !nodes.length
    const known = new Map(nodes.map((n) => [n.stem, n]))
    const layoutChanged = !sameLayout(payload, nodes)
    const seeded = mergePositions(known, payload)
    const a = ancestry(payload)
    depth = a.depth
    rootOf = a.root
    const next = payload.map((n) => {
      const prev = known.get(n.stem)
      if (prev) {
        // the payload is exactly the fields the map draws: take it whole,
        // so NODE_FIELDS is the one list both this clone and checks read
        Object.assign(prev, n)
        return prev
      }
      const seed = seeded.get(n.stem)
      return reactive({ ...n, x: seed.x, y: seed.y, vx: 0, vy: 0 })
    })
    // a rename's carried place changes stems but no spot: the sim is still
    // rebuilt (the links and the simulated list must answer the new stems),
    // but the settle is redundant — the layout sits at the converge plateau,
    // and a fresh sim's ticks would twitch the whole map for nothing
    const settledAlready = !first && layoutChanged && sameSpots(next, nodes)
    nodes.splice(0, nodes.length, ...next)

    // rendering fields like `hint` can update without moving anything
    if (!layoutChanged) return false

    links.value = payload
      .filter((n) => n.parent)
      .map((n) => ({ source: n.parent, target: n.stem }))

    sim?.stop()
    sim = null
    stopLandLoop()
    landing = false
    lastRegime = null
    if (!nodes.length) {
      simulated = []
      return true
    }

    // the regime a slider stop brings: kin-only simulates just the focus's
    // neighbourhood, the other stops simulate everything — bubbles at
    // their small size, cards at full
    simulated = nodes.filter((n) => revealOf(n.stem) !== 'hidden')
    sim = makeSim(simulated, regimeLinks(simulated))

    if (settledAlready) {
      // nothing moved: the fresh sim stops where the old one settled, and
      // the regime is already in force — the proximity watcher's reconcile
      // that follows must not read the reset signature as a re-form and
      // land() the whole map for nothing
      sim.stop()
      lastRegime = regimeSignature(simulated)
      settled()
    } else if (animate && !first) {
      // a later payload re-settles through the accelerated landing — the
      // same home a regime re-form uses; the stock d3 decay crawled at one
      // tick per frame and died short of the equilibrium, leaving the
      // layout overlapped whenever a load-time refresh rebuilt the sim
      land()
    } else {
      if (first) {
        converge()
        // a visible cold start finishes with the drain: the plateau
        // converge leaves is overlapped, and with no selection nothing
        // else kicks the drain off — the regime watcher only reconciles
        // when a proximity exists. A hidden view settles the same way.
        if (animate) land()
      } else {
        // a later payload re-settles with the stock decay: the layout is
        // already near equilibrium, so the drift is the change's own size
        for (let i = 0; i < 400 && sim.alpha() > sim.alphaMin(); i++) sim.tick()
      }
      // fit only once the cards are in the DOM: their content-sized heights
      // are the fit's input, and the first paint is where they exist
      nextTick(onFirstLayout)
      // the landing reports the settle itself when it finishes
      if (!(first && animate)) settled()
    }
    return true
  }

  // An open box changed the sizes: re-apply the forces, then settle now or
  // warm — with no frames to animate in, settle on the spot.
  function boxResized() {
    applySizes()
    if (!sim) return
    if (reduceMotion || !visible()) {
      for (let i = 0; i < 120; i++) sim.tick()
      // the manual tick loop fires no sim end: report the settle by hand
      onLayoutSettled?.()
    } else {
      sim.alpha(0.35).restart()
    }
  }

  // A stop crossing re-draws the regime: kin-only drops the hidden nodes
  // and their edges from the simulation (they freeze where they are), the
  // bubble stop packs them at their small size, the card stops restore the
  // full circles. Positions survive on the shared node objects, so a
  // regime keeps its cards where they were and reheats so it lands
  // settled — the slider is a real zoom-out of what the map is, and the
  // relayout it causes is the price the reveal pays. A regime whose
  // membership did not change only re-applies the sizes: d3 re-initializes
  // a force when its accessor is set.
  // the regime's signature: the reveal and recede scale of every
  // simulated node, joined — a change means the forces run with new
  // sizes, link lengths or shares
  const regimeSignature = (list) =>
    list.map((n) => `${revealOf(n.stem)}:${scaleOf(n.stem)}`).join('|')

  function reconcile() {
    if (!sim) return
    const list = nodes.filter((n) => revealOf(n.stem) !== 'hidden')
    const changed =
      list.length !== simulated.length || list.some((n) => !simulated.includes(n))
    const signature = regimeSignature(list)
    if (!changed && signature === lastRegime) {
      // a selection change that alters no reveal and no recede scale — a
      // walk at emphasis 0, where no card recedes — moves no force.
      // Reheating here would re-energize the sim on every keypress and
      // creep the whole forest toward the balance: the twitch. The
      // settled forest stays exactly where it is. Within the recede, a
      // walk changes the scales, so it re-forms and lands at the new
      // equilibrium — the circles the paint implies are the ones the
      // layout must hold.
      return
    }
    simulated = list
    const reformed = signature !== lastRegime
    lastRegime = signature
    applySizes()
    if (changed) {
      // the node list goes first: nodes() re-initializes every force, so
      // the link force's id map holds the new stems — links() then
      // resolves the newly revealed edges (their endpoints may still be
      // raw stems the old regime never resolved) against it. The links
      // first, and d3 resolves them against the OLD list and throws
      // "node not found" on any stem the regime had hidden — the sim
      // then ticks broken edges and the layout dies.
      sim.nodes(list)
      sim.force('link').links(regimeLinks(list))
    }
    if (reduceMotion || !visible()) {
      for (let i = 0; i < 120; i++) sim.tick()
      // the manual tick loop fires no sim end: report the settle by hand
      onLayoutSettled?.()
    } else if (reformed) {
      land()
    } else {
      sim.alpha(0.35).restart()
    }
  }

  function hide() {
    stopLandLoop()
    sim?.stop()
  }

  // resume only a settle that was cut short by leaving, never a finished one
  function show() {
    if (!sim) return
    if (landing) {
      // a landing cut short by leaving resumes where it stopped
      startLandLoop()
      return
    }
    if (sim.alpha() > sim.alphaMin()) sim.restart()
  }

  function stop() {
    sim?.stop()
  }

  return {
    build,
    boxResized,
    reconcile,
    hide,
    show,
    stop,
    getSim: () => sim,
    applyPinnedPositions,
    releasePinnedPositions,
  }
}
