// The tree view's cross-tree repulsion, before any pixels: different trees
// push apart, a tree's own pairs are untouched, and the push fades out.

import { describe, it, expect } from 'vitest'
import { forceTreeRepel } from '../src/graph/forces'

const rootOf = new Map([
  ['a', 'a'],
  ['a_x', 'a'],
  ['b', 'b'],
])

function run(nodes) {
  const force = forceTreeRepel(rootOf)
  force.initialize(nodes)
  force(1)
  return nodes
}

const at = (stem, x, y = 0) => ({ stem, x, y, vx: 0, vy: 0 })

describe('forceTreeRepel', () => {
  it('leaves two nodes of the same tree alone', () => {
    const [a, ax] = run([at('a', 0), at('a_x', 100)])
    expect(a.vx).toBe(0)
    expect(ax.vx).toBe(0)
  })

  it('pushes nodes of different trees apart, symmetrically', () => {
    const [a, b] = run([at('a', 0), at('b', 100)])
    expect(a.vx).toBeLessThan(0)
    expect(b.vx).toBeGreaterThan(0)
    expect(a.vx + b.vx).toBeCloseTo(0)
  })

  it('parts coincident nodes instead of leaving them stuck', () => {
    const [a, b] = run([at('a', 0), at('b', 0)])
    expect(Math.hypot(a.vx + b.vx, a.vy + b.vy)).toBeCloseTo(0)
    expect(a.vx !== 0 || a.vy !== 0).toBe(true)
    expect(b.vx !== 0 || b.vy !== 0).toBe(true)
  })

  it('stops pushing beyond the radius', () => {
    const [a, b] = run([at('a', 0), at('b', 2500)])
    expect(a.vx).toBe(0)
    expect(b.vx).toBe(0)
  })
})
