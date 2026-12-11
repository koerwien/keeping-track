// The tree view's geometry, before any pixels: seeding is deterministic,
// known nodes keep their places across refreshes, and boxes reserve room
// for their labels and the expanded prose editor.

import { describe, it, expect } from 'vitest'
import {
  COLLAPSED_SIZE,
  EXPANDED_SIZE,
  ancestry,
  boxSize,
  collisionRadius,
  hash,
  linkDistance,
  mergePositions,
  sameForest,
  sameLayout,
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
    // the seed ring runs CHILD_RADIUS * 0.8..1.2 — 48..72 px out
    expect(d).toBeGreaterThanOrEqual(48)
    expect(d).toBeLessThanOrEqual(72)
  })

  it('widens the seed ring with the family', () => {
    // eight siblings stacked on one narrow ring would overlap their
    // 190 px collision circles outright; the ring widens so the family
    // seeds spread
    const family = [{ stem: 'p', parent: null }]
    for (let i = 0; i < 8; i++) family.push({ stem: `p_s${i}`, parent: 'p' })
    const pos = seedForest(family)
    const p = pos.get('p')
    for (let i = 0; i < 8; i++) {
      const d = Math.hypot(pos.get(`p_s${i}`).x - p.x, pos.get(`p_s${i}`).y - p.y)
      // 190 / (2 * sin(pi / 8)) ≈ 248 px — the even-spacing chord
      expect(d).toBeGreaterThanOrEqual(200)
    }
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

  it('carries a rename: a newcomer in a vanished stem\'s slot inherits its spot', () => {
    const before = new Map([
      ['a', { x: 100, y: 40, parent: null }],
      ['a_child', { x: 130, y: 90, parent: 'a' }],
    ])
    const after = mergePositions(before, [
      { stem: 'a', parent: null },
      { stem: 'a_kid', parent: 'a' },
    ])
    expect(after.get('a_kid')).toEqual({ x: 130, y: 90 })
  })

  it('carries a cascaded rename: the whole subtree keeps its place', () => {
    const before = new Map([
      ['a', { x: 100, y: 40, parent: null }],
      ['a_x', { x: 130, y: 90, parent: 'a' }],
      ['a_x_y', { x: 150, y: 120, parent: 'a_x' }],
    ])
    const after = mergePositions(before, [
      { stem: 'a2', parent: null },
      { stem: 'a2_x', parent: 'a2' },
      { stem: 'a2_x_y', parent: 'a2_x' },
    ])
    expect(after.get('a2')).toEqual({ x: 100, y: 40 })
    expect(after.get('a2_x')).toEqual({ x: 130, y: 90 })
    expect(after.get('a2_x_y')).toEqual({ x: 150, y: 120 })
  })

  it('does not carry a plain insertion: a shifted slot seeds as before', () => {
    const before = new Map([
      ['a', { x: 100, y: 40, parent: null }],
      ['a_child', { x: 130, y: 90, parent: 'a' }],
    ])
    const after = mergePositions(before, [
      { stem: 'a', parent: null },
      { stem: 'a_new', parent: 'a' },
      { stem: 'a_child', parent: 'a' },
    ])
    // index 0's old sibling is 'a_child' — still in the payload, so the
    // newcomer is an insertion, not a rename, and seeds next to its parent
    expect(Math.hypot(after.get('a_new').x - 100, after.get('a_new').y - 40)).toBeLessThan(160)
    expect(after.get('a_child')).toBe(before.get('a_child'))
  })
})

describe('ancestry', () => {
  it('puts roots at depth 0 and each child one level below its parent', () => {
    const { depth } = ancestry(forest)
    expect(depth.get('a')).toBe(0)
    expect(depth.get('b')).toBe(0)
    expect(depth.get('a_x')).toBe(1)
    expect(depth.get('a_x_y')).toBe(2)
  })

  it('names the root of every tree', () => {
    const { root } = ancestry(forest)
    expect(root.get('a')).toBe('a')
    expect(root.get('b')).toBe('b')
    expect(root.get('a_x')).toBe('a')
    expect(root.get('a_x_y')).toBe('a')
  })

  it('treats a node whose parent is absent as a root', () => {
    const { depth, root } = ancestry([{ stem: 'lost_child', parent: 'lost' }])
    expect(depth.get('lost_child')).toBe(0)
    expect(root.get('lost_child')).toBe('lost_child')
  })

  it('does not depend on the payload order', () => {
    const one = ancestry(forest)
    const two = ancestry([...forest].reverse())
    for (const n of forest) {
      expect(two.depth.get(n.stem)).toBe(one.depth.get(n.stem))
      expect(two.root.get(n.stem)).toBe(one.root.get(n.stem))
    }
  })
})

