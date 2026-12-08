// The map's force layout: one simulation built from a forest payload, the
// size-dependent forces an open box changes, the settle after an expansion,
// and the pause/resume a hidden view needs. The nodes and links stay the
// view's data — the template draws them; this owns the simulation over them.
import { nextTick, reactive } from 'vue'
import {
  forceCollide,
  forceLink,
  forceManyBody,
  forceSimulation,
  forceX,
  forceY,
} from 'd3-force'
import {
  DEPTH_GAP,
  ancestry,
  boxSize,
  collisionRadius,
  linkDistance,
  mergePositions,
  sameLayout,
} from '../graph/layout'
import { forceTreeRepel } from '../graph/forces'

// A firm depth band: parents settle above their children, while x stays
// free — the map keeps its force-directed feel but the hierarchy reads
// top-down. Too weak and children scatter above their parents.
const DEPTH_STRENGTH = 0.4

// A stiff link keeps a dragged card's kin travelling with it; too weak
// and the edges stretch while the card slides away.
const LINK_STRENGTH = 0.9

// Manage gap between nodes
const EXTRA_GAP = 0;

export function useTreeSimulation({
  nodes,
  links,
  expandedStem,
  rootPositions,
  reduceMotion,
  visible,
  onSettled,
  onFirstLayout,
}) {
  let sim = null

  // the size-dependent forces read the open box: d3 initializes collision
  // radii and link distances once, so an expand/collapse must re-apply them.
  // Width always dominates these circles (190 vs at most the expanded 340),
  // so the collapsed card's content-driven height never moves them.
  const collideRadius = (d) => collisionRadius(boxSize(d.stem, expandedStem.value)) + 10
  const linkGap = (l) =>
    linkDistance(
      boxSize(l.source.stem, expandedStem.value),
      boxSize(l.target.stem, expandedStem.value),
      EXTRA_GAP
    )

  function applySizes() {
    if (!sim) return
    sim.force('collide').radius(collideRadius)
    sim.force('link').distance(linkGap)
  }

  // Rebuild the simulation for a payload: known stems keep their spots, a
  // newcomer spawns beside its parent, and the map nudges rather than
  // reshuffles. The first build ticks out the settle before paint; later
  // payloads reheat gently. A content-only payload earns no rebuild at
  // all — its fields still merge into the rendered nodes.
  function build(payload, { animate = false } = {}) {
    const first = !nodes.length
    const known = new Map(nodes.map((n) => [n.stem, n]))
    const layoutChanged = !sameLayout(payload, nodes)
    const seeded = mergePositions(known, payload)
    const { depth, root } = ancestry(payload)
    const savedRoots = rootPositions() ?? {}
    const next = payload.map((n) => {
      const prev = known.get(n.stem)
      if (prev) {
        // the payload is exactly the fields the map draws: take it whole,
        // so NODE_FIELDS is the one list both this clone and checks read
        Object.assign(prev, n)
        return prev
      }
      const seed = seeded.get(n.stem)
      const saved = !n.parent && !known.has(n.stem) ? savedRoots[n.stem] : null
      const x = !n.parent && Number.isFinite(saved?.x) ? saved.x : seed.x
      const y = !n.parent && Number.isFinite(saved?.y) ? saved.y : seed.y
      return reactive({ ...n, x, y, vx: 0, vy: 0 })
    })
    nodes.splice(0, nodes.length, ...next)

    // rendering fields like `hint` can update without moving anything
    if (!layoutChanged) return

    links.value = payload
      .filter((n) => n.parent)
      .map((n) => ({ source: n.parent, target: n.stem }))

    sim?.stop()
    sim = null
    if (!nodes.length) {
      onSettled() // prune deleted roots
      return
    }

    sim = forceSimulation(nodes)
      .velocityDecay(0.55)
      .alphaDecay(0.035)
      .force(
        'link',
        forceLink(links.value).id((d) => d.stem).distance(linkGap).strength(LINK_STRENGTH),
      )
      .force('charge', forceManyBody().strength(-620).distanceMax(1100))
      .force(
        'collide',
        forceCollide().radius(collideRadius).strength(1),
      )
      .force('x', forceX(0).strength(0.035))
      .force('y', forceY((d) => depth.get(d.stem) * DEPTH_GAP).strength(DEPTH_STRENGTH))
      // nodes of different trees push apart; a tree's own shape still comes
      // from link, charge and collision
      .force('trees', forceTreeRepel(root))
      .on('end', onSettled)
      .stop()

    if (animate && !first) {
      sim.alpha(0.4).restart()
    } else {
      // the first build ticks the settle out before paint; a hidden view
      // settles the same way, so nothing animates behind classic. Run
      // until the sim's own end, so a later resume finds it done.
      for (let i = 0; i < 400 && sim.alpha() > sim.alphaMin(); i++) sim.tick()
      // fit only once the cards are in the DOM: their content-sized heights
      // are the fit's input, and the first paint is where they exist
      nextTick(onFirstLayout)
      onSettled()
    }
  }

  // An open box changed the sizes: re-apply the forces, then settle now or
  // warm — with no frames to animate in, settle on the spot.
  function boxResized() {
    applySizes()
    if (!sim) return
    if (reduceMotion || !visible()) {
      for (let i = 0; i < 120; i++) sim.tick()
    } else {
      sim.alpha(0.35).restart()
    }
  }

  function hide() {
    sim?.stop()
  }

  // resume only a settle that was cut short by leaving, never a finished one
  function show() {
    if (sim && sim.alpha() > sim.alphaMin()) sim.restart()
  }

  function stop() {
    sim?.stop()
  }

  return { build, boxResized, hide, show, stop, getSim: () => sim }
}
