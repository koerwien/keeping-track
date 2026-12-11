// The tree view's pure geometry: where the force simulation starts, how
// big a node box is, and how nodes keep their places across refreshes.
// Nothing here touches the DOM, and nothing may use Math.random(): the
// map's stability rests on these functions being deterministic
// (TREE-VIEW.md §4).

const SPREAD = 620 // roots seed inside this square
const CHILD_RADIUS = 60 // a child starts about this far from its parent

// a collapsed card is width-fixed and as tall as its content needs: the
// map measures the rendered card, so a bare stub stays short while a card
// with a hint grows to hold it. The constant is the fallback (and the
// min-height the card never goes under).
export const COLLAPSED_SIZE = { w: 190, h: 48 }
export const EXPANDED_SIZE = { w: 340, h: 270 }
// one tree level's vertical distance in the map's depth bands: at least
// one collision diameter (2 x (max(190, 48) / 2 + 10) = 210), or the
// bands force adjacent levels' cards closer than their circles allow and
// the layout settles overlapped
export const DEPTH_GAP = 220

// FNV-1a, 32-bit: tiny, stable across platforms, no dependency
export function hash(text) {
  let h = 2166136261
  for (let i = 0; i < text.length; i++) {
    h ^= text.charCodeAt(i)
    h = Math.imul(h, 16777619)
  }
  return h >>> 0
}

// [0, 1) from a hash — a stable stand-in for Math.random
function unit(h) {
  return (h % 100000) / 100000
}

// The seed point for one stem. A root lands on a stable spot of its own;
// a child lands fanned evenly around its parent — its index in the sorted
// sibling order sets the angle (canonical, so payload order never
// matters) and the ring widens with the family, so a big family seeds
// spread instead of clustered or stacked.
export function seedPosition(stem, parent = null, index = 0, siblings = 1) {
  const h = hash(stem)
  if (!parent) {
    return {
      x: (unit(h) * 2 - 1) * SPREAD,
      y: (unit(hash(`${stem}#y`)) * 2 - 1) * SPREAD,
    }
  }
  const angle =
    (index / siblings) * Math.PI * 2 +
    unit(hash(`${parent}#fan`)) * Math.PI * 2
  // the family's ring: wide enough that `siblings` cards — 190 px of
  // collision circle each — fit around the parent without stacking; a
  // lone child keeps the narrow hash-varied ring
  const spread =
    siblings > 1 ? 190 / (2 * Math.sin(Math.PI / siblings)) : 0
  const radius = Math.max(
    CHILD_RADIUS * (0.8 + 0.4 * unit(hash(`${stem}#radius`))),
    spread,
  )
  return {
    x: parent.x + Math.cos(angle) * radius,
    y: parent.y + Math.sin(angle) * radius,
  }
}

// Positions for a payload: known stems keep the position they had, so a
// watcher refresh nudges rather than reshuffles; a rename keeps its
// place — a newcomer that re-occupies a vanished stem's slot (same
// parent, same line index) inherits its spot, so an edited dash line
// never respawns its node across the map; the remaining newcomers spawn
// next to their parent, seeded first when the parent is new too. Order
// never matters for the seeds, and stems the payload no longer holds are
// dropped.
export function mergePositions(previous, nodes) {
  const next = new Map()
  for (const node of nodes) {
    if (previous?.has(node.stem)) next.set(node.stem, previous.get(node.stem))
  }
  const pending = nodes.filter((n) => !next.has(n.stem))
  const carried = renameSpots(previous, nodes, next)
  // the families among the pending: each child's index in the SORTED
  // sibling order sets its fan angle — canonical, so payload order never
  // matters — and the ring widens with the family size
  const families = new Map()
  for (const n of pending) {
    if (n.parent) {
      if (!families.has(n.parent)) families.set(n.parent, [])
      families.get(n.parent).push(n.stem)
    }
  }
  const fanIndex = new Map()
  for (const stems of families.values()) {
    stems.sort()
    stems.forEach((stem, i) => fanIndex.set(stem, i))
  }
  let placed = true
  while (pending.length && placed) {
    placed = false
    for (let i = pending.length - 1; i >= 0; i--) {
      const n = pending[i]
      if (n.parent && !next.has(n.parent)) continue // its parent comes first
      next.set(
        n.stem,
        carried.get(n.stem) ??
          seedPosition(
            n.stem,
            n.parent ? next.get(n.parent) : null,
            fanIndex.get(n.stem) ?? 0,
            families.get(n.parent)?.length ?? 1,
          ),
      )
      pending.splice(i, 1)
      placed = true
    }
  }
  // a payload whose parent is missing (never in practice: a visible child
  // has a visible parent) still gets a place instead of vanishing
  for (const n of pending) next.set(n.stem, carried.get(n.stem) ?? seedPosition(n.stem))
  return next
}

