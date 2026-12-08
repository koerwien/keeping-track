// Tab's starred-note rotation is pure policy: the starred stems in map
// order, the current selection, and a direction. No DOM, no randomness.

import { describe, it, expect } from 'vitest'
import { nextStarred } from '../src/graph/starred'

const stars = ['a', 'b', 'c']

describe('nextStarred', () => {
  it('has nowhere to go when nothing is starred', () => {
    expect(nextStarred([], null)).toBeNull()
    expect(nextStarred([], 'a', -1)).toBeNull()
  })

  it('starts at the first star forward and the last backwards', () => {
    expect(nextStarred(stars, null)).toBe('a')
    expect(nextStarred(stars, 'unstarred')).toBe('a')
    expect(nextStarred(stars, null, -1)).toBe('c')
    expect(nextStarred(stars, 'unstarred', -1)).toBe('c')
  })

  it('rotates cyclically in both directions', () => {
    expect(nextStarred(stars, 'a')).toBe('b')
    expect(nextStarred(stars, 'b')).toBe('c')
    expect(nextStarred(stars, 'c')).toBe('a')
    expect(nextStarred(stars, 'a', -1)).toBe('c')
    expect(nextStarred(stars, 'b', -1)).toBe('a')
    expect(nextStarred(stars, 'c', -1)).toBe('b')
  })

  it('stays put when only one note is starred', () => {
    expect(nextStarred(['a'], 'a')).toBe('a')
    expect(nextStarred(['a'], null)).toBe('a')
    expect(nextStarred(['a'], 'a', -1)).toBe('a')
  })

  it('reads the direction as a sign, not a count', () => {
    expect(nextStarred(stars, 'b', 2)).toBe('c')
    expect(nextStarred(stars, 'b', -2)).toBe('a')
  })
})
