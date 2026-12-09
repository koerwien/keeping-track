// Whole-tree separation, before any pixels: a tree keeps a circle
// proportionate to its live spread, two trees closer than the margin push
// apart, and the force is inert in a regime without bubbles.

import { describe, it, expect } from 'vitest'
import { forceTreeCircles } from '../src/graph/forces'

const rootOf = new Map([
  ['a', 'a'],
  ['a_x', 'a'],
  ['b', 'b'],
  ['b_x', 'b'],
])

const at = (stem, x, y = 0) => ({ stem, x, y, vx: 0, vy: 0 })

function run(nodes, opts = {}) {
  const force = forceTreeCircles(rootOf, opts)
  force.initialize(nodes)
  force(1)
  return nodes
}

describe('forceTreeCircles', () => {
  it('pushes two close trees apart along the centroid line, symmetrically', () => {
    const [a, b] = run([at('a', 0), at('b', 100)], { bubbleOf: () => true })
    expect(a.vx).toBeLessThan(0)
    expect(b.vx).toBeGreaterThan(0)
    expect(a.vx + b.vx).toBeCloseTo(0)
  })

  it('leaves trees already past the margin alone', () => {
    const [a, b] = run([at('a', 0), at('b', 400)], { bubbleOf: () => true })
    expect(a.vx).toBe(0)
    expect(b.vx).toBe(0)
  })

  it('is inert in a regime without bubbles', () => {
    const [a, b] = run([at('a', 0), at('b', 100)])
    expect(a.vx).toBe(0)
    expect(b.vx).toBe(0)
  })

  it('gates a pair on either tree holding a bubble', () => {
    // tree a holds a bubble, tree b does not: the pair still pushes, and
    // every member of a tree shares its tree's push
    const nodes = [at('a', 0), at('a_x', 10), at('b', 100)]
    run(nodes, { bubbleOf: (d) => d.stem === 'a_x' })
    expect(nodes[0].vx).toBeLessThan(0)
    expect(nodes[1].vx).toBeLessThan(0)
    expect(nodes[2].vx).toBeGreaterThan(0)
  })

  it('sizes the required gap by the trees\' live spreads', () => {
    // two tight trees fit inside the margin at the same centroid distance;
    // two wide ones do not
    const tight = run([at('a', 0), at('b', 200)], { bubbleOf: () => true })
    expect(tight[0].vx).toBe(0)
    const wide = run(
      [at('a', 0), at('a_x', 150), at('b', 200), at('b_x', 350)],
      { bubbleOf: () => true },
    )
    expect(wide[0].vx).toBeLessThan(0)
  })

  it('parts coincident trees instead of leaving them stuck', () => {
    const [a, b] = run([at('a', 0), at('b', 0)], { bubbleOf: () => true })
    expect(a.vx !== 0 || a.vy !== 0).toBe(true)
    expect(Math.hypot(a.vx + b.vx, a.vy + b.vy)).toBeCloseTo(0)
  })

  it('lifts a carried node out of its tree\'s spread', () => {
    // with the bubble part of the spread, tree a reaches tree b and pushes;
    // carried away, the bubble claims no space and the trees hold still
    const nodes = [at('a', 0), at('a_x', 150), at('b', 200)]
    run(nodes, { bubbleOf: (d) => d.stem === 'a_x' })
    expect(nodes[0].vx).not.toBe(0)
    const carried = [at('a', 0), at('a_x', 150), at('b', 200)]
    run(carried, {
      bubbleOf: (d) => d.stem === 'a_x',
      carryOf: (d) => d.stem === 'a_x',
    })
    expect(carried[0].vx).toBe(0)
    expect(carried[2].vx).toBe(0)
    expect(carried[1].vx).toBe(0) // the carried node answers to the hand
  })

  it('holds no claim for a tree whose member is in transit', () => {
    // while a drag carries a member, the tree's circle would chase the
    // carried node into the target tree and shove the tree back — so the
    // pair does not push at all, whichever tree carries
    const carryA = [at('a', 0), at('a_x', 150), at('b', 200)]
    run(carryA, {
      bubbleOf: () => true,
      carryOf: (d) => d.stem === 'a_x',
    })
    expect(carryA[0].vx).toBe(0)
    expect(carryA[2].vx).toBe(0)
    const carryB = [at('a', 0), at('b', 200), at('b_x', 100)]
    run(carryB, {
      bubbleOf: () => true,
      carryOf: (d) => d.stem === 'b_x',
    })
    expect(carryB[0].vx).toBe(0)
    expect(carryB[1].vx).toBe(0)
  })
})
