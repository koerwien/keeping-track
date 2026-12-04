import { describe, expect, it, vi } from 'vitest'
import { useTreeKeyboard } from '../src/composables/useTreeKeyboard'

vi.mock('vue', async (importOriginal) => ({
  ...(await importOriginal()),
  onMounted: vi.fn(),
  onBeforeUnmount: vi.fn(),
}))

function setup(overrides = {}) {
  const onToggleHideArchived = vi.fn()
  const keyboard = useTreeKeyboard({
    visible: () => true,
    expanded: () => null,
    nodes: [],
    selectedStem: { value: null },
    expandedStem: { value: null },
    pinnedStems: { value: [] },
    camera: { x: 0, y: 0, k: 1 },
    viewport: { w: 800, h: 600 },
    revealStem: vi.fn(),
    focusKin: vi.fn(() => false),
    kinFitted: vi.fn(() => false),
    fitView: vi.fn(),
    onExpand: vi.fn(),
    onCollapse: vi.fn(),
    onRotate: vi.fn(),
    onRotateBack: vi.fn(),
    onToggleHideArchived,
    ...overrides,
  })
  return { keyboard, onToggleHideArchived }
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
    isComposing: false,
    ...modifiers,
  }
}

describe('tree hide-archived hotkey', () => {
  it.each(['a', 'A'])('toggles on %s', (key) => {
    const { keyboard, onToggleHideArchived } = setup()
    const event = keydown(key)

    keyboard.onKey(event)

    expect(onToggleHideArchived).toHaveBeenCalledTimes(1)
    expect(event.preventDefault).toHaveBeenCalledTimes(1)
  })

  it('does not intercept typing or card buttons', () => {
    const { keyboard, onToggleHideArchived } = setup()

    keyboard.onKey(keydown('a', { target: { closest: () => ({}) } }))
    keyboard.onKey(keydown('A', { target: { closest: () => ({}) } }))

    expect(onToggleHideArchived).not.toHaveBeenCalled()
  })

  it.each(['ctrlKey', 'metaKey', 'altKey', 'isComposing'])('ignores A with %s', (modifier) => {
    const { keyboard, onToggleHideArchived } = setup()

    keyboard.onKey(keydown('a', { [modifier]: true }))

    expect(onToggleHideArchived).not.toHaveBeenCalled()
  })

  it('does nothing while tree view is hidden', () => {
    const { keyboard, onToggleHideArchived } = setup({ visible: () => false })

    keyboard.onKey(keydown('a'))

    expect(onToggleHideArchived).not.toHaveBeenCalled()
  })
})
