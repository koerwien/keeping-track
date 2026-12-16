// The root drop band: a ⌘-drag released over the band re-parents the
// dragged card to the root level (parent null — the same move endpoint a
// root drop of the classic prose uses). The band wins over any card under
// it, and an invalid drop (a root over the band) re-parents nothing.

import { ref } from 'vue'
import { describe, expect, it, vi, beforeEach } from 'vitest'
import { useTreeDrag } from '../src/composables/useTreeDrag'

beforeEach(() => {
  globalThis.requestAnimationFrame = () => 1
  globalThis.cancelAnimationFrame = () => {}
  globalThis.document = { elementsFromPoint: () => [] }
})

const BAND_RECT = { left: 300, top: 0, right: 700, bottom: 60 }

function node(stem, parent = null) {
  return { stem, name: stem, parent, status: null, ghost: false, hint: '', n_children: 0, n_done: 0, n_archived: 0, pinned: false }
}

function setup({ bandRect = BAND_RECT, dragStem = 'a_b' } = {}) {
  const simNodes = [node('a'), node('a_b', 'a'), node('r')]
  const onReparent = vi.fn()
  const onPlace = vi.fn()
  const band = bandRect ? { getBoundingClientRect: () => bandRect } : null
  const surface = {
    value: { getBoundingClientRect: () => ({ left: 0, top: 0, right: 1000, bottom: 800 }) },
  }
  const drag = useTreeDrag({
    surface,
    camera: ref({ x: 0, y: 0, k: 1 }),
    simNodes,
    getSim: () => null,
    pan: () => {},
    stopCameraGlide: () => {},
    isRenaming: () => false,
    isPinned: () => false,
    reduceMotion: true,
    rootDropBand: () => band,
    onReparent,
    onPlace,
    onBackgroundClick: () => {},
  })
  const card = {
    dataset: { stem: dragStem },
    closest: (selector) => (selector === '.graph-node' ? card : null),
    setPointerCapture: () => {},
  }
  const down = () =>
    drag.onPointerDown({
      button: 0,
      pointerId: 1,
      clientX: 500,
      clientY: 400,
      target: card,
    })
  // a move far past the click slop, with the modifier held
  const move = (x, y) =>
    drag.onPointerMove({ pointerId: 1, clientX: x, clientY: y, ctrlKey: false, metaKey: true })
  const up = (x, y) =>
    drag.onPointerUp({ pointerId: 1, clientX: x, clientY: y, ctrlKey: false, metaKey: true })
  return { drag, card, onReparent, onPlace, down, move, up }
}

describe('the root drop band', () => {
  it('a release over the band re-parents the dragged card to the root level', () => {
    const { drag, down, move, up, onReparent } = setup()

    down()
    move(560, 30) // over the band, ⌘ held
    expect(drag.reparentRootArmed.value).toBe(true)
    up(560, 30)

    expect(onReparent).toHaveBeenCalledWith({ stem: 'a_b', parent: null })
  })

  it('the band wins over any card under it', () => {
    const { drag, down, move, up, onReparent } = setup()

    down()
    move(560, 30) // a release here would hit a card scan without the band
    expect(drag.reparentTargetStem.value).toBeNull()
    up(560, 30)

    expect(onReparent).toHaveBeenCalledWith({ stem: 'a_b', parent: null })
  })

  it('a release off the band does not re-parent', () => {
    const { drag, down, move, up, onReparent, onPlace } = setup()

    down()
    move(560, 400) // below the band, ⌘ held: no target, no band
    expect(drag.reparentRootArmed.value).toBe(false)
    up(560, 400)

    expect(onReparent).not.toHaveBeenCalled()
  })

  it('the band is not armed while the pointer is elsewhere, even mid-⌘-drag', () => {
    const { drag, down, move, up, onReparent } = setup()

    down()
    move(100, 300) // ⌘-drag over empty map
    expect(drag.reparentActive.value).toBe(true)
    expect(drag.reparentRootArmed.value).toBe(false)
    move(560, 30) // onto the band
    expect(drag.reparentRootArmed.value).toBe(true)
    move(100, 300) // off again
    expect(drag.reparentRootArmed.value).toBe(false)
    up(100, 300)

    expect(onReparent).not.toHaveBeenCalled()
  })

  it('no band, no re-parent: a release over where the band would be', () => {
    const { down, move, up, onReparent } = setup({ bandRect: null })

    down()
    move(560, 30)
    up(560, 30)

    expect(onReparent).not.toHaveBeenCalled()
  })
})
