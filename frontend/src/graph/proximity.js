// The map's proximity emphasis: how far a card is from the selected node,
// measured in tree hops, and how strongly it recedes there. Pure policy —
// the view feeds it stems and a 0..1 strength, and gets back the scale and
// opacity to paint. Nothing here touches the DOM, and nothing may use
// Math.random (TREE-VIEW.md §5).

// Full-strength steps by distance 0..4. The selected node and its kin stay
// at full size — the ring and the red/green borders already own those —
// and the map recedes from distance 2 outward. A card 5+ hops away, or in
// another tree entirely, settles on the floor. These are the slider's
// maximum: the default sits at DEFAULT_EMPHASIS, and 0 turns it all off.
const STEPS = [
  { scale: 1, opacity: 1 }, // the selected node
  { scale: 1, opacity: 1 }, // parent and children (the kin colours)
  { scale: 0.81, opacity: 0.84 },
  { scale: 0.68, opacity: 0.6 },
  { scale: 0.54, opacity: 0.38 },
]
const FLOOR = { scale: 0.42, opacity: 0.2 }

// The slider has five stops — off, then quarters up to the full curve —
// so the map is never left at an in-between strength. The starting point
// (and the backend's stored default) is the fourth stop: gentle enough to
// read the map, strong enough to notice the focus.
export const EMPHASIS_STEP = 0.25
export const DEFAULT_EMPHASIS = 0.75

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

// The slider's amount lerps every card from untouched (0) to the step's
// full strength (1); the distance curve itself never changes, so dragging
// the slider moves nothing on the map and only the emphasis deepens.
export function emphasisFor(distance, amount = 1) {
  const step = distance >= FLOOR_DISTANCE ? FLOOR : STEPS[distance]
  const t = Math.min(1, Math.max(0, amount))
  return {
    scale: 1 - t * (1 - step.scale),
    opacity: 1 - t * (1 - step.opacity),
  }
}
