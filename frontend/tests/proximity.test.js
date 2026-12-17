// The proximity emphasis is pure policy: tree hops from the selected node
// decide how far a card recedes, and the slider applies that curve by its
// amount — at 0.5 the full curve, at 0.25 five-eighths of it, at 0 nothing
// at all. The reveal maps a distance to what the map paints: card, bubble
// or hidden. No DOM, no randomness — the map's look must be reproducible.

import { describe, it, expect } from 'vitest'
import {
  DEFAULT_EMPHASIS,
  EMPHASIS_STEP,
  FLOOR_DISTANCE,
  emphasisFor,
  graphDistances,
  revealFor,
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
  it('paints nothing at the lowest stop', () => {
    for (const d of [0, 1, 2, 3, 4, FLOOR_DISTANCE, Infinity]) {
      expect(emphasisFor(d, 0)).toEqual({ scale: 1, opacity: 1 })
    }
  })

  it('keeps the selected node and its kin at full strength, any stop', () => {
    for (const s of [0, 0.25, 0.5, 0.75, 1]) {
      expect(emphasisFor(0, s)).toEqual({ scale: 1, opacity: 1 })
      expect(emphasisFor(1, s)).toEqual({ scale: 1, opacity: 1 })
    }
  })

  it('applies the full curve at 0.5, the strongest card stop', () => {
    for (const d of [2, 3, 4, FLOOR_DISTANCE]) {
      expect(emphasisFor(d, 0.5).scale).toBeLessThan(1)
      // above 0.5 the regime changes instead; the curve clamps at full
      expect(emphasisFor(d, 0.75)).toEqual(emphasisFor(d, 0.5))
      expect(emphasisFor(d, 1)).toEqual(emphasisFor(d, 0.5))
    }
  })

  it('applies five-eighths of the curve at 0.25', () => {
    for (const d of [2, 3, 4, FLOOR_DISTANCE]) {
      expect(emphasisFor(d, 0.25).scale).toBeCloseTo((3 + 5 * emphasisFor(d, 0.5).scale) / 8)
    }
  })

  it('recedes monotonically with distance', () => {
    const scales = [0, 1, 2, 3, 4, FLOOR_DISTANCE].map((d) => emphasisFor(d, 0.5).scale)
    for (let i = 1; i < scales.length; i++) expect(scales[i]).toBeLessThanOrEqual(scales[i - 1])
  })

  it('settles on the floor for 5+ hops and other trees', () => {
    const floor = emphasisFor(FLOOR_DISTANCE, 0.5)
    expect(emphasisFor(FLOOR_DISTANCE + 1, 0.5)).toEqual(floor)
    expect(emphasisFor(Infinity, 0.5)).toEqual(floor)
    expect(floor.scale).toBeLessThan(1)
    expect(floor.opacity).toBeLessThan(1)
  })

  it('reads as a zoom-in: the higher the slider, the more recede', () => {
    const full = emphasisFor(4, 0.5)
    const partial = emphasisFor(4, 0.25)
    expect(partial.scale).toBeCloseTo((3 + 5 * full.scale) / 8)
    expect(partial.opacity).toBeCloseTo((3 + 5 * full.opacity) / 8)
  })

  it('clamps a slider amount outside 0..1', () => {
    expect(emphasisFor(4, -2)).toEqual(emphasisFor(4, 0))
    expect(emphasisFor(4, 3)).toEqual(emphasisFor(4, 1))
  })
})

describe('revealFor', () => {
  const stops = [0, 0.25, 0.5, 0.75, 1]

  it('always paints the kin as cards, siblings included', () => {
    for (const s of stops) {
      expect(revealFor(0, s, true)).toBe('card') // the selected node
      expect(revealFor(1, s, false)).toBe('card') // parent and children
      expect(revealFor(2, s, true)).toBe('card') // a sibling: 2 hops, still kin
    }
  })

  it('hides everything past the kin at the highest stop', () => {
    expect(revealFor(2, 1, false)).toBe('hidden')
    expect(revealFor(3, 1, false)).toBe('hidden')
    expect(revealFor(Infinity, 1, false)).toBe('hidden')
  })

  it('paints the rest of the forest as bubbles at the second-highest stop', () => {
    expect(revealFor(2, 0.75, false)).toBe('bubble')
    expect(revealFor(5, 0.75, false)).toBe('bubble')
    expect(revealFor(Infinity, 0.75, false)).toBe('bubble')
  })

  it('paints cards at the three lower stops', () => {
    for (const s of [0, 0.25, 0.5]) {
      expect(revealFor(2, s, false)).toBe('card')
      expect(revealFor(Infinity, s, false)).toBe('card')
    }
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
