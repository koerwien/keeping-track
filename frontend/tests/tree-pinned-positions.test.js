// Pinned placements on the map: restoring saved `fx/fy` for matching
// stems, releasing them back to the forces, leaving everything else alone.

import { reactive, ref } from 'vue'
import { describe, expect, it } from 'vitest'
import { useTreeSimulation } from '../src/composables/useTreeSimulation'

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

function setUp(payload = [node('root'), node('kid', 'root')]) {
  const nodes = reactive([])
  const links = ref([])
  const expandedStem = ref(null)
  const simulation = useTreeSimulation({
    nodes,
    links,
    expandedStem,
    reduceMotion: true, // settle on the spot; no animation in tests
    visible: () => true,
    revealOf: () => 'card',
  })
  simulation.build(payload)
  return { nodes, simulation }
}

const find = (nodes, stem) => nodes.find((n) => n.stem === stem)

describe('applyPinnedPositions', () => {
  it('re-pins matching stems where they were saved and zeroes velocity', () => {
    const { nodes, simulation } = setUp()
    simulation.applyPinnedPositions({ root: { x: 120.5, y: -40 } })
    const root = find(nodes, 'root')
    expect(root.x).toBe(120.5)
    expect(root.y).toBe(-40)
    expect(root.fx).toBe(120.5)
    expect(root.fy).toBe(-40)
    expect(root.vx).toBe(0)
    expect(root.vy).toBe(0)
  })

  it('ignores unknown stems, malformed points, and non-finite numbers', () => {
    const { nodes, simulation } = setUp()
    const kid = find(nodes, 'kid')
    const before = { x: kid.x, y: kid.y }
    simulation.applyPinnedPositions({
      gone: { x: 1, y: 2 }, // stale stem: harmless
      root: { x: 'left', y: 2 },
      kid: { x: 1 }, // incomplete
      root2: null,
    })
    simulation.applyPinnedPositions({ kid: { x: Number.NaN, y: 2 } })
    expect(kid.x).toBe(before.x)
    expect(kid.y).toBe(before.y)
    expect(kid.fx).not.toBe(1)
  })

  it('applies only saved stems; unpinned matching cards are untouched', () => {
    const { nodes, simulation } = setUp()
    const kid = find(nodes, 'kid')
    simulation.applyPinnedPositions({ root: { x: 10, y: 10 } })
    expect(kid.fx ?? null).toBe(null) // kid's `fx/fy` untouched: only root was pinned
    expect(kid.fy ?? null).toBe(null)
  })

  it('skips a stem in hand when asked (a drag is not snapped back)', () => {
    const { nodes, simulation } = setUp()
    const root = find(nodes, 'root')
    root.fx = 999
    root.fy = 999
    simulation.applyPinnedPositions({ root: { x: 1, y: 1 } }, { skipStem: 'root' })
    expect(root.fx).toBe(999)
    expect(root.fy).toBe(999)
  })

  it('handles an empty or malformed map', () => {
    const { simulation } = setUp()
    expect(() => simulation.applyPinnedPositions()).not.toThrow()
    expect(() => simulation.applyPinnedPositions({})).not.toThrow()
    expect(() => simulation.applyPinnedPositions(null)).not.toThrow()
    expect(() => simulation.applyPinnedPositions({ root: 'x' })).not.toThrow()
  })
})

describe('releasePinnedPositions', () => {
  it('releases pinned placements back to the forces', () => {
    const { nodes, simulation } = setUp()
    const root = find(nodes, 'root')
    root.fx = 5
    root.fy = 6
    root.vx = 1
    root.vy = 1
    simulation.releasePinnedPositions()
    expect(root.fx).toBe(null)
    expect(root.fy).toBe(null)
  })

  it('keeps the open box pinned when `keepStem` says so', () => {
    const { nodes, simulation } = setUp()
    const root = find(nodes, 'root')
    const kid = find(nodes, 'kid')
    root.fx = 5
    root.fy = 6
    kid.fx = 7
    kid.fy = 8
    simulation.releasePinnedPositions({ keepStem: 'root' })
    expect(root.fx).toBe(5)
    expect(root.fy).toBe(6)
    expect(kid.fx).toBe(null)
    expect(kid.fy).toBe(null)
  })
})

describe('build returns whether the layout changed', () => {
  it('a content-only payload earns no rebuild; a structural one does', () => {
    const { simulation } = setUp()
    expect(simulation.build([node('root'), node('kid', 'root')])).toBe(false)
    expect(simulation.build([node('root'), node('kid', 'root')])).toBe(false)
    const kid = node('kid', 'root')
    kid.name = 'renamed'
    expect(simulation.build([node('root'), kid])).toBe(true)
  })
})
