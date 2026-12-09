// Dragging a bubble towards another tree must not shove the dragged
// node's whole tree away, and a drag far past the other trees must carry
// the tree along instead of stretching it: the kin travel with the
// dragged card (the stiff link), and no force holds them behind. The full
// simulation runs here — build, settle, then the drag's pinned steps and
// frames — with the same regime the bubble stop brings (the focus's kin
// as cards, the rest of the forest as bubbles).

import { ref } from 'vue'
import { describe, expect, it, beforeEach } from 'vitest'
import { useTreeSimulation } from '../src/composables/useTreeSimulation'
import { useTreeDrag } from '../src/composables/useTreeDrag'
import { graphDistances, revealFor } from '../src/graph/proximity'
import { collisionRadius, COLLAPSED_SIZE, linkDistance } from '../src/graph/layout'

beforeEach(() => {
  globalThis.requestAnimationFrame = () => 1
  globalThis.cancelAnimationFrame = () => {}
})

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

// The drag: pin the bubble under the pointer (moveNodeDrag +
// placeDraggedAt) and travel to `stop` in steps, real frames between
// each. alphaTarget 0.6 is what the drag sets (useTreeDrag's
// DRAG_ALPHA); manual ticks are the frames the running sim would take.
// Returns where the kin stood before.
function drag({ nodes, simulation, draggingStem, stop }) {
  const dapt = at(nodes, 'Fokus_ai_dapt')
  const parent = at(nodes, 'Fokus_ai')
  const root = at(nodes, 'Fokus')
  const before = {
    parent: { x: parent.x, y: parent.y },
    root: { x: root.x, y: root.y },
    travel: stop.x - dapt.x,
  }
  const sim = simulation.getSim()
  sim.alphaTarget(0.6)
  draggingStem.value = dapt.stem
  dapt.fx = dapt.x
  dapt.fy = dapt.y
  const start = { x: dapt.x, y: dapt.y }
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
  return { dapt, parent, root, before }
}

describe('dragging a bubble across trees', () => {
  it('holds the whole layout still while a drag has barely travelled', () => {    const { nodes, simulation, draggingStem } = makeLayout()
    // the gesture machine over the real simulation; restart is stubbed so
    // the wake is observed without d3's background timer
    const restarts = []
    const sim = simulation.getSim()
    const drag = useTreeDrag({
      surface: ref(null),
      camera: ref({ x: 0, y: 0, k: 1 }),
      simNodes: nodes,
      getSim: () => sim,
      pan: () => {},
      stopCameraGlide: () => {},
      isRenaming: () => false,
      isPinned: () => false,
      reduceMotion: false,
      onReparent: () => {},
      onPlace: () => {},
      onBackgroundClick: () => {},
    })
    const realRestart = sim.restart.bind(sim)
    sim.restart = () => restarts.push(1)

    const grabbed = at(nodes, 'Fokus_ai_dapt')
    const before = nodes.map((n) => ({ stem: n.stem, x: n.x, y: n.y }))
    const card = { dataset: { stem: grabbed.stem }, setPointerCapture: () => {} }
    const press = {
      button: 0,
      pointerId: 1,
      clientX: 0,
      clientY: 0,
      target: { closest: (sel) => (sel.includes('tree-bubble') ? card : null) },
    }
    drag.onPointerDown(press)
    // a few pixels: past the click slop, well under the travel threshold
    drag.onPointerMove({ pointerId: 1, clientX: 10, clientY: 0 })
    expect(restarts).toEqual([]) // the layout never woke — no frames to take

    // only the grabbed card moved; every other node stands exactly where
    // it stood, so starting to drag does nothing to the whole layout
    for (const n of nodes) {
      if (n === grabbed) continue
      const was = before.find((b) => b.stem === n.stem)
      expect(n.x).toBe(was.x)
      expect(n.y).toBe(was.y)
    }

    // travelling further wakes the layout: the neighbours make room
    drag.onPointerMove({ pointerId: 1, clientX: 60, clientY: 0 })
    expect(restarts.length).toBe(1)
    realRestart()
    draggingStem.value = null
    sim.alphaTarget(0).stop()
  })

  it('keeps a settled layout still when the sim runs hot', () => {
    // the settle lands at the forces' equilibrium, so a sustained hot
    // reheat — what a drag wake holds for the whole drag — moves nothing:
    // small changes must not rearrange a settled forest
    const { nodes, simulation } = makeLayout()
    const sim = simulation.getSim()
    const before = nodes.map((n) => ({ stem: n.stem, x: n.x, y: n.y }))
    sim.alpha(0.6).alphaTarget(0.6)
    for (let f = 0; f < 200; f++) sim.tick()
    sim.alphaTarget(0).stop()
    for (const n of nodes) {
      const was = before.find((b) => b.stem === n.stem)
      const moved = Math.hypot(n.x - was.x, n.y - was.y)
      expect(moved).toBeLessThan(2)
    }
  })

  it('keeps the dragged bubble\'s tree from sliding away', () => {
    const { nodes, simulation, draggingStem } = makeLayout()
    const target = at(nodes, 'mytest')
    const { dapt, parent, root, before } = drag({
      nodes,
      simulation,
      draggingStem,
      stop: { x: target.x - 60, y: target.y },
    })

    // the whole fokus tree must not have fled the dragged bubble: the
    // parent card and the root stay where the drag found them (the stiff
    // link pulls kin *with* the card, the forces do not push them off)
    expect(parent.x).toBeGreaterThanOrEqual(before.parent.x - 30)
    expect(root.x).toBeGreaterThanOrEqual(before.root.x - 30)

    // the link to the dragged bubble must not stretch apart: its rest
    // length is the two reserved circles touching
    const rest = linkDistance(BUBBLE_RADIUS, cardRadius)
    const stretched = Math.hypot(parent.x - dapt.x, parent.y - dapt.y)
    expect(stretched).toBeLessThan(rest * 1.6)
  })

  it('carries the tree along when the drag goes far past the other trees', () => {
    const { nodes, simulation, draggingStem } = makeLayout()
    const target = at(nodes, 'mytest')
    const { dapt, parent, root, before } = drag({
      nodes,
      simulation,
      draggingStem,
      stop: { x: target.x + 200, y: target.y }, // well past the mytest tree
    })

    // the kin travel with the drag: the parent and the root move right
    // with the bubble instead of staying behind while the links stretch
    expect(parent.x - before.parent.x).toBeGreaterThan(before.travel * 0.4)
    expect(root.x - before.root.x).toBeGreaterThan(before.travel * 0.2)

    // and the links hold: the parent never lags far behind the bubble
    const rest = linkDistance(BUBBLE_RADIUS, cardRadius)
    const stretched = Math.hypot(parent.x - dapt.x, parent.y - dapt.y)
    expect(stretched).toBeLessThan(rest * 2)
  })
})
