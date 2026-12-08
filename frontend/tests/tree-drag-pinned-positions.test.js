// onPlace: a *completed normal* placement drop reports the card's exact
// spot; re-parent drops, cancelled drags, clicks and off-preference drops
// (a TreeView concern) never report one. Saved pinned positions ride on
// top; this file checks what the gesture machine emits.

import { reactive, ref } from 'vue'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { useTreeDrag } from '../src/composables/useTreeDrag'

function node(stem, parent = null, extra = {}) {
  return { stem, parent, name: stem, x: 0, y: 0, fx: null, fy: null, vx: 0, vy: 0, ...extra }
}

function makeSim() {
  return {
    alpha(value) { if (value === undefined) return 0; return this },
    alphaTarget() { return this },
    restart() { return this },
    stop() { return this },
    tick() { return this },
  }
}

function makeDrag({ pinned = true, nodes = [node('root')], onPlace = vi.fn(), onReparent = vi.fn() } = {}) {
  const simNodes = reactive(nodes)
  const camera = ref({ x: 0, y: 0, k: 1 })
  const surface = ref(null)
  const drag = useTreeDrag({
    surface,
    camera,
    simNodes,
    getSim: () => makeSim(),
    pan: vi.fn(),
    stopCameraGlide: vi.fn(),
    isRenaming: () => false,
    isPinned: () => pinned,
    reduceMotion: true,
    onReparent,
    onPlace,
    onBackgroundClick: vi.fn(),
  })
  return { drag, simNodes, onPlace, onReparent }
}

function pressCard(drag, stem, { clientX = 0, clientY = 0, pointerId = 1 } = {}) {
  const card = { dataset: { stem }, setPointerCapture: vi.fn() }
  const target = { closest: (sel) => (sel.includes('.graph-node') ? card : null) }
  drag.onPointerDown({ button: 0, pointerId, clientX, clientY, target })
  return { card }
}

function move(drag, { clientX, clientY, pointerId = 1, ctrlKey = false, metaKey = false }) {
  drag.onPointerMove({ pointerId, clientX, clientY, ctrlKey, metaKey })
}

function release(drag, { clientX, clientY, pointerId = 1, ctrlKey = false, metaKey = false }) {
  drag.onPointerUp({ pointerId, clientX, clientY, ctrlKey, metaKey })
}

beforeEach(() => {
  globalThis.document = { ...(globalThis.document ?? {}), elementsFromPoint: () => [] }
  globalThis.requestAnimationFrame = () => 1
  globalThis.cancelAnimationFrame = () => {}
})

describe('onPlace', () => {
  it('reports a completed normal drop on a kept card with its exact spot', () => {
    const { drag, onPlace } = makeDrag()
    pressCard(drag, 'root')
    move(drag, { clientX: 30, clientY: 40 })
    release(drag, { clientX: 30, clientY: 40 })
    expect(onPlace).toHaveBeenCalledTimes(1)
    const n = onPlace.mock.calls[0][0]
    expect(n.stem).toBe('root')
    expect(Number.isFinite(n.x)).toBe(true)
    expect(Number.isFinite(n.y)).toBe(true)
    expect(n.fx).toBe(n.x)
    expect(n.fy).toBe(n.y)
  })

  it('a press without a drag past the slop is a click, not a placement', () => {
    const { drag, onPlace } = makeDrag()
    pressCard(drag, 'root')
    release(drag, { clientX: 1, clientY: 1 })
    expect(onPlace).not.toHaveBeenCalled()
  })

  it('an unpinned drop reports nothing from this layer (released to the forces)', () => {
    const { drag, onPlace } = makeDrag({ pinned: false })
    pressCard(drag, 'root')
    move(drag, { clientX: 30, clientY: 40 })
    release(drag, { clientX: 30, clientY: 40 })
    expect(onPlace).not.toHaveBeenCalled()
  })

  it('a cancelled drag saves nothing', () => {
    const { drag, onPlace } = makeDrag()
    pressCard(drag, 'root')
    move(drag, { clientX: 30, clientY: 40 })
    drag.onPointerCancel({ pointerId: 1, clientX: 30, clientY: 40 })
    expect(onPlace).not.toHaveBeenCalled()
  })

  it('a re-parent drop is not a placement', () => {
    const targetEl = {
      dataset: { stem: 'other' },
      closest: (sel) => (sel.includes('.graph-node') || sel.includes('.tree-bubble') ? targetEl : null),
    }
    const { drag, onPlace, onReparent } = makeDrag({ nodes: [node('root'), node('other')] })
    globalThis.document.elementsFromPoint = () => [targetEl]
    pressCard(drag, 'root')
    move(drag, { clientX: 30, clientY: 40, ctrlKey: true })
    release(drag, { clientX: 30, clientY: 40, ctrlKey: true })
    expect(onReparent).toHaveBeenCalledWith({ stem: 'root', parent: 'other' })
    expect(onPlace).not.toHaveBeenCalled()
  })

  it('an invalid re-parent drop falls back to placement, not re-parent', () => {
    // re-parent onto own current parent is refused; the drop places normally
    const targetEl = {
      dataset: { stem: 'root' }, // the dragged card itself
      closest: () => targetEl,
    }
    globalThis.document.elementsFromPoint = () => [targetEl]
    const { drag, onPlace, onReparent } = makeDrag()
    pressCard(drag, 'root')
    move(drag, { clientX: 30, clientY: 40, ctrlKey: true })
    release(drag, { clientX: 30, clientY: 40, ctrlKey: true })
    expect(onReparent).not.toHaveBeenCalled()
    expect(onPlace).toHaveBeenCalledTimes(1)
  })
})
