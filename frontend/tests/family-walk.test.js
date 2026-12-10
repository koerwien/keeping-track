// The family panel's walk: which card a key press selects. The panel is a
// wrapping grid, so the interesting cases are columns surviving a shorter
// row, the edges of the grid, and the first key press.

import { describe, expect, it } from 'vitest'
import { groupCards, horizontalStep, lastRowEntry, verticalStep } from '../src/familyWalk'

// three rows: [0 1 2] / [3 4] / [5]
const ROWS = [[0, 1, 2], [3, 4], [5]]

describe('groupCards', () => {
  it('groups cards whose tops sit within two pixels', () => {
    const cards = [
      { index: 0, top: 10 },
      { index: 1, top: 11.5 },
      { index: 2, top: 60 },
      { index: 3, top: 61 },
    ]
    expect(groupCards(cards)).toEqual([[0, 1], [2, 3]])
  })

  it('keeps the cards in DOM order inside a row', () => {
    const cards = [{ index: 7, top: 0 }, { index: 2, top: 0 }]
    expect(groupCards(cards)).toEqual([[7, 2]])
  })

  it('is empty when there are no cards', () => {
    expect(groupCards([])).toEqual([])
  })
})

describe('verticalStep', () => {
  it('down from nowhere enters at the first card', () => {
    expect(verticalStep(ROWS, -1, 1)).toEqual({ index: 0 })
  })

  it('up from nowhere leaves the list', () => {
    expect(verticalStep(ROWS, -1, -1)).toBe('up')
  })

  it('down keeps the column', () => {
    expect(verticalStep(ROWS, 1, 1)).toEqual({ index: 4 })
  })

  it('clamps the column to a shorter row', () => {
    // the third column of the first row has no card below it: the last one
    expect(verticalStep(ROWS, 2, 1)).toEqual({ index: 4 })
  })

  it('walks down to the last row', () => {
    expect(verticalStep(ROWS, 4, 1)).toEqual({ index: 5 })
  })

  it('stays at the bottom', () => {
    expect(verticalStep(ROWS, 5, 1)).toBeNull()
  })

  it('moves up a row', () => {
    expect(verticalStep(ROWS, 4, -1)).toEqual({ index: 1 })
  })

  it('leaves upward from the first row', () => {
    expect(verticalStep(ROWS, 0, -1)).toBe('up')
  })

  it('treats a card it does not know as nowhere', () => {
    expect(verticalStep(ROWS, 99, 1)).toEqual({ index: 0 })
    expect(verticalStep(ROWS, 99, -1)).toBe('up')
  })

  it('with no cards at all: down stays, up leaves', () => {
    expect(verticalStep([], -1, 1)).toBeNull()
    expect(verticalStep([], -1, -1)).toBe('up')
  })
})

describe('lastRowEntry', () => {
  it('returns the walked card when it sits on the last row', () => {
    expect(lastRowEntry(ROWS, 5)).toBe(5)
  })

  it('falls back to the last row\'s first card', () => {
    expect(lastRowEntry(ROWS, 1)).toBe(5)
    expect(lastRowEntry(ROWS, -1)).toBe(5)
    expect(lastRowEntry(ROWS, 99)).toBe(5)
  })

  it('is null with no rows', () => {
    expect(lastRowEntry([], 0)).toBeNull()
  })
})

describe('horizontalStep', () => {
  it('starts the walk at the first card from either direction', () => {
    expect(horizontalStep(-1, 4, 1)).toBe(0)
    expect(horizontalStep(-1, 4, -1)).toBe(0)
  })

  it('wraps forward and back', () => {
    expect(horizontalStep(3, 4, 1)).toBe(0)
    expect(horizontalStep(0, 4, -1)).toBe(3)
    expect(horizontalStep(1, 4, 1)).toBe(2)
  })

  it('does nothing when there are no cards', () => {
    expect(horizontalStep(-1, 0, 1)).toBeNull()
    expect(horizontalStep(0, 0, -1)).toBeNull()
  })
})
