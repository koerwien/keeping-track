// Dragging a bubble towards another tree must not shove the dragged
// node's whole tree away: the kin travel with the dragged card (the stiff
// link), and the tree it belongs to holds its ground. The full simulation
// runs here — build, settle, then the drag's pinned steps and frames —
// with the same regime the bubble stop brings (the focus's kin as cards,
// the rest of the forest as bubbles).

import { ref } from 'vue'
import { describe, expect, it } from 'vitest'
import { useTreeSimulation } from '../src/composables/useTreeSimulation'
import { graphDistances, revealFor } from '../src/graph/proximity'
import { collisionRadius, COLLAPSED_SIZE, linkDistance } from '../src/graph/layout'

// The regime's stops, mirrored from the view: the bubble stop (0.75) keeps
// the selected node's kin as cards and everything else as bubbles.
const EMPHASIS = 0.75
const SELECTED = 'Fokus'
const KIN = new Set([SELECTED, 'Fokus_ai'])

// A dragged card's bubble reserves this circle (useTreeSimulation's
// BUBBLE_RADIUS); a card's reserved circle reaches its corners plus 10.
const BUBBLE_RADIUS = 20
const cardRadius = collisionRadius(COLLAPSED_SIZE) + 10

function node(stem, parent = null) {
  return {
    stem,
    name: stem,
    parent,
    status: null,
    ghost: false,
    hint: '',
    n_children: 0,
    n_done: 0,
    n_archived: 0,
    pinned: false,
  }
}

// The user's forest: the fokus tree with the ai → dapt branch, and the
// mytest tree to its right. `dapt` sits two hops from the focus, so the
// bubble stop paints it as a bubble — the one the drag moves.
const payload = [
  node('Fokus'),
  node('Fokus_ai', 'Fokus'),
  node('Fokus_ai_dapt', 'Fokus_ai'),
  node('mytest'),
  node('mytest_x', 'mytest'),
]

function makeLayout() {
  const nodes = []
  const links = ref([])
  // the drag's state, the same ref useTreeDrag exposes: set on first
  // movement, cleared on release
  const draggingStem = ref(null)
  const distances = graphDistances(payload, SELECTED)
  const simulation = useTreeSimulation({
    nodes,
    links,
    expandedStem: ref(null),
    reduceMotion: false,
    visible: () => true,
    onFirstLayout: () => {},
    onLayoutSettled: () => {},
    revealOf: (stem) => revealFor(distances.get(stem) ?? 99, EMPHASIS, KIN.has(stem)),
    draggedStem: () => draggingStem.value,
  })
  simulation.build(payload)
  return { nodes, simulation, draggingStem }
}

function at(nodes, stem) {
  return nodes.find((n) => n.stem === stem)
}

describe('dragging a bubble across trees', () => {
  it('keeps the dragged bubble\'s tree from sliding away', () => {
    const { nodes, simulation, draggingStem } = makeLayout()
    const dapt = at(nodes, 'Fokus_ai_dapt')
    const parent = at(nodes, 'Fokus_ai')
    const root = at(nodes, 'Fokus')
    const target = at(nodes, 'mytest')

    const parentBefore = { x: parent.x, y: parent.y }
    const rootBefore = { x: root.x, y: root.y }

    // the drag: pin the bubble under the pointer (moveNodeDrag +
    // placeDraggedAt) and travel towards the mytest root in steps, real
    // frames between each. alphaTarget 0.3 is what the drag sets; manual
    // ticks are the frames the running sim would take.
    const sim = simulation.getSim()
    sim.alphaTarget(0.3)
    draggingStem.value = dapt.stem
    dapt.fx = dapt.x
    dapt.fy = dapt.y
    const start = { x: dapt.x, y: dapt.y }
    const stop = { x: target.x - 60, y: target.y }
    const steps = 10
    for (let i = 1; i <= steps; i++) {
      const t = i / steps
      dapt.fx = start.x + (stop.x - start.x) * t
      dapt.fy = start.y + (stop.y - start.y) * t
      dapt.x = dapt.fx
      dapt.y = dapt.fy
      for (let f = 0; f < 8; f++) sim.tick()
    }
    sim.alphaTarget(0).stop()
    draggingStem.value = null

    // the whole fokus tree must not have fled the dragged bubble: the
    // parent card and the root stay where the drag found them (the stiff
    // link pulls kin *with* the card, the forces do not push them off)
    expect(parent.x).toBeGreaterThanOrEqual(parentBefore.x - 30)
    expect(root.x).toBeGreaterThanOrEqual(rootBefore.x - 30)

    // the link to the dragged bubble must not stretch apart: its rest
    // length is the two reserved circles touching
    const rest = linkDistance(BUBBLE_RADIUS, cardRadius)
    const stretched = Math.hypot(parent.x - dapt.x, parent.y - dapt.y)
    expect(stretched).toBeLessThan(rest * 1.6)
  })
})
