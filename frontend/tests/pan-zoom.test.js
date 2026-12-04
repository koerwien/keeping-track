// The tree view's camera, before any pixels: zoom stays anchored under
// the cursor, the range clamps, fit contains every box, and the click /
// drag threshold keeps a pan from reading as an outside click.

import { describe, it, expect } from 'vitest'
import {
  CLICK_SLOP,
  FIT_MAX_ZOOM,
  MAX_ZOOM,
  MIN_ZOOM,
  atFit,
  atFocus,
  centerOn,
  clampZoom,
  fitCamera,
  movedBeyond,
  panBy,
  revealShift,
  toScreen,
  toWorld,
  wheelFactor,
  zoomAt,
} from '../src/composables/usePanZoom'

const camera = { x: 120, y: -40, k: 1.5 }
const viewport = { w: 1200, h: 800 }

describe('transform', () => {
  it('screen and world are inverses', () => {
    const world = toWorld(camera, { x: 400, y: 300 })
    const screen = toScreen(camera, world)
    expect(screen.x).toBeCloseTo(400, 6)
    expect(screen.y).toBeCloseTo(300, 6)
  })

  it('pans in screen space, leaving the zoom alone', () => {
    expect(panBy(camera, 10, -5)).toEqual({ x: 130, y: -45, k: 1.5 })
  })
})

describe('zoom', () => {
  it('keeps the world point under the cursor fixed', () => {
    const pointer = { x: 500, y: 320 }
    const before = toWorld(camera, pointer)
    const after = toWorld(zoomAt(camera, pointer, 1.6), pointer)
    expect(after.x).toBeCloseTo(before.x, 6)
    expect(after.y).toBeCloseTo(before.y, 6)
  })

  it('keeps it fixed even when the factor hits the clamp', () => {
    const pointer = { x: 900, y: 100 }
    const before = toWorld(camera, pointer)
    const after = toWorld(zoomAt(camera, pointer, 1000), pointer)
    expect(after.x).toBeCloseTo(before.x, 6)
    expect(after.y).toBeCloseTo(before.y, 6)
  })

  it('clamps the range', () => {
    expect(clampZoom(0.01)).toBe(MIN_ZOOM)
    expect(clampZoom(99)).toBe(MAX_ZOOM)
    expect(zoomAt(camera, { x: 0, y: 0 }, 0.0001).k).toBe(MIN_ZOOM)
  })

  it('turns the wheel into a zoom factor — up zooms in', () => {
    expect(wheelFactor(-100)).toBeGreaterThan(1)
    expect(wheelFactor(100)).toBeLessThan(1)
  })
})

describe('click vs drag', () => {
  it('separates a click from a pan at the slop threshold', () => {
    expect(movedBeyond({ x: 0, y: 0 }, { x: CLICK_SLOP, y: 0 })).toBe(false)
    expect(movedBeyond({ x: 0, y: 0 }, { x: 0, y: CLICK_SLOP + 1 })).toBe(true)
    expect(movedBeyond({ x: 0, y: 0 }, { x: 3, y: 3 })).toBe(true) // diagonal travel counts
  })
})

describe('framing', () => {
  const boxes = [
    { x: -200, y: -100, w: 100, h: 40 },
    { x: 300, y: 250, w: 168, h: 34 },
  ]

  it('fits every box inside the viewport with padding', () => {
    const c = fitCamera(boxes, viewport)
    for (const b of boxes) {
      for (const corner of [
        { x: b.x - b.w / 2, y: b.y - b.h / 2 },
        { x: b.x + b.w / 2, y: b.y + b.h / 2 },
      ]) {
        const s = toScreen(c, corner)
        expect(s.x).toBeGreaterThanOrEqual(0)
        expect(s.x).toBeLessThanOrEqual(viewport.w)
        expect(s.y).toBeGreaterThanOrEqual(0)
        expect(s.y).toBeLessThanOrEqual(viewport.h)
      }
    }
  })

  it('centres the forest in the viewport', () => {
    const c = fitCamera(boxes, viewport)
    // the guarantee is about the content's extent, not the nodes' centres:
    // a wide box pulls the bounding box off the midpoint of the centres
    const minX = Math.min(...boxes.map((b) => b.x - b.w / 2))
    const maxX = Math.max(...boxes.map((b) => b.x + b.w / 2))
    const minY = Math.min(...boxes.map((b) => b.y - b.h / 2))
    const maxY = Math.max(...boxes.map((b) => b.y + b.h / 2))
    const centre = toScreen(c, { x: (minX + maxX) / 2, y: (minY + maxY) / 2 })
    expect(centre.x).toBeCloseTo(viewport.w / 2, 6)
    expect(centre.y).toBeCloseTo(viewport.h / 2, 6)
  })

  it('never balloons a lone node past the fit cap', () => {
    const c = fitCamera([{ x: 0, y: 0, w: 168, h: 34 }], viewport)
    expect(c.k).toBe(FIT_MAX_ZOOM)
  })

  it('leaves an empty forest at home', () => {
    expect(fitCamera([], viewport)).toEqual({ x: 0, y: 0, k: 1 })
  })

  it('centres a point at a zoom — the expand camera move', () => {
    const c = centerOn({ x: 800, y: 400 }, viewport, 1)
    const s = toScreen(c, { x: 800, y: 400 })
    expect(s.x).toBeCloseTo(600, 6)
    expect(s.y).toBeCloseTo(400, 6)
  })
})