describe('boxes', () => {
  it('expands only the node that is open', () => {
    expect(boxSize('a', 'a')).toBe(EXPANDED_SIZE)
    expect(boxSize('a', 'b')).toBe(COLLAPSED_SIZE)
  })

  it('reserves the farthest corner as the collision circle', () => {
    expect(collisionRadius(COLLAPSED_SIZE)).toBe(Math.hypot(COLLAPSED_SIZE.w, COLLAPSED_SIZE.h) / 2)
    expect(collisionRadius(EXPANDED_SIZE)).toBe(Math.hypot(EXPANDED_SIZE.w, EXPANDED_SIZE.h) / 2)
  })

  it('rests an edge at the two endpoints\' circles, whatever their sizes', () => {
    // the link force's rest length is the two reserved circles touching, so
    // a straight edge between two centres exits each box before it exits
    // its circle — links never hide under the boxes they join. The cards'
    // circles reach their boxes' farthest corners; a bubble reserves its
    // small dot circle (useTreeSimulation)
    const smallest = linkDistance(collisionRadius(COLLAPSED_SIZE), collisionRadius(COLLAPSED_SIZE))
    const largest = linkDistance(collisionRadius(COLLAPSED_SIZE), collisionRadius(EXPANDED_SIZE))
    expect(smallest).toBe(collisionRadius(COLLAPSED_SIZE) * 2)
    expect(largest).toBe(collisionRadius(COLLAPSED_SIZE) + collisionRadius(EXPANDED_SIZE))
  })
})

describe('sameLayout', () => {
  const payload = [
    { stem: 'a', name: 'a', parent: null, status: null, ghost: false, hint: 'one', n_children: 1, n_done: 0, n_archived: 0, pinned: false },
    { stem: 'a_b', name: 'b', parent: 'a', status: 'todo', ghost: false, hint: 'two', n_children: 0, n_done: 0, n_archived: 0, pinned: false },
  ]

  it('ignores content-only hint changes and order', () => {
    const changedHint = payload.map((n) => ({ ...n, hint: `${n.hint} changed` }))
    expect(sameLayout(changedHint, payload)).toBe(true)
    expect(sameLayout([...changedHint].reverse(), payload)).toBe(true)
    expect(sameForest(changedHint, payload)).toBe(false)
  })

  it('restarts for every layout-relevant field, count and stem', () => {
    const changed = (patch, stem = 'a_b') =>
      payload.map((n) => (n.stem === stem ? { ...n, ...patch } : { ...n }))
    for (const patch of [
      { name: 'renamed' },
      { parent: null },
      { status: 'done' },
      { ghost: true },
      { n_children: 1 },
      { n_done: 1 },
      { n_archived: 1 },
      { pinned: true },
    ]) {
      expect(sameLayout(changed(patch), payload)).toBe(false)
    }
    expect(sameLayout(payload.slice(0, 1), payload)).toBe(false)
    expect(sameLayout(changed({ stem: 'a_other' }, 'a_b'), payload)).toBe(false)
  })
})

describe('sameForest', () => {
  const payload = [
    { stem: 'a', name: 'a', parent: null, status: null, ghost: false, n_children: 1, n_done: 0, n_archived: 1, pinned: false },
    { stem: 'a_b', name: 'b', parent: 'a', status: 'todo', ghost: false, n_children: 0, n_done: 0, n_archived: 0, pinned: false },
    { stem: 'a_c', name: 'c', parent: 'a', status: null, ghost: true, n_children: 0, n_done: 2, n_archived: 0, pinned: true },
  ]

  it('calls a repeated payload the same forest, whatever its order', () => {
    expect(sameForest(payload, payload.map((n) => ({ ...n })))).toBe(true)
    expect(sameForest([...payload].reverse(), payload)).toBe(true)
  })

  it('notices any field that changes what the map draws', () => {
    const changed = (patch) =>
      payload.map((n) => (n.stem === 'a_b' ? { ...n, ...patch } : { ...n }))
    for (const patch of [
      { name: 'renamed' },
      { status: 'done' },
      { ghost: true },
      { parent: null },
      { n_children: 2 },
      { n_done: 1 },
      { n_archived: 1 },
      { pinned: true },
    ]) {
      expect(sameForest(changed(patch), payload)).toBe(false)
    }
  })

  it('notices a node arriving or leaving', () => {
    expect(sameForest(payload.slice(0, 2), payload)).toBe(false)
    expect(
      sameForest(
        [...payload, { stem: 'gone', name: 'gone', parent: null, status: null, ghost: false, n_children: 0, pinned: false }],
        payload,
      ),
    ).toBe(false)
  })
})
