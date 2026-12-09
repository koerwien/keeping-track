// A re-formed regime must land at its new equilibrium: a stop crossing
// re-forms the forces (bubbles become cards, charge shares change), and
// the stock decay settle died short of the new equilibrium — every later
// keyboard navigation kept converging the residue, twitching the card
// layout. The re-settle runs at fixed heat until it lands, so the
// navigations that follow hold still. The full simulation runs here with
// the same regimes the focus slider brings.

import { ref } from 'vue'
import { describe, expect, it } from 'vitest'
import { useTreeSimulation } from '../src/composables/useTreeSimulation'
import { graphDistances, revealFor } from '../src/graph/proximity'

const SELECTED = 'Fokus'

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

const payload = [
  node('Fokus'),
  node('Fokus_ai', 'Fokus'),
  node('Fokus_ai_dapt', 'Fokus_ai'),
  node('Fokus_b', 'Fokus'),
  node('mytest'),
  node('mytest_x', 'mytest'),
]

function makeLayout() {
  const nodes = []
  const links = ref([])
  // the regime the view derives: emphasis + selection → reveals
  let emphasis = 0.75
  let selected = SELECTED
  const kinOf = (sel) => {
    const kin = new Set([sel])
    for (const n of payload) {
      if (n.parent === sel) kin.add(n.stem)
      if (n.stem === sel && n.parent) kin.add(n.parent)
      const parent = payload.find((p) => p.stem === n.parent)
      if (parent?.parent === sel) kin.add(n.stem)
    }
    return kin
  }
  let kin = kinOf(selected)
  const simulation = useTreeSimulation({
    nodes,
    links,
    expandedStem: ref(null),
    reduceMotion: false,
    visible: () => true,
    onFirstLayout: () => {},
    onLayoutSettled: () => {},
    revealOf: (stem) => {
      const d = graphDistances(payload, selected).get(stem) ?? 99
      return revealFor(d, emphasis, kin.has(stem))
    },
    draggedStem: () => null,
  })
  simulation.build(payload)
  return {
    nodes,
    simulation,
    setRegime(em, sel) {
      emphasis = em
      selected = sel
      kin = kinOf(sel)
    },
  }
}

// the reconcile reheat as the running app takes it: rAF frames at
// decaying alpha
function settleAnimated(sim, frames = 400) {
  sim.restart = sim.restart // the timer is stubbed by the caller
  for (let f = 0; f < frames && sim.alpha() > sim.alphaMin(); f++) sim.tick()
  sim.alphaTarget(0).stop()
}

function worstMove(nodes, before) {
  return Math.max(
    ...nodes.map((n, i) => Math.hypot(n.x - before[i].x, n.y - before[i].y)),
  )
}

describe('a re-formed regime lands at its equilibrium', () => {
  it('keyboard navigation after a stop crossing holds still', () => {
    const { nodes, simulation, setRegime } = makeLayout()
    const sim = simulation.getSim()
    const realRestart = sim.restart.bind(sim)
    sim.restart = () => {} // d3's background timer stays out of the test

    // slide from the bubble stop to 0: the regime re-forms and the
    // re-settle runs at fixed heat until it lands
    setRegime(0, SELECTED)
    simulation.reconcile()
    for (let f = 0; f < 300; f++) sim.tick()
    sim.alphaTarget(0).stop()

    // keyboard navigation within card mode: the selection moves, the
    // forces do not change, and each navigation must hold still — the
    // stock decay settle used to keep converging the slide's residue
    let worst = 0
    for (const sel of ['Fokus_ai', 'Fokus', 'Fokus_ai', 'Fokus']) {
      setRegime(0, sel)
      const before = nodes.map((n) => ({ x: n.x, y: n.y }))
      simulation.reconcile()
      settleAnimated(sim)
      worst = Math.max(worst, worstMove(nodes, before))
    }
    expect(worst).toBeLessThan(15)
    realRestart()
  })

  it('a walk at a card stop restarts no simulation', () => {
    const { nodes, simulation, setRegime } = makeLayout()
    const sim = simulation.getSim()
    const realRestart = sim.restart.bind(sim)
    sim.restart = () => {} // d3's background timer stays out of the test

    setRegime(0, SELECTED)
    simulation.reconcile()
    for (let f = 0; f < 300; f++) sim.tick()
    sim.alphaTarget(0).stop()
    // decay the landing's heat fully: the sim truly stops, so any later
    // movement is a restart the reconcile asked for
    for (let f = 0; f < 400 && sim.alpha() > sim.alphaMin(); f++) sim.tick()
    sim.stop()

    // the selection moves, the reveals do not: nothing about the forces
    // changed, so the reconcile must leave the sim stopped and the forest
    // byte-identical — the reheat used to fire on every keypress and creep
    // the whole forest toward the balance
    let worst = 0
    for (const sel of ['Fokus_ai', 'Fokus', 'Fokus_ai', 'Fokus']) {
      setRegime(0, sel)
      const before = nodes.map((n) => ({ x: n.x, y: n.y }))
      simulation.reconcile()
      // a reheat would have reset alpha to 0.35; a no-change reconcile
      // leaves the sim stopped
      expect(sim.alpha()).toBeLessThan(0.01)
      for (let f = 0; f < 60; f++) sim.tick() // any restart would run here
      worst = Math.max(worst, worstMove(nodes, before))
    }
    expect(worst).toBeLessThan(1)
    realRestart()
  })
})
