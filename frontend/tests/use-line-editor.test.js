import { describe, expect, it, vi } from 'vitest'
import { nextTick, ref } from 'vue'
import { useLineEditor } from '../src/composables/useLineEditor'

// the input the composable focuses: the map's inputs live in a v-for, so
// Vue may hand back an array with only the matching entry filled
function fakeInput(initial = { focus: vi.fn(), select: vi.fn() }) {
  return ref(initial)
}

describe('useLineEditor', () => {
  it('opens on a target with an initial name and takes the focus', async () => {
    const el = { focus: vi.fn(), select: vi.fn() }
    const editor = useLineEditor(fakeInput(el))
    editor.open('a_b', 'old name')
    expect(editor.target).toBe('a_b')
    expect(editor.name).toBe('old name')
    expect(editor.isOpen()).toBe(true)
    expect(editor.isOpen('a_b')).toBe(true)
    expect(editor.isOpen('other')).toBe(false)
    await nextTick()
    expect(el.focus).toHaveBeenCalled()
    expect(el.select).not.toHaveBeenCalled() // only a rename preselects
  })

  it('preselects the name when asked (rename)', async () => {
    const el = { focus: vi.fn(), select: vi.fn() }
    const editor = useLineEditor(fakeInput(el), { select: true })
    editor.open('a', 'current')
    await nextTick()
    expect(el.focus).toHaveBeenCalled()
    expect(el.select).toHaveBeenCalled()
  })

  it('finds the one filled ref when the input is in a v-for', async () => {
    const el = { focus: vi.fn(), select: vi.fn() }
    const editor = useLineEditor(ref([null, el]))
    editor.open(true)
    await nextTick()
    expect(el.focus).toHaveBeenCalled()
  })

  it('submits the trimmed name and closes', () => {
    const editor = useLineEditor(fakeInput())
    const commit = vi.fn()
    editor.open('a')
    editor.name = '  new child  '
    expect(editor.submit(commit)).toBe(true)
    expect(commit).toHaveBeenCalledWith('new child')
    expect(editor.target).toBeNull()
    expect(editor.name).toBe('')
  })

  it('closes before committing, so a blur from the removal cannot resubmit', () => {
    const editor = useLineEditor(fakeInput())
    const commit = vi.fn(() => {
      // the re-render unmounts the input, which fires blur -> submit again
      expect(editor.isOpen()).toBe(false)
      editor.submit(commit)
    })
    editor.open('a')
    editor.name = 'kid'
    editor.submit(commit)
    expect(commit).toHaveBeenCalledTimes(1)
  })

  it('leaves an empty name to esc: no commit, still open', () => {
    const editor = useLineEditor(fakeInput())
    const commit = vi.fn()
    editor.open('a')
    editor.name = '   '
    expect(editor.submit(commit)).toBe(false)
    expect(commit).not.toHaveBeenCalled()
    expect(editor.isOpen('a')).toBe(true)
  })

  it('cancels without committing', () => {
    const editor = useLineEditor(fakeInput())
    const commit = vi.fn()
    editor.open('a', 'x')
    editor.cancel()
    expect(editor.isOpen()).toBe(false)
    expect(editor.name).toBe('')
    expect(commit).not.toHaveBeenCalled()
  })
})

describe('useLineEditor siblings (one editor at a time)', () => {
  function group() {
    const editors = []
    const a = useLineEditor(fakeInput(), { siblings: () => editors })
    const b = useLineEditor(fakeInput(), { siblings: () => editors })
    editors.push(a, b)
    return { a, b }
  }

  it('opening one closes the other', () => {
    const { a, b } = group()
    a.open('x', 'one')
    expect(a.isOpen()).toBe(true)
    b.open('y', 'two')
    expect(a.isOpen()).toBe(false)
    expect(a.name).toBe('')
    expect(b.isOpen('y')).toBe(true)
  })

  it('reopening itself leaves it open (it is in its own group)', () => {
    const { a } = group()
    a.open('x', 'one')
    a.open('z', 'three')
    expect(a.isOpen('z')).toBe(true)
    expect(a.name).toBe('three')
  })
})
