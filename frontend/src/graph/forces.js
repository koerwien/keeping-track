// The tree view's custom forces. A force-directed map with several roots
// needs a rule the stock d3 forces cannot express: nodes in different
// trees push apart, so each root's subtree keeps its own space while a
// tree's internals still come from link, charge and collision
// (TREE-VIEW.md §4).

// Cross-tree repulsion between cards: a linear push between nodes whose
// root stems differ, strongest at contact and fading to nothing at
// `radius`. Alpha scaling matches d3's own forces. Same-tree pairs are
// untouched. A `cardOf` accessor limits the push to pairs of cards — a
// regime of small nodes separates whole trees instead (forceTreeCircles),
// because the per-node pair count would leave a small tree overpowered by
// a big one's pair mass and drifting into its neighbours. A `shareOf`
// accessor weighs each pair by its endpoints' mean — the recede scale, so
// the space between trees follows the size the cards paint at.
export function forceTreeRepel(rootOf, { strength = 4, radius = 2000, cardOf = null, shareOf = () => 1 } = {}) {
  let nodes = []
  let roots = []

  function force(alpha) {
    for (let i = 0; i < nodes.length; i++) {
      const a = nodes[i]
      for (let j = i + 1; j < nodes.length; j++) {
        if (roots[i] === roots[j]) continue
        const b = nodes[j]
        if (cardOf && !(cardOf(a) && cardOf(b))) continue
        const share = (shareOf(a) + shareOf(b)) / 2
        let dx = b.x - a.x
        let dy = b.y - a.y
        let d2 = dx * dx + dy * dy
        if (!d2) {
          // coincident nodes still need an arbitrary direction to part in
          dx = 0.01
          dy = 0.01
          d2 = 0.0002
        }
        const d = Math.sqrt(d2)
        if (d >= radius) continue
        const push = ((radius - d) / radius) * strength * share * alpha
        const ux = dx / d
        const uy = dy / d
        a.vx -= ux * push
        a.vy -= uy * push
        b.vx += ux * push
        b.vy += uy * push
      }
    }
  }

  force.initialize = (list) => {
    nodes = list
    roots = list.map((node) => rootOf.get(node.stem))
  }

  return force
}

