// The tree view's custom forces. A force-directed map with several roots
// needs a rule the stock d3 forces cannot express: nodes in different
// trees push apart, so each root's subtree keeps its own space while a
// tree's internals still come from link, charge and collision
// (TREE-VIEW.md §4).

// Cross-tree repulsion: a linear push between nodes whose root stems
// differ, strongest at contact and fading to nothing at `radius`. Alpha
// scaling matches d3's own forces. Same-tree pairs are untouched.
export function forceTreeRepel(rootOf, { strength = 4, radius = 2000 } = {}) {
  let nodes = []
  let roots = []

  function force(alpha) {
    for (let i = 0; i < nodes.length; i++) {
      const a = nodes[i]
      for (let j = i + 1; j < nodes.length; j++) {
        if (roots[i] === roots[j]) continue
        const b = nodes[j]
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
        const push = ((radius - d) / radius) * strength * alpha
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