// The spots a rename inherits. A rename cascades through filenames, so the
// renamed node and its whole subtree arrive as new stems; each keeps its
// place by re-occupying the vanished stem's slot — same parent (or the
// same carried parent, down a cascaded rename), same line index among its
// children. `previous` iterates in the old payload order (build splices
// payload order in), `nodes` in the new one; both orders are the dash
// lines', which a rename leaves alone. Returns a map from newcomer stems
// to the {x, y} they inherit.
function renameSpots(previous, nodes, next) {
  const carried = new Map()
  if (!previous) return carried
  // sibling lists in line order, keyed by parent stem (null = the roots)
  const oldByParent = new Map()
  for (const [stem, node] of previous) {
    const parent = node.parent ?? null
    if (!oldByParent.has(parent)) oldByParent.set(parent, [])
    oldByParent.get(parent).push(stem)
  }
  const newByParent = new Map()
  for (const n of nodes) {
    const parent = n.parent ?? null
    if (!newByParent.has(parent)) newByParent.set(parent, [])
    newByParent.get(parent).push(n.stem)
  }
  // walk the new forest from the roots: a known stem corresponds to
  // itself; a newcomer corresponds to the vanished old stem at its slot
  // index, and its descendants then correspond under it
  const oldStemOf = new Map() // new stem → old stem
  const queue = [null]
  while (queue.length) {
    const parent = queue.shift()
    const oldParent = parent === null ? null : oldStemOf.get(parent)
    if (parent !== null && oldParent === undefined) continue // no slot: it seeds
    const oldSibs = oldByParent.get(oldParent) ?? []
    const newSibs = newByParent.get(parent) ?? []
    for (let i = 0; i < newSibs.length; i++) {
      const stem = newSibs[i]
      if (next.has(stem)) {
        oldStemOf.set(stem, stem)
        queue.push(stem)
        continue
      }
      const old = oldSibs[i]
      if (old === undefined || next.has(old)) continue // an insertion, not a rename
      oldStemOf.set(stem, old)
      queue.push(stem)
      const spot = previous.get(old)
      if (Number.isFinite(spot?.x) && Number.isFinite(spot?.y))
        carried.set(stem, { x: spot.x, y: spot.y })
    }
  }
  return carried
}

export function seedForest(nodes) {
  return mergePositions(null, nodes)
}

// The two facts the map's layout needs from the parent chain, in one walk:
// each node's depth (roots 0, a child one below its parent) and the root
// stem of its tree. A parent missing from the payload (never in practice)
// counts as a root. ForceY targets depth bands so parents settle above
// their children; the root separates the trees (TREE-VIEW.md §4).
export function ancestry(nodes) {
  const byStem = new Map(nodes.map((n) => [n.stem, n]))
  const depth = new Map()
  const root = new Map()
  const walk = (stem) => {
    if (depth.has(stem)) return
    const node = byStem.get(stem)
    if (!node?.parent || !byStem.has(node.parent)) {
      depth.set(stem, 0)
      root.set(stem, stem)
      return
    }
    walk(node.parent)
    depth.set(stem, depth.get(node.parent) + 1)
    root.set(stem, root.get(node.parent))
  }
  for (const n of nodes) walk(n.stem)
  return { depth, root }
}

// The payload fields the map draws. `forest_payload` emits them, the
// clone keeps them, and `sameForest` compares them; one list, so a new
// field can't reach two of the three and silently miss the others.
export const NODE_FIELDS = [
  'name',
  'parent',
  'status',
  'ghost',
  'hint',
  'n_children',
  'n_done',
  'n_archived',
  'pinned',
]

// Is a fresh payload the same forest the map already holds? A push
// repeats the payload even when nothing changed; an identical one earns
// no rebuild, so a classic↔tree round trip never re-runs the simulation.
// Order is irrelevant — the map is keyed by stem.
export function sameForest(next, current) {
  if (next.length !== current.length) return false
  const byStem = new Map(current.map((n) => [n.stem, n]))
  return next.every((n) => {
    const old = byStem.get(n.stem)
    return !!old && NODE_FIELDS.every((field) => old[field] === n[field])
  })
}

// Fields that can move a node. Content-only changes — notably `hint` —
// update the card in place but never reheat the force simulation.
export const LAYOUT_FIELDS = [
  'name',
  'parent',
  'status',
  'ghost',
  'n_children',
  'n_done',
  'n_archived',
  'pinned',
]

// Same nodes in, same layout out. Order is irrelevant; count, stem and
// every layout-relevant field must match. `hint` is deliberately absent.
export function sameLayout(next, current) {
  if (next.length !== current.length) return false
  const byStem = new Map(current.map((n) => [n.stem, n]))
  return next.every((n) => {
    const old = byStem.get(n.stem)
    return !!old && LAYOUT_FIELDS.every((field) => old[field] === n[field])
  })
}

// Same spots in, same spots out: the multiset of x/y, order and stems
// irrelevant. A refresh that changed stems but no position — a rename
// whose place carried — moved nothing, so the rebuilt sim has nothing to
// settle: the layout sits at the converge plateau, and a fresh sim's
// ticks would only twitch the whole map toward the true equilibrium.
export function sameSpots(next, current) {
  if (next.length !== current.length) return false
  const counts = new Map()
  for (const n of current) {
    const key = `${n.x},${n.y}`
    counts.set(key, (counts.get(key) ?? 0) + 1)
  }
  return next.every((n) => {
    const key = `${n.x},${n.y}`
    const left = counts.get(key) ?? 0
    if (left <= 0) return false
    counts.set(key, left - 1)
    return true
  })
}

export function boxSize(stem, expandedStem) {
  return stem === expandedStem ? EXPANDED_SIZE : COLLAPSED_SIZE
}

// d3-force collides circles, so a box's reserved circle must reach its
// farthest corner — the corner distance, not the longer side's half,
// or tall cards (hints) graze their neighbours
export function collisionRadius(size) {
  return Math.hypot(size.w, size.h) / 2
}

// An edge's rest length: the two endpoints' reserved circles touching, so
// the straight line between two centres exits each box before it exits
// its circle and never hides under one. Radii in, so a card's
// corner-reaching circle and a bubble's small dot circle mix freely.
export function linkDistance(radiusA, radiusB) {
  return radiusA + radiusB
}
