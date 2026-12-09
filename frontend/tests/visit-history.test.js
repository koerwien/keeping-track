// The visit trail's arithmetic: push, dedupe, cap, step, prune.

import { describe, expect, it } from 'vitest'
import {
  VISIT_CAP,
  currentStop,
  normalizeTrail,
  pruneStop,
  pushStop,
  stepTrail,
} from '../src/visitHistory'

describe('pushStop', () => {
  it('appends a new stop and moves the cursor onto it', () => {
    const trail = pushStop({ stems: ['a'], cursor: 0 }, 'b')
    expect(trail).toEqual({ stems: ['a', 'b'], cursor: 1 })
  })

  it('truncates the forward tail when a visit forks the walk', () => {
    const trail = pushStop({ stems: ['a', 'b', 'c'], cursor: 0 }, 'd')
    expect(trail).toEqual({ stems: ['a', 'd'], cursor: 1 })
  })

  it('dedupes the same stop twice in a row', () => {
    const trail = { stems: ['a', 'b'], cursor: 1 }
    expect(pushStop(trail, 'b')).toBe(trail)
  })

  it('caps the trail, dropping the oldest stops first', () => {
    let trail = { stems: [], cursor: 0 }
    for (let i = 0; i < VISIT_CAP + 10; i++) trail = pushStop(trail, `s${i}`)
    expect(trail.stems.length).toBe(VISIT_CAP)
    expect(trail.stems[0]).toBe(`s${10}`)
    expect(currentStop(trail)).toBe(`s${VISIT_CAP + 9}`)
  })

  it('records a home stop as null', () => {
    expect(pushStop({ stems: ['a'], cursor: 0 }, null)).toEqual({
      stems: ['a', null],
      cursor: 1,
    })
  })

  it('does not record a home stop on an empty trail', () => {
    const empty = { stems: [], cursor: 0 }
    expect(pushStop(empty, null)).toBe(empty)
  })
})

describe('stepTrail', () => {
  it('steps back and forward', () => {
    const trail = { stems: ['a', 'b', 'c'], cursor: 2 }
    const back = stepTrail(trail, -1)
    expect(back).toEqual({ trail: { stems: ['a', 'b', 'c'], cursor: 1 }, stem: 'b', moved: true })
    expect(stepTrail(back.trail, -1).stem).toBe('a')
  })

  it('reports no move past either end', () => {
    const trail = { stems: ['a', 'b'], cursor: 0 }
    expect(stepTrail(trail, -1).moved).toBe(false)
    expect(stepTrail(trail, -1).stem).toBeUndefined()
    expect(stepTrail({ stems: ['a'], cursor: 0 }, 1).moved).toBe(false)
  })

  it('never mutates the trail it steps', () => {
    const trail = { stems: ['a', 'b'], cursor: 1 }
    stepTrail(trail, -1)
    expect(trail.cursor).toBe(1)
  })
})

describe('pruneStop', () => {
  it('drops every occurrence of a dead stop', () => {
    expect(pruneStop({ stems: ['a', 'b', 'a'], cursor: 2 }, 'a')).toEqual({
      stems: ['b'],
      cursor: 0,
    })
  })

  it('shifts the cursor back for stops removed before it', () => {
    const pruned = pruneStop({ stems: ['a', 'b', 'c', 'd'], cursor: 3 }, 'b')
    expect(pruned).toEqual({ stems: ['a', 'c', 'd'], cursor: 2 })
  })

  it('keeps the cursor on whatever slides into a removed current stop', () => {
    // back from c onto a dead b: the cursor lands on b's index, b is
    // pruned, c slides into it — the next back step reaches a
    const stepped = { stems: ['a', 'b', 'c'], cursor: 1 }
    const pruned = pruneStop(stepped, 'b')
    expect(currentStop(pruned)).toBe('c')
    expect(stepTrail(pruned, -1).stem).toBe('a')
  })
})

describe('normalizeTrail', () => {
  it('clamps a cursor that outlived its list', () => {
    expect(normalizeTrail({ stems: ['a'], cursor: 5 })).toEqual({ stems: ['a'], cursor: 0 })
  })

  it('drops garbage stops', () => {
    expect(normalizeTrail({ stems: ['a', 42, {}, null, 'b'], cursor: 0 })).toEqual({
      stems: ['a', null, 'b'],
      cursor: 0,
    })
  })

  it('answers a broken payload with an empty trail', () => {
    expect(normalizeTrail(undefined)).toEqual({ stems: [], cursor: 0 })
    expect(normalizeTrail({ stems: 'nope', cursor: 'nope' })).toEqual({ stems: [], cursor: 0 })
  })
})
