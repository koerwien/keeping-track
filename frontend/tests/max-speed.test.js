// A per-tick speed clamp: preserve direction, only shorten vectors that
// are too fast; slower nodes and their positions are untouched.

import { describe, expect, it } from 'vitest'
import { forceMaxSpeed } from '../src/graph/forces'

const at = (vx, vy) => ({ vx, vy })

describe('forceMaxSpeed', () => {
  it('scales an overly fast vector back to maxSpeed, preserving direction', () => {
    const node = at(3, 4)
    const force = forceMaxSpeed(2.5)
    force.initialize([node])
    force(1)
    expect(Math.hypot(node.vx, node.vy)).toBeCloseTo(2.5)
    expect(node.vx).toBeCloseTo(1.5)
    expect(node.vy).toBeCloseTo(2)
  })

  it('leaves slower vectors, zero velocity, and missing velocity alone', () => {
    const slow = at(1, -1)
    const still = at(0, 0)
    const missing = {}
    const force = forceMaxSpeed(2)
    force.initialize([slow, still, missing])
    force(1)
    expect(slow).toEqual(at(1, -1))
    expect(still).toEqual(at(0, 0))
    expect(missing).toEqual({}) // `vx`/`vy` reads are tolerant; no keys are added here
  })

  it('applies to every node independently', () => {
    const fast = at(10, 0)
    const slow = at(0, 1)
    const force = forceMaxSpeed(1)
    force.initialize([fast, slow])
    force(1)
    expect(fast).toEqual(at(1, 0))
    expect(slow).toEqual(at(0, 1))
  })
})
