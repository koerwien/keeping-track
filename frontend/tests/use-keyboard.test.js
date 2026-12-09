import { describe, expect, it, vi } from 'vitest'
import { useKeyboard } from '../src/composables/useKeyboard'

vi.mock('vue', async (importOriginal) => ({
  ...(await importOriginal()),
  onMounted: vi.fn(),
  onBeforeUnmount: vi.fn(),
}))

function setup(overrides = {}) {
  const toggleMode = vi.fn()
  const showOnMap = vi.fn()
  const keyboard = useKeyboard({
    view: { value: 'home' },
    node: { value: null },
    up: vi.fn(),
    back: vi.fn(),
    pin: vi.fn(),
    toggleMode,
    showOnMap,
    ...overrides,
  })
  return { keyboard, toggleMode, showOnMap }
}

function keydown(key, { target = null, ...modifiers } = {}) {
  return {
    key,
    target,
    preventDefault: vi.fn(),
    ctrlKey: false,
    metaKey: false,
    altKey: false,
    shiftKey: false,
    ...modifiers,
  }
}

describe('classic | tree hotkeys', () => {
  it.each(['v', 'V'])('toggles on %s from home', (key) => {
    const { keyboard, toggleMode } = setup()
    const event = keydown(key)

    keyboard.onKey(event)

    expect(toggleMode).toHaveBeenCalledTimes(1)
    expect(event.preventDefault).toHaveBeenCalledTimes(1)
  })

  it.each(['v', 'V', 'F1'])('toggles from tree view on %s', (key) => {
    const { keyboard, toggleMode } = setup({ view: { value: 'tree' } })

    keyboard.onKey(keydown(key))

    expect(toggleMode).toHaveBeenCalledTimes(1)
  })

  it('F1 keeps working while an input is focused', () => {
    const { keyboard, toggleMode } = setup()

    keyboard.onKey(keydown('F1', { target: { tagName: 'INPUT' } }))

    expect(toggleMode).toHaveBeenCalledTimes(1)
  })

  it('v yields to typing', () => {
    const { keyboard, toggleMode } = setup()

    keyboard.onKey(keydown('v', { target: { tagName: 'TEXTAREA' } }))

    expect(toggleMode).not.toHaveBeenCalled()
  })

  it.each(['v', 'V', 'F1'])('from a node page, %s carries the current node to the map', (key) => {
    const { keyboard, showOnMap } = setup({ view: { value: 'node' }, node: { value: { stem: 'a' } } })
    const event = keydown(key)

    keyboard.onKey(event)

    expect(showOnMap).toHaveBeenCalledWith('a')
    expect(event.preventDefault).toHaveBeenCalledTimes(1)
  })

  it('does nothing on the settings page', () => {
    const { keyboard, toggleMode, showOnMap } = setup({ view: { value: 'settings' } })
    keyboard.onKey(keydown('v'))
    keyboard.onKey(keydown('F1'))

    expect(toggleMode).not.toHaveBeenCalled()
    expect(showOnMap).not.toHaveBeenCalled()
  })

  it.each(['v', 'F1'])('ignores modified %s', (key) => {
    const { keyboard, toggleMode } = setup()

    keyboard.onKey(keydown(key, { metaKey: true }))

    expect(toggleMode).not.toHaveBeenCalled()
  })
})

describe('the visit trail keys: alt/⌘-arrows', () => {
  it.each([
    ['ArrowLeft', 'altKey', 'visitBack'],
    ['ArrowRight', 'altKey', 'visitForward'],
    ['ArrowLeft', 'metaKey', 'visitBack'],
    ['ArrowRight', 'metaKey', 'visitForward'],
  ])('%s with %s calls %s', (key, modifier, action) => {
    const calls = { visitBack: vi.fn(), visitForward: vi.fn() }
    const { keyboard } = setup(calls)
    const event = keydown(key, { [modifier]: true })

    keyboard.onKey(event)

    expect(calls[action]).toHaveBeenCalledTimes(1)
    expect(event.preventDefault).toHaveBeenCalledTimes(1)
  })

  it('an editable keeps its native alt/⌘-arrow word and line jumps', () => {
    const calls = { visitBack: vi.fn(), visitForward: vi.fn() }
    const { keyboard } = setup(calls)

    keyboard.onKey(keydown('ArrowLeft', { altKey: true, target: { tagName: 'INPUT' } }))
    keyboard.onKey(keydown('ArrowRight', { metaKey: true, target: { tagName: 'TEXTAREA' } }))

    expect(calls.visitBack).not.toHaveBeenCalled()
    expect(calls.visitForward).not.toHaveBeenCalled()
  })

  it('plain arrows are not the trail — the family panel keeps them', () => {
    const visitBack = vi.fn()
    const visitForward = vi.fn()
    const { keyboard } = setup({ visitBack, visitForward })

    keyboard.onKey(keydown('ArrowLeft'))
    keyboard.onKey(keydown('ArrowRight'))

    expect(visitBack).not.toHaveBeenCalled()
    expect(visitForward).not.toHaveBeenCalled()
  })

  it('unhandled trail keys are a no-op, not a crash', () => {
    const { keyboard } = setup() // no visitBack/visitForward passed

    expect(() => keyboard.onKey(keydown('ArrowLeft', { altKey: true }))).not.toThrow()
  })
})

describe('the guard chain keeps serving the older keys', () => {
  it('Escape goes up from a node', () => {
    const up = vi.fn()
    const { keyboard } = setup({ view: { value: 'node' }, node: { value: { stem: 'a' } }, up })

    keyboard.onKey(keydown('Escape'))

    expect(up).toHaveBeenCalledTimes(1)
  })

  it('p pins from a node', () => {
    const pin = vi.fn()
    const { keyboard } = setup({ view: { value: 'node' }, node: { value: { stem: 'a' } }, pin })

    keyboard.onKey(keydown('p'))

    expect(pin).toHaveBeenCalledTimes(1)
  })
})
