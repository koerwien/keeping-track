// Editing a dash line's name renames the node's file — and cascades down
// its subtree — so the refreshed payload arrives with new stems. The map
// must not twitch for that: the renamed node inherits its old place
// (mergePositions's slot matching), the rebuilt simulation stops where the
// old one settled (nothing moved), and the regime stays in force — the
// view's proximity watcher calls reconcile right after the build, and with
// the reset signature it read the no-op as a re-form and land()ed the
// settled map: the twitch. A session's map builds hidden (classic mode at
// startup), so it sits at the converge plateau, and that landing drifts
// the whole forest toward the true equilibrium.

import { ref } from 'vue'
import { describe, expect, it, beforeEach } from 'vitest'
import { useTreeSimulation } from '../src/composables/useTreeSimulation'
import { graphDistances, revealFor } from '../src/graph/proximity'

beforeEach(() => {
  // frames are pumped by hand, so a landing that starts really moves nodes
  globalThis.frames = new Set()
  globalThis.requestAnimationFrame = (fn) => (globalThis.frames.add(fn), 1)
  globalThis.cancelAnimationFrame = () => {}
})

function pump() {
  const frames = globalThis.frames
  for (let i = 0; i < 3000 && frames.size; i++) {
    const step = [...frames]
    frames.clear()
    for (const fn of step) fn(performance.now())
  }
}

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

// two trees, so a rename inside one leaves the other as the control
const payload = [
  node('Fokus'),
  node('Fokus_test', 'Fokus'),
  node('mytest'),
  node('mytest_x', 'mytest'),
]

function makeSim(forest) {
  const nodes = []
  const links = ref([])
  const distances = graphDistances(forest, 'Fokus')
  const visible = ref(false) // a session starts in classic: the map builds hidden
  const simulation = useTreeSimulation({
    nodes,
    links,
    expandedStem: ref(null),
    reduceMotion: false,
    visible: () => visible.value,
    onFirstLayout: () => {},
    onLayoutSettled: () => {},
    revealOf: (stem) => revealFor(distances.get(stem) ?? 99, 0.75, false),
    draggedStem: () => null,
  })
  return { nodes, links, simulation, visible }
}

function spots(nodes) {
  return new Map(nodes.map((n) => [n.stem, { x: n.x, y: n.y }]))
}

function renamedForest() {
  return [
    node('Fokus'),
    node('Fokus_test2', 'Fokus'),
    node('mytest'),
    node('mytest_x', 'mytest'),
  ]
}

function worstMove(before, after, oldStem, newStem) {
  let worst = 0
  for (const [stem, spot] of before) {
    const now = after.get(stem === oldStem ? newStem : stem)
    worst = Math.max(worst, Math.hypot(now.x - spot.x, now.y - spot.y))
  }
  return worst
}

describe('a rename through build()', () => {
  it('carries the renamed node and settles nothing', () => {
    const { nodes, simulation, visible } = makeSim(payload)
    simulation.build(payload)
    visible.value = true // the user opens the map: the plateau shows
    const before = spots(nodes)
    simulation.build(renamedForest(), { animate: false })
    const after = spots(nodes)
    // the renamed node sits exactly where its old stem sat
    expect(after.get('Fokus_test2')).toEqual(before.get('Fokus_test'))
    expect(worstMove(before, after, 'Fokus_test', 'Fokus_test2')).toBe(0)
  })

  it('re-points the edges at the new stems', () => {
    const { links, simulation, visible } = makeSim(payload)
    simulation.build(payload)
    visible.value = true
    simulation.build(renamedForest(), { animate: false })
    const endpoints = links.value.map((l) => [
      l.source.stem ?? l.source,
      l.target.stem ?? l.target,
    ])
    expect(endpoints).toContainEqual(['Fokus', 'Fokus_test2'])
    expect(endpoints).toContainEqual(['mytest', 'mytest_x'])
    expect(endpoints).not.toContainEqual(['Fokus', 'Fokus_test'])
  })

  it('leaves the regime in force: the follower reconcile re-forms nothing', () => {
    const { nodes, simulation, visible } = makeSim(payload)
    simulation.build(payload) // hidden: only the converge plateau
    visible.value = true // the user opens the map and edits a dash line
    const before = spots(nodes)
    simulation.build(renamedForest(), { animate: true })
    // the view's proximity watcher fires reconcile right after the build
    simulation.reconcile()
    simulation.reconcile()
    pump()
    const after = spots(nodes)
    expect(worstMove(before, after, 'Fokus_test', 'Fokus_test2')).toBe(0)
  })
})
