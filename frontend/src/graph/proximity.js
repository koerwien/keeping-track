// The map's proximity emphasis: how far a card is from the selected node,
// measured in tree hops, and how strongly it recedes there. Pure policy —
// the view feeds it stems and the slider's emphasis (0..1, higher means
// the stronger the focus), and gets back the scale and opacity to
// paint. Nothing here touches the DOM, and nothing may use
// Math.random (TREE-VIEW.md §5).

// Full-strength steps by distance 0..4. The selected node and its kin stay
// at full size — the ring and the red/green borders already own those —
// and the map recedes from distance 2 outward. A card 5+ hops away, or in
// another tree entirely, settles on the floor. These are the slider's
// maximum; only the three card stops consult them.
const STEPS = [
  { scale: 1, opacity: 1 }, // the selected node
  { scale: 1, opacity: 1 }, // parent and children (the kin colours)
  { scale: 0.81, opacity: 0.84 },
  { scale: 0.68, opacity: 0.6 },
  { scale: 0.54, opacity: 0.38 },
]
const FLOOR = { scale: 0.42, opacity: 0.2 }

// The slider has five stops: the untouched forest at 0, the recede curve
// at 0.25 and 0.5 — strongest at 0.5 — the kin with the rest of the forest
// as bubbles at 0.75, and the kin alone at 1. The starting point (and the
// backend's stored default) is 0.25: every card, at a medium recede.
export const EMPHASIS_STEP = 0.25
export const DEFAULT_EMPHASIS = 0.25

// What the map paints at one distance for a slider stop. The selected
// node's kin — the node, its parent, its children and its siblings, the
// same set the kin classes and Space's kin-fit use — is always a full
// card at every stop; siblings sit at 2 hops but are never hidden or
// bubbled. Everything else follows the stop: the highest hides it, the
// second-highest paints it as a structure bubble, the three lower stops
// paint the recede curve. Pure policy — the view and the simulation both
// read it, so the paint and the layout cannot drift.
export function revealFor(distance, emphasis, kin = false) {
  if (kin || distance <= 1) return 'card'
  if (emphasis >= 1) return 'hidden'
  if (emphasis > 0.5) return 'bubble'
  return 'card'
}

// The distance at which the floor takes over; exported so tests and the
// docs share the one number.
export const FLOOR_DISTANCE = STEPS.length

// Undirected hops over parent links. A card's distance is what it takes to
// walk to the selected node, whichever way the links point — so a sibling
// is 2 (up to the parent, down again). Stems in another tree are simply
// absent from the map: the caller reads that as "as far as it gets".
export function graphDistances(nodes, from) {
  const neighbors = new Map()
  const link = (stem) => {
    if (!neighbors.has(stem)) neighbors.set(stem, [])
    return neighbors.get(stem)
  }
  for (const n of nodes) {
    link(n.stem)
    if (n.parent == null) continue
    link(n.stem).push(n.parent)
    link(n.parent).push(n.stem)
  }

  const distances = new Map([[from, 0]])
  const queue = [from]
  for (let i = 0; i < queue.length; i++) {
    const stem = queue[i]
    for (const next of link(stem)) {
      if (distances.has(next)) continue
      distances.set(next, distances.get(stem) + 1)
      queue.push(next)
    }
  }
  return distances
}

// The slider reads as a zoom-in from overview to focus: the higher it
// sits, the stronger the recede — at 0.5 the full curve, at 0.25
// five-eighths of it, at 0 nothing at all, the whole forest clear.
// Crossing above 0.5 changes the regime instead: the simulation
// re-settles around what the slider reveals. The distance curve itself
// never changes; only how much of it the slider applies.
export function emphasisFor(distance, amount = 1) {
  const step = distance >= FLOOR_DISTANCE ? FLOOR : STEPS[distance]
  // 2.5 so the 0.25 stop paints five-eighths of the curve — half read too
  // faint next to the untouched forest — while 0.5 still clamps at full
  const t = Math.min(1, Math.max(0, amount * 2.5))
  return {
    scale: 1 - t * (1 - step.scale),
    opacity: 1 - t * (1 - step.opacity),
  }
}