// Whole-tree separation for a regime of small nodes: a tree keeps a circle
// proportionate to its live spread — centroid plus farthest node — and two
// trees whose circles come closer than a shared margin push apart along the
// line between their centroids, every member sharing the push. The size of
// the required gap follows the trees, not the node count, so a small tree
// holds its own space instead of bunching against its neighbours. A
// `bubbleOf` accessor gates the force to regimes that have them: whole-tree
// circles would reshape the card layout the per-node repel already sizes.
// A `carryOf` accessor lifts a carried node — the one a drag holds — out of
// its tree's spread: the bubble is in transit, so its tree's circle neither
// chases it towards the target tree nor shoves the tree away from it.
export function forceTreeCircles(
  rootOf,
  { strength = 0.1, margin = 140, bubbleOf = () => false, carryOf = () => false } = {},
) {
  let nodes = []
  let trees = new Map()
  let memberships = []

  function force(alpha) {
    const live = [...trees.values()]
    for (const t of live) {
      t.x = 0
      t.y = 0
      t.n = 0
      t.r = 0
      t.bubbles = false
      t.carried = 0
    }
    for (let i = 0; i < nodes.length; i++) {
      if (carryOf(nodes[i])) {
        memberships[i].carried += 1
        continue
      }
      const t = memberships[i]
      t.x += nodes[i].x
      t.y += nodes[i].y
      t.n += 1
      if (bubbleOf(nodes[i])) t.bubbles = true
    }
    for (const t of live) {
      if (!t.n) continue // every member carried: the tree is in transit
      t.x /= t.n
      t.y /= t.n
    }
    for (let i = 0; i < nodes.length; i++) {
      if (carryOf(nodes[i])) continue
      const t = memberships[i]
      if (!t.n) continue
      const d = Math.hypot(nodes[i].x - t.x, nodes[i].y - t.y)
      if (d > t.r) t.r = d
    }
    for (let i = 0; i < live.length; i++) {
      const a = live[i]
      for (let j = i + 1; j < live.length; j++) {
        const b = live[j]
        // a tree with a member in transit holds no claim: its circle
        // would chase the carried node into the target tree and shove
        // the tree back away from it
        if (a.carried || b.carried) continue
        if (!a.n || !b.n) continue // a wholly carried tree holds no space
        if (!a.bubbles && !b.bubbles) continue
        let dx = b.x - a.x
        let dy = b.y - a.y
        let d2 = dx * dx + dy * dy
        if (!d2) {
          // coincident trees still need an arbitrary direction to part in
          dx = 0.01
          dy = 0.01
          d2 = 0.0002
        }
        const d = Math.sqrt(d2)
        const required = a.r + b.r + margin
        if (d >= required) continue
        const push = (required - d) * strength * alpha
        const ux = dx / d
        const uy = dy / d
        for (const node of a.members) {
          if (carryOf(node)) continue // a carried node answers to the hand
          node.vx -= ux * push
          node.vy -= uy * push
        }
        for (const node of b.members) {
          if (carryOf(node)) continue
          node.vx += ux * push
          node.vy += uy * push
        }
      }
    }
  }

  force.initialize = (list) => {
    nodes = list
    trees = new Map()
    memberships = []
    for (const node of list) {
      const r = rootOf.get(node.stem)
      let t = trees.get(r)
      if (!t) {
        t = { x: 0, y: 0, n: 0, r: 0, bubbles: false, members: [] }
        trees.set(r, t)
      }
      t.members.push(node)
      memberships.push(t)
    }
  }

  return force
}

// The charge, weighed per pair: same-tree pairs at full strength, so a
// tree's internals keep their shape from link, charge and collision;
// cross-tree pairs by the endpoints' shares (the mean), so the space
// between trees belongs to the weighed charge and the tree-separation
// forces (forceTreeRepel for cards, forceTreeCircles for a regime with
// bubbles). Same math as d3's own manyBody — a constant push per
// pair with a 1/d falloff, limited close, fading to nothing at
// `distanceMax`. Alpha scaling matches d3. A `carryOf` accessor lifts a
// carried node's charge off its own tree: the full-strength push would
// hold the kin behind while the drag carries the node away — the stiff
// link carries them along instead.
export function forceTreeCharge(
  rootOf,
  { strength = -620, distanceMax = 1100, shareOf = () => 1, carryOf = () => false } = {},
) {
  let nodes = []
  let roots = []

  function force(alpha) {
    for (let i = 0; i < nodes.length; i++) {
      const a = nodes[i]
      for (let j = i + 1; j < nodes.length; j++) {
        const b = nodes[j]
        const sameTree = roots[i] === roots[j]
        // a carried node's charge claims nothing from its own tree; its
        // push on other trees stays — the target tree makes room
        if (sameTree && (carryOf(a) || carryOf(b))) continue
        const share = sameTree ? 1 : (shareOf(a) + shareOf(b)) / 2
        const w = strength * share * alpha
        if (!w) continue
        let dx = b.x - a.x
        let dy = b.y - a.y
        let l = dx * dx + dy * dy
        if (!l) {
          // coincident nodes still need an arbitrary direction to part in
          dx = 0.01
          dy = 0.01
          l = 0.0002
        }
        if (l >= distanceMax * distanceMax) continue
        if (l < 1) l = Math.sqrt(l) // d3's distanceMin limit, so close pairs never explode
        a.vx += (dx * w) / l
        a.vy += (dy * w) / l
        b.vx -= (dx * w) / l
        b.vy -= (dy * w) / l
      }
    }
  }

  force.initialize = (list) => {
    nodes = list
    roots = list.map((node) => rootOf.get(node.stem))
  }

  return force
}
