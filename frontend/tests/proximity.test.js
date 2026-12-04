// The proximity emphasis is pure policy: tree hops from the selected node
// decide how far a card recedes, and the slider lerps that from none to
// full. No DOM, no randomness — the map's look must be reproducible.

import { describe, it, expect } from 'vitest'
import {
  DEFAULT_EMPHASIS,
  EMPHASIS_STEP,
  FLOOR_DISTANCE,
  emphasisFor,
  graphDistances,
} from '../src/graph/proximity'

const forest = [
  { stem: 'root', parent: null },
  { stem: 'a', parent: 'root' },
  { stem: 'b', parent: 'root' },
  { stem: 'a1', parent: 'a' },
  { stem: 'a2', parent: 'a' },
  { stem: 'other', parent: null },
]

describe('graphDistances', () => {
  it('counts undirected hops, up and down', () => {
    const d = graphDistances(forest, 'a')
    expect(d.get('a')).toBe(0)
    expect(d.get('root')).toBe(1) // the parent
    expect(d.get('a1')).toBe(1) // a child
    expect(d.get('b')).toBe(2) // a sibling: up to root, down again
    expect(d.get('a2')).toBe(1)
  })

  it('leaves other trees out of the map', () => {
    expect(graphDistances(forest, 'a').has('other')).toBe(false)
  })

  it('walks from a root across its whole tree', () => {
    const d = graphDistances(forest, 'root')
    expect([...d.entries()]).toEqual([
      ['root', 0],
      ['a', 1],
      ['b', 1],
      ['a1', 2],
      ['a2', 2],
    ])
  })

  it('handles a missing origin without throwing', () => {
    expect([...graphDistances(forest, 'nope').keys()]).toEqual(['nope'])
  })

  it('does not mutate the nodes it walks', () => {
    const before = JSON.stringify(forest)
    graphDistances(forest, 'root')
    expect(JSON.stringify(forest)).toBe(before)
  })
})

describe('emphasisFor', () => {
  it('changes nothing at amount 0', () => {
    for (const d of [0, 1, 2, 3, 4, FLOOR_DISTANCE, Infinity]) {
      expect(emphasisFor(d, 0)).toEqual({ scale: 1, opacity: 1 })
    }
  })

  it('keeps the selected node and its kin at full strength', () => {
    expect(emphasisFor(0, 1)).toEqual({ scale: 1, opacity: 1 })
    expect(emphasisFor(1, 1)).toEqual({ scale: 1, opacity: 1 })
  })

  it('recedes monotonically with distance', () => {
    const scales = [0, 1, 2, 3, 4, FLOOR_DISTANCE].map((d) => emphasisFor(d, 1).scale)
    for (let i = 1; i < scales.length; i++) expect(scales[i]).toBeLessThanOrEqual(scales[i - 1])
  })

  it('settles on the floor for 5+ hops and other trees', () => {
    const floor = emphasisFor(FLOOR_DISTANCE, 1)
    expect(emphasisFor(FLOOR_DISTANCE + 1, 1)).toEqual(floor)
    expect(emphasisFor(Infinity, 1)).toEqual(floor)
    expect(floor.scale).toBeLessThan(1)
    expect(floor.opacity).toBeLessThan(1)
  })

  it('lerps between none and full with the slider', () => {
    const full = emphasisFor(4, 1)
    const half = emphasisFor(4, 0.5)
    expect(half.scale).toBeCloseTo((1 + full.scale) / 2)
    expect(half.opacity).toBeCloseTo((1 + full.opacity) / 2)
  })

  it('clamps a slider amount outside 0..1', () => {
    expect(emphasisFor(4, -2)).toEqual(emphasisFor(4, 0))
    expect(emphasisFor(4, 3)).toEqual(emphasisFor(4, 1))
  })
})

describe('the slider stops', () => {
  // the header's range input steps by EMPHASIS_STEP over 0..1, so these
  // five values are the only strengths the map can be asked for
  const stops = [0, 1, 2, 3, 4].map((i) => i * EMPHASIS_STEP)

  it('offers five positions from off to the full curve', () => {
    expect(stops).toHaveLength(5)
    expect(stops[0]).toBe(0)
    expect(stops[4]).toBe(1)
    expect(EMPHASIS_STEP * 4).toBe(1)
  })

  it('starts at one of them, so the slider shows the saved default', () => {
    expect(stops).toContain(DEFAULT_EMPHASIS)
  })
})
