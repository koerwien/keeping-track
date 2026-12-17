// The pinned cards' disambiguation suffixes: two pinned notes can share a
// title from different subtrees, and the card shows only the title. Pure
// policy — silent while every title is unique, the shortest ancestor chain
// that separates twins otherwise (pinnedSuffix.js).

import { describe, expect, it } from 'vitest'
import { pinnedSuffixes } from '../src/pinnedSuffix'

function card(stem, path) {
  return { stem, name: path[path.length - 1], path }
}

describe('pinnedSuffixes', () => {
  it('stays silent while every title is unique', () => {
    const suffixes = pinnedSuffixes([
      card('setup', ['Fokus', 'setup']),
      card('taxes', ['taxes 2026']),
    ])
    expect(suffixes.get('setup')).toBe('')
    expect(suffixes.get('taxes')).toBe('')
  })

  it('separates twins with their parent names', () => {
    const suffixes = pinnedSuffixes([
      card('Fokus_setup', ['Fokus', 'setup']),
      card('Other_setup', ['Other', 'setup']),
    ])
    expect(suffixes.get('Fokus_setup')).toBe('Fokus')
    expect(suffixes.get('Other_setup')).toBe('Other')
  })

  it('grows the chain when even the parents collide', () => {
    const suffixes = pinnedSuffixes([
      card('A_sub_setup', ['A', 'sub', 'setup']),
      card('B_sub_setup', ['B', 'sub', 'setup']),
    ])
    expect(suffixes.get('A_sub_setup')).toBe('A / sub')
    expect(suffixes.get('B_sub_setup')).toBe('B / sub')
  })

  it('only charges the twin groups, unique titles beside them stay silent', () => {
    const suffixes = pinnedSuffixes([
      card('Fokus_setup', ['Fokus', 'setup']),
      card('Other_setup', ['Other', 'setup']),
      card('taxes', ['taxes 2026']),
    ])
    expect(suffixes.get('taxes')).toBe('')
    expect(suffixes.get('Fokus_setup')).toBe('Fokus')
  })

  it('earns no suffix without a path', () => {
    const suffixes = pinnedSuffixes([
      { stem: 'setup', name: 'setup' },
      card('Other_setup', ['Other', 'setup']),
    ])
    expect(suffixes.get('setup')).toBe('')
  })

  it('handles three twins with one distinct at the nearest ancestor', () => {
    const suffixes = pinnedSuffixes([
      card('Fokus_setup', ['Fokus', 'setup']),
      card('Other_setup', ['Other', 'setup']),
      card('Third_setup', ['Third', 'other', 'setup']),
    ])
    expect(suffixes.get('Fokus_setup')).toBe('Fokus')
    expect(suffixes.get('Other_setup')).toBe('Other')
    expect(suffixes.get('Third_setup')).toBe('other')
  })
})
