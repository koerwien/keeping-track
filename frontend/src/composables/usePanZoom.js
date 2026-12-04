// Camera math for the tree view: the world→screen transform, zoom
// anchored at a screen point, fit, and the click/drag slop that keeps a
// background click from being mistaken for a pan (TREE-VIEW.md §5).
// Pure functions first — the composable below is only the reactive seat.
import { ref } from 'vue'

export const MIN_ZOOM = 0.2
export const MAX_ZOOM = 4
// a fit never zooms in past this: a lone node must not balloon
export const FIT_MAX_ZOOM = 1.6
// pointer travel (px) past which a press is a drag, not a click
export const CLICK_SLOP = 4

export function clampZoom(k, min = MIN_ZOOM, max = MAX_ZOOM) {
  return Math.min(max, Math.max(min, k))
}

export function toWorld(camera, point) {
  return {
    x: (point.x - camera.x) / camera.k,
    y: (point.y - camera.y) / camera.k,
  }
}

export function toScreen(camera, point) {
  return {
    x: point.x * camera.k + camera.x,
    y: point.y * camera.k + camera.y,
  }
}

export function panBy(camera, dx, dy) {
  return { k: camera.k, x: camera.x + dx, y: camera.y + dy }
}

// Zoom about a screen point: the world point under the cursor stays put.
// The clamped ratio is what keeps the anchor honest at the limits.
export function zoomAt(camera, point, factor, { min = MIN_ZOOM, max = MAX_ZOOM } = {}) {
  const k = clampZoom(camera.k * factor, min, max)
  const ratio = k / camera.k
  return {
    k,
    x: point.x - (point.x - camera.x) * ratio,
    y: point.y - (point.y - camera.y) * ratio,
  }
}

// the wheel's delta → a zoom factor: up (negative delta) zooms in. A
// trackpad pinch arrives as ctrl+wheel with tiny deltas, so it asks for
// a stronger speed.
export function wheelFactor(deltaY, speed = 0.0015) {
  return Math.exp(-deltaY * speed)
}

export function movedBeyond(start, end, slop = CLICK_SLOP) {
  return Math.hypot(end.x - start.x, end.y - start.y) > slop
}

// Fit every box (world centre + size) into the viewport, padding around
// the content and never zooming in past `max` — the fit button, the
// double-click, and the first paint all land here.
export function fitCamera(boxes, viewport, { padding = 70, min = MIN_ZOOM, max = FIT_MAX_ZOOM } = {}) {
  if (!boxes.length) return { x: 0, y: 0, k: 1 }
  let minX = Infinity
  let maxX = -Infinity
  let minY = Infinity
  let maxY = -Infinity
  for (const b of boxes) {
    minX = Math.min(minX, b.x - b.w / 2)
    maxX = Math.max(maxX, b.x + b.w / 2)
    minY = Math.min(minY, b.y - b.h / 2)
    maxY = Math.max(maxY, b.y + b.h / 2)
  }
  const width = Math.max(1, maxX - minX + 2 * padding)
  const height = Math.max(1, maxY - minY + 2 * padding)
  const k = clampZoom(Math.min(viewport.w / width, viewport.h / height), min, max)
  const cx = (minX + maxX) / 2
  const cy = (minY + maxY) / 2
  return { k, x: viewport.w / 2 - cx * k, y: viewport.h / 2 - cy * k }
}

// centre a world point at a given zoom — the camera move on expand
export function centerOn(point, viewport, k = 1) {
  return { k, x: viewport.w / 2 - point.x * k, y: viewport.h / 2 - point.y * k }
}

// "Already focused": the point sits within a couple of screen pixels of
// the viewport centre at (almost) 1:1. Space reads this before deciding to
// fit, so a focus that already happened is not applied a second time.
export const FOCUS_CENTER_SLOP = 2
export const FOCUS_ZOOM_SLOP = 0.005

export function atFocus(
  camera,
  point,
  viewport,
  { centerSlop = FOCUS_CENTER_SLOP, zoomSlop = FOCUS_ZOOM_SLOP } = {},
) {
  if (!viewport.w || !viewport.h) return false
  const screen = toScreen(camera, point)
  return (
    Math.abs(camera.k - 1) <= zoomSlop &&
    Math.abs(screen.x - viewport.w / 2) <= centerSlop &&
    Math.abs(screen.y - viewport.h / 2) <= centerSlop
  )
}

// Already fitted: camera equals fitCamera(...) for this set of boxes.
export function atFit(
  camera,
  boxes,
  viewport,
  opts,
  { centerSlop = FOCUS_CENTER_SLOP, zoomSlop = FOCUS_ZOOM_SLOP } = {},
) {
  if (!viewport.w || !viewport.h || !boxes.length) return false
  const target = fitCamera(boxes, viewport, opts)
  return (
    Math.abs(camera.k - target.k) <= zoomSlop &&
    Math.abs(camera.x - target.x) <= centerSlop &&
    Math.abs(camera.y - target.y) <= centerSlop
  )
}

// The pan (screen px) that brings a box inside the viewport without
// touching the zoom. A box already visible asks for no move, so keyboard
// navigation only shifts the map when the focus actually left the screen.
// A box wholly off screen is centred (the eye lands where the card is);
// one merely clipped at an edge is nudged just clear of it, so the
// surrounding map keeps its place.
export function revealShift(camera, box, viewport, margin = 40) {
  const left = (box.x - box.w / 2) * camera.k + camera.x
  const right = (box.x + box.w / 2) * camera.k + camera.x
  const top = (box.y - box.h / 2) * camera.k + camera.y
  const bottom = (box.y + box.h / 2) * camera.k + camera.y
  if (right < 0 || left > viewport.w || bottom < 0 || top > viewport.h) {
    return {
      dx: viewport.w / 2 - (box.x * camera.k + camera.x),
      dy: viewport.h / 2 - (box.y * camera.k + camera.y),
    }
  }
  let dx = 0
  let dy = 0
  if (left < margin) dx = margin - left
  else if (right > viewport.w - margin) dx = viewport.w - margin - right
  if (top < margin) dy = margin - top
  else if (bottom > viewport.h - margin) dy = viewport.h - margin - bottom
  return dx || dy ? { dx, dy } : null
}

export function usePanZoom() {
  const camera = ref({ x: 0, y: 0, k: 1 })
  return {
    camera,
    pan(dx, dy) {
      camera.value = panBy(camera.value, dx, dy)
    },
    zoomAtPoint(point, factor) {
      camera.value = zoomAt(camera.value, point, factor)
    },
    fit(boxes, viewport, opts) {
      camera.value = fitCamera(boxes, viewport, opts)
    },
    center(point, viewport, k) {
      camera.value = centerOn(point, viewport, k)
    },
    set(next) {
      camera.value = next
    },
  }
}