describe('the already-focused check', () => {
  const point = { x: 800, y: 400 }
  const focused = centerOn(point, viewport, 1)

  it('accepts the exact 1:1 centre', () => {
    expect(atFocus(focused, point, viewport)).toBe(true)
  })

  it('accepts small camera drift inside the bounds', () => {
    expect(atFocus({ ...focused, x: focused.x + 1.5, y: focused.y - 1 }, point, viewport)).toBe(true)
    expect(atFocus(centerOn(point, viewport, 1.004), point, viewport)).toBe(true)
  })

  it('rejects a centre or zoom past the bounds', () => {
    expect(atFocus({ ...focused, x: focused.x + 2.5 }, point, viewport)).toBe(false)
    expect(atFocus(centerOn(point, viewport, 0.99), point, viewport)).toBe(false)
    expect(atFocus(centerOn(point, viewport, 1.02), point, viewport)).toBe(false)
  })

  it('never calls an unmeasured viewport focused', () => {
    expect(atFocus(focused, point, { w: 0, h: 0 })).toBe(false)
  })

  it('lets the caller tighten the bounds', () => {
    const drifted = { ...focused, x: focused.x + 1.5 }
    expect(atFocus(drifted, point, viewport, { centerSlop: 1 })).toBe(false)
    expect(atFocus(drifted, point, viewport, { centerSlop: 2 })).toBe(true)
  })

  it('accepts an already fitted set of boxes', () => {
    const boxes = [
      { x: -200, y: -100, w: 100, h: 40 },
      { x: 300, y: 250, w: 168, h: 34 },
    ]
    const fitted = fitCamera(boxes, viewport)
    expect(atFit(fitted, boxes, viewport)).toBe(true)
    expect(atFit({ ...fitted, k: fitted.k + 0.02 }, boxes, viewport)).toBe(false)
    expect(atFit(fitted, [], viewport)).toBe(false)
  })
})

describe('reveal (keyboard navigation)', () => {
  const box = { x: 0, y: 0, w: 168, h: 48 }
  const centred = centerOn({ x: 0, y: 0 }, viewport, 1)

  it('asks for no move when the box is already on screen', () => {
    expect(revealShift(centred, box, viewport)).toBeNull()
    // and not when it merely sits near the middle
    expect(revealShift(centred, { ...box, x: 400, y: -250 }, viewport)).toBeNull()
  })

  it('slides just far enough to clear a margin, never re-zooming', () => {
    // 600 px to the right: its right edge lands past the viewport
    const shift = revealShift(centred, { ...box, x: 600 }, viewport)
    expect(shift.dy).toBe(0)
    const landed = { ...centred, x: centred.x + shift.dx }
    const right = toScreen(landed, { x: 600 + box.w / 2, y: 0 })
    expect(right.x).toBeCloseTo(viewport.w - 40, 6)
    expect(landed.k).toBe(centred.k)
  })

  it('brings back a clipped box just clear of the edge, keeping the map', () => {
    // half off the right edge: nudged in by the margin, not re-centred
    const shift = revealShift(centred, { ...box, x: 520 }, viewport)
    const landed = { ...centred, x: centred.x + shift.dx }
    const right = toScreen(landed, { x: 520 + box.w / 2, y: 0 })
    expect(right.x).toBeCloseTo(viewport.w - 40, 6)
    // a card wholly above and left is centred instead
    const far = { ...box, x: -900, y: -700 }
    const centredShift = revealShift(centred, far, viewport)
    const moved = { x: centred.x + centredShift.dx, y: centred.y + centredShift.dy, k: centred.k }
    const middle = toScreen(moved, { x: -900, y: -700 })
    expect(middle.x).toBeCloseTo(viewport.w / 2, 6)
    expect(middle.y).toBeCloseTo(viewport.h / 2, 6)
  })

  it('shows the near edge of a box too big for the viewport', () => {
    const huge = { x: 0, y: 0, w: 5000, h: 50 }
    const landed = { ...centred, x: centred.x + revealShift(centred, huge, viewport).dx }
    const left = toScreen(landed, { x: huge.x - huge.w / 2, y: 0 })
    expect(left.x).toBeCloseTo(40, 6)
  })

  it('scales the margin with the zoom', () => {
    // at 0.5×, the same world offset is half the screen travel
    const zoomedOut = centerOn({ x: 0, y: 0 }, viewport, 0.5)
    const far = { ...box, x: 800 }
    expect(revealShift(zoomedOut, far, viewport)).toBeNull()
    expect(revealShift(centred, far, viewport)).not.toBeNull()
  })
})
