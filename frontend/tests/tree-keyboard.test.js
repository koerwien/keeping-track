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
    starredStems: { value: [] },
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

describe('the walk hook', () => {
  it('reports a real move as moved', () => {
    const onWalk = vi.fn()
    const selectedStem = { value: 'a_x' }
    const { keyboard } = setup({
      onWalk,
      selectedStem,
      nodes: [
        { stem: 'a', parent: null },
        { stem: 'a_x', parent: 'a' },
        { stem: 'a_y', parent: 'a' },
      ],
    })

    keyboard.onKey(keydown('ArrowRight')) // → the next cyclic sibling

    expect(selectedStem.value).toBe('a_y')
    expect(onWalk).toHaveBeenCalledWith(true)
  })

  it('reports a walk that stayed put as not moved', () => {
    const onWalk = vi.fn()
    const selectedStem = { value: 'a' }
    const { keyboard } = setup({
      onWalk,
      selectedStem,
      nodes: [{ stem: 'a', parent: null }], // no parent, no children, no siblings
    })

    keyboard.onKey(keydown('ArrowUp')) // a root has no parent to walk to

    expect(selectedStem.value).toBe('a')
    expect(onWalk).toHaveBeenCalledWith(false)
  })
})

describe('delete and add-child hotkeys', () => {
  it('backspace deletes the selected card', () => {
    const onDelete = vi.fn()
    const { keyboard } = setup({
      onDelete,
      selectedStem: { value: 'a' },
      nodes: [{ stem: 'a', parent: null }],
    })
    const event = keydown('Backspace')

    keyboard.onKey(event)

    expect(onDelete).toHaveBeenCalledWith(expect.objectContaining({ stem: 'a' }))
    expect(event.preventDefault).toHaveBeenCalledTimes(1)
  })

  it('backspace falls back to the expanded box', () => {
    const onDelete = vi.fn()
    const { keyboard } = setup({
      onDelete,
      expandedStem: { value: 'a' },
      nodes: [{ stem: 'a', parent: null }],
    })

    keyboard.onKey(keydown('Backspace'))

    expect(onDelete).toHaveBeenCalledWith(expect.objectContaining({ stem: 'a' }))
  })

  it('backspace does nothing with nothing selected', () => {
    const onDelete = vi.fn()
    const { keyboard } = setup({ onDelete })

    keyboard.onKey(keydown('Backspace'))

    expect(onDelete).not.toHaveBeenCalled()
  })

  it('plus expands the current card and asks for its add-child input', () => {
    const onAddChild = vi.fn()
    const { keyboard } = setup({
      onAddChild,
      selectedStem: { value: 'a' },
      nodes: [{ stem: 'a', parent: null }],
    })
    const event = keydown('+')

    keyboard.onKey(event)

    expect(onAddChild).toHaveBeenCalledWith('a')
    expect(event.preventDefault).toHaveBeenCalledTimes(1)
  })

  it('plus does nothing with nothing to act on', () => {
    const onAddChild = vi.fn()
    const { keyboard } = setup({ onAddChild, nodes: [] })

    keyboard.onKey(keydown('+'))

    expect(onAddChild).not.toHaveBeenCalled()
  })

  it('neither hotkey intercepts typing or card buttons', () => {
    const onDelete = vi.fn()
    const onAddChild = vi.fn()
    const { keyboard } = setup({ onDelete, onAddChild })
    const owned = { closest: () => ({}) }

    keyboard.onKey(keydown('Backspace', { target: owned }))
    keyboard.onKey(keydown('+', { target: owned }))

    expect(onDelete).not.toHaveBeenCalled()
    expect(onAddChild).not.toHaveBeenCalled()
  })

  it.each(['ctrlKey', 'metaKey', 'altKey', 'isComposing'])('ignores Backspace with %s', (modifier) => {
    const onDelete = vi.fn()
    const { keyboard } = setup({ onDelete, selectedStem: { value: 'a' }, nodes: [{ stem: 'a', parent: null }] })

    keyboard.onKey(keydown('Backspace', { [modifier]: true }))

    expect(onDelete).not.toHaveBeenCalled()
  })
})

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
