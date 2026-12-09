// The pair-weighed charge, before any pixels: same-tree pairs push at
// full strength, cross-tree pairs by the endpoints' shares, and the push
// fades out at distanceMax.

import { describe, it, expect } from 'vitest'
import { forceTreeCharge } from '../src/graph/forces'

const rootOf = new Map([
  ['a', 'a'],
  ['a_x', 'a'],
  ['b', 'b'],
])

const at = (stem, x, y = 0) => ({ stem, x, y, vx: 0, vy: 0 })

describe('forceTreeCharge', () => {
  it('pushes same-tree pairs at full strength, symmetrically', () => {
    const nodes = [at('a', 0), at('a_x', 100)]
    const force = forceTreeCharge(rootOf)
    force.initialize(nodes)
    force(1)
    expect(nodes[0].vx).toBeLessThan(0) // pushed away from a_x
    expect(nodes[1].vx).toBeGreaterThan(0)
    expect(nodes[0].vx + nodes[1].vx).toBeCloseTo(0)
  })

  it('weighs cross-tree pairs by the mean of the endpoints\' shares', () => {
    const nodes = [at('a', 0), at('b', 100)]
    const full = forceTreeCharge(rootOf)
    full.initialize(nodes)
    full(1)
    const pushFull = Math.abs(nodes[0].vx)
    for (const n of nodes) {
      n.vx = 0
      n.vy = 0
    }
    // every share a fifth: the cross-tree push scales by the mean, a fifth too
    const weighed = forceTreeCharge(rootOf, { shareOf: () => 0.2 })
    weighed.initialize(nodes)
    weighed(1)
    expect(Math.abs(nodes[0].vx)).toBeCloseTo(pushFull * 0.2)
    expect(nodes[0].vx + nodes[1].vx).toBeCloseTo(0)
  })

  it('leaves same-tree pairs at full strength whatever the shares say', () => {
    const nodes = [at('a', 0), at('a_x', 100)]
    const full = forceTreeCharge(rootOf)
    full.initialize(nodes)
    full(1)
    const pushFull = Math.abs(nodes[0].vx)
    for (const n of nodes) {
      n.vx = 0
      n.vy = 0
    }
    const weighed = forceTreeCharge(rootOf, { shareOf: () => 0.2 })
    weighed.initialize(nodes)
    weighed(1)
    expect(Math.abs(nodes[0].vx)).toBeCloseTo(pushFull)
  })

  it('stops pushing beyond the distanceMax', () => {
    const nodes = [at('a', 0), at('b', 2000)]
    const force = forceTreeCharge(rootOf, { distanceMax: 1100 })
    force.initialize(nodes)
    force(1)
    expect(nodes[0].vx).toBe(0)
    expect(nodes[1].vx).toBe(0)
  })

  it('lifts a carried node\'s charge off its own tree, not off other trees', () => {
    // the carried node's full-strength push would hold its kin behind the
    // drag; its push on other trees stays — the target tree makes room
    const carryOf = (d) => d.stem === 'a_x'
    const carried = [at('a', 0), at('a_x', 300)]
    const muted = forceTreeCharge(rootOf, { carryOf })
    muted.initialize(carried)
    muted(1)
    expect(carried[0].vx).toBe(0)
    expect(carried[1].vx).toBe(0)
    const across = [at('a_x', 0), at('b', 100)]
    const kept = forceTreeCharge(rootOf, { carryOf })
    kept.initialize(across)
    kept(1)
    expect(across[0].vx).not.toBe(0)
    expect(across[1].vx).not.toBe(0)
  })

  it('parts coincident nodes instead of leaving them stuck', () => {
    const nodes = [at('a', 0), at('b', 0)]
    const force = forceTreeCharge(rootOf)
    force.initialize(nodes)
    force(1)
    expect(Math.hypot(nodes[0].vx + nodes[1].vx, nodes[0].vy + nodes[1].vy)).toBeCloseTo(0)
    expect(nodes[0].vx !== 0 || nodes[0].vy !== 0).toBe(true)
    expect(nodes[1].vx !== 0 || nodes[1].vy !== 0).toBe(true)
  })
})
