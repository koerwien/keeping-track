import { describe, expect, it } from 'vitest'
import { nextStatus, previousStatus } from '../src/status'

describe('the status cycle', () => {
  it('steps forward through all four, wrapping to todo', () => {
    expect(nextStatus('todo')).toBe('doing')
    expect(nextStatus('doing')).toBe('done')
    expect(nextStatus('done')).toBe('archived')
    expect(nextStatus('archived')).toBe('todo')
    expect(nextStatus(null)).toBe('todo')
  })

  it('steps back without ever reaching archived from todo', () => {
    expect(previousStatus('archived')).toBe('done')
    expect(previousStatus('done')).toBe('doing')
    expect(previousStatus('doing')).toBe('todo')
    // the one blocked transition: todo → archived is forward-only
    expect(previousStatus('todo')).toBeNull()
    expect(previousStatus(null)).toBeNull()
  })
})
