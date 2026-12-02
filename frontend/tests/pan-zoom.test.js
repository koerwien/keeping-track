// The tree view's camera, before any pixels: zoom stays anchored under
// the cursor, the range clamps, fit contains every box, and the click /
// drag threshold keeps a pan from reading as an outside click.

import { describe, it, expect } from 'vitest'
import {
  CLICK_SLOP,
  FIT_MAX_ZOOM,
  MAX_ZOOM,
  MIN_ZOOM,
  centerOn,
  clampZoom,
  fitCamera,
  movedBeyond,
  panBy,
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
