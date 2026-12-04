import { describe, expect, it, vi } from 'vitest'
import { nextTick } from 'vue'
import { focusOnOpen } from '../src/focusOnOpen'

// the directive's job is what the editor's input does when it appears:
// focus, and for a rename select the current name. The hook is a plain
// function, so the element is a fake.
describe('focusOnOpen', () => {
  it('focuses the input', async () => {
    const el = { focus: vi.fn(), select: vi.fn() }
    focusOnOpen.mounted(el, { value: undefined })
    expect(el.focus).not.toHaveBeenCalled() // after the value binding settles
    await nextTick()
    expect(el.focus).toHaveBeenCalled()
    expect(el.select).not.toHaveBeenCalled()
  })

  it('selects the name when asked (rename)', async () => {
    const el = { focus: vi.fn(), select: vi.fn() }
    focusOnOpen.mounted(el, { value: { select: true } })
    await nextTick()
    expect(el.focus).toHaveBeenCalled()
    expect(el.select).toHaveBeenCalled()
  })
})
