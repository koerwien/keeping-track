import { describe, expect, it } from 'vitest'
import { canReparent, followMovedStem } from '../src/graph/reparent'

const forest = [
  { stem: 'a', parent: null },
  { stem: 'b', parent: null },
  { stem: 'a_x', parent: 'a' },
  { stem: 'a_x_y', parent: 'a_x' },
  { stem: 'b_z', parent: 'b', ghost: true },
]

describe('re-parent targets', () => {
  it('accepts a materialized node outside the dragged subtree', () => {
    expect(canReparent(forest, 'a_x', 'b')).toBe(true)
    // a grandparent is a real move, not a no-op
    expect(canReparent(forest, 'a_x_y', 'a')).toBe(true)
  })

  it('accepts ghosts on both sides — they move as their dash line', () => {
    // a ghost target materializes first; a ghost source has no file
    expect(canReparent(forest, 'a_x', 'b_z')).toBe(true)
    expect(canReparent(forest, 'b_z', 'a')).toBe(true)
  })

  it('rejects self, descendants and the current parent', () => {
    expect(canReparent(forest, 'a', 'a')).toBe(false)
    expect(canReparent(forest, 'a', 'a_x')).toBe(false)
    expect(canReparent(forest, 'a', 'a_x_y')).toBe(false)
    expect(canReparent(forest, 'a_x', 'a')).toBe(false) // current parent
    expect(canReparent(forest, 'missing', 'a')).toBe(false)
  })
})

describe('following a moved lineage', () => {
  it('rewrites the moved node and every descendant stem', () => {
    expect(followMovedStem('a_x', 'a_x', 'b_new')).toBe('b_new')
    expect(followMovedStem('a_x_y', 'a_x', 'b_new')).toBe('b_new_y')
  })

  it('leaves unrelated stems and an empty open node alone', () => {
    expect(followMovedStem('b_z', 'a_x', 'b_new')).toBe('b_z')
    expect(followMovedStem('a_xylophone', 'a_x', 'b_new')).toBe('a_xylophone')
    expect(followMovedStem(null, 'a_x', 'b_new')).toBeNull()
  })
})
