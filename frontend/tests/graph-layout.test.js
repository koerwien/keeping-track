// The tree view's geometry, before any pixels: seeding is deterministic,
// known nodes keep their places across refreshes, and boxes reserve room
// for their labels and the expanded prose editor.

import { describe, it, expect } from 'vitest'
import {
  COLLAPSED_SIZE,
  EXPANDED_SIZE,
  boxSize,
  collisionRadius,
  hash,
  linkDistance,
  mergePositions,
  seedForest,
  seedPosition,
} from '../src/graph/layout'

const forest = [
  { stem: 'a', parent: null },
  { stem: 'b', parent: null },
  { stem: 'a_x', parent: 'a' },
  { stem: 'a_x_y', parent: 'a_x' },
]

describe('seeding', () => {
  it('hashes a stem the same way every time, and different stems apart', () => {
    expect(hash('Fokus_today')).toBe(hash('Fokus_today'))
    expect(hash('Fokus_today')).not.toBe(hash('Fokus_soon'))
  })

  it('seeds the same forest to the same points, whatever the payload order', () => {
    const one = seedForest(forest)
    const two = seedForest([...forest].reverse())
    for (const n of forest) expect(two.get(n.stem)).toEqual(one.get(n.stem))
  })

  it('seeds each child near its parent', () => {
    const pos = seedForest(forest)
    const a = pos.get('a')
    const ax = pos.get('a_x')
    const d = Math.hypot(ax.x - a.x, ax.y - a.y)
    expect(d).toBeGreaterThan(50)
    expect(d).toBeLessThan(160)
  })

  it('seeds a child whose parent is absent from the payload as its own', () => {
    const pos = seedForest([{ stem: 'lost_child', parent: 'lost' }])
    expect(pos.get('lost_child')).toEqual(seedPosition('lost_child'))
  })
})

describe('mergePositions', () => {
  it('keeps known stems exactly where they were', () => {
    const before = new Map([['a', { x: 100, y: 40 }]])
    const after = mergePositions(before, [
      { stem: 'a', parent: null },
      { stem: 'a_new', parent: 'a' },
    ])
    expect(after.get('a')).toBe(before.get('a'))
    expect(Math.hypot(after.get('a_new').x - 100, after.get('a_new').y - 40)).toBeLessThan(160)
  })

  it('heats a newcomer next to a parent that is new too', () => {
    const after = mergePositions(null, [
      { stem: 'a_child', parent: 'a' },
      { stem: 'a', parent: null },
    ])
    const a = after.get('a')
    const child = after.get('a_child')
    expect(Math.hypot(child.x - a.x, child.y - a.y)).toBeLessThan(160)
  })

  it('drops stems the payload no longer holds', () => {
    const before = new Map([
      ['gone', { x: 0, y: 0 }],
      ['a', { x: 1, y: 1 }],
    ])
    const after = mergePositions(before, [{ stem: 'a', parent: null }])
    expect([...after.keys()]).toEqual(['a'])
  })
})

describe('boxes', () => {
  it('expands only the node that is open', () => {
    expect(boxSize('a', 'a')).toBe(EXPANDED_SIZE)
    expect(boxSize('a', 'b')).toBe(COLLAPSED_SIZE)
  })

  it('reserves the farthest corner as the collision circle', () => {
    expect(collisionRadius(COLLAPSED_SIZE)).toBe(Math.max(COLLAPSED_SIZE.w, COLLAPSED_SIZE.h) / 2)
    expect(collisionRadius(EXPANDED_SIZE)).toBe(Math.max(EXPANDED_SIZE.w, EXPANDED_SIZE.h) / 2)
  })

  it('keeps links clear of both boxes, whatever their sizes', () => {
    const smallest = linkDistance(COLLAPSED_SIZE, COLLAPSED_SIZE)
    const largest = linkDistance(COLLAPSED_SIZE, EXPANDED_SIZE)
    expect(smallest).toBeGreaterThan(
      collisionRadius(COLLAPSED_SIZE) * 2,
    )
    expect(largest).toBeGreaterThan(
      collisionRadius(COLLAPSED_SIZE) + collisionRadius(EXPANDED_SIZE),
    )
  })
})
