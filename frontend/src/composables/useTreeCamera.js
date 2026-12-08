// Where the map's camera is and where a deliberate move takes it: the wheel
// zoom, the fit and 1:1 buttons, centring a node or the open box, and the
// nudge that brings a keyboard-selected card back on screen. A glide can be
// stopped, because a drag or a direct move must never fight it for a frame.
//
// The cards and their measured boxes belong to the view; this is the camera
// over them. usePanZoom stays the pure transform — this composes it.
import { atFit, centerOn, clampZoom, fitCamera, revealShift, usePanZoom, wheelFactor } from './usePanZoom'

// The follow's per-frame step: how much of the remaining gap the camera
// covers each frame while it tracks the settling layout.
const FOLLOW_EASE = 0.15

export function useTreeCamera({
  surface,
  viewport,
  nodes,
  expandedStem,
  selectedStem,
  kinBoxes,
  followTarget,
  reduceMotion,
  measureBoxes,
  boxes,
  boxFor,
}) {
  const { camera, pan: panCamera, zoomAtPoint: zoomCamera, fit, center, set: setCamera } =
    usePanZoom()

  let raf = null
  // the first fit is once per map: a manual fit also counts, so a later
  // payload never yanks the camera back to the overview
  let fitted = false
  // the kin-only walk's follow: the camera eases toward the converging
  // kin fit while the layout re-settles, instead of waiting for the
  // settle's end. Alive only while the walk's regime holds.
  let following = false

  // a direct camera move or a drag stops an in-flight glide — or a follow
  // — so the two cannot fight for the same frame
  function stopGlide() {
    cancelAnimationFrame(raf)
    following = false
  }

  function pan(dx, dy) {
    stopGlide()
    panCamera(dx, dy)
  }

  function zoomAtPoint(point, factor) {
    stopGlide()
    zoomCamera(point, factor)
  }

  function onWheel(event) {
    if (event.target.closest?.('.node-editor')) return // the text scrolls, the map does not
    event.preventDefault()
    const rect = surface.value.getBoundingClientRect()
    const point = { x: event.clientX - rect.left, y: event.clientY - rect.top }
    zoomAtPoint(point, wheelFactor(event.deltaY, event.ctrlKey ? 0.01 : 0.0015))
  }

  function zoomBy(factor) {
    zoomAtPoint({ x: viewport.w / 2, y: viewport.h / 2 }, factor)
  }

  function fitView() {
    stopGlide()
    fitted = true
    measureBoxes()
    fit(boxes(), viewport)
  }

  // reset: back to 100 %, centred on the forest — not the fit's zoom-out
  function resetView() {
    stopGlide()
    measureBoxes()
    const all = boxes()
    if (!all.length) return
    const minX = Math.min(...all.map((b) => b.x - b.w / 2))
    const maxX = Math.max(...all.map((b) => b.x + b.w / 2))
    const minY = Math.min(...all.map((b) => b.y - b.h / 2))
    const maxY = Math.max(...all.map((b) => b.y + b.h / 2))
    center({ x: (minX + maxX) / 2, y: (minY + maxY) / 2 }, viewport, 1)
  }

  function animateCamera(target, ms = 260) {
    stopGlide()
    if (reduceMotion) {
      setCamera(target)
      return
    }
    const from = { ...camera.value }
    const started = performance.now()
    const step = (now) => {
      const t = Math.min(1, (now - started) / ms)
      const eased = 1 - Math.pow(1 - t, 3)
      setCamera({
        x: from.x + (target.x - from.x) * eased,
        y: from.y + (target.y - from.y) * eased,
        k: from.k + (target.k - from.k) * eased,
      })
      if (t < 1) raf = requestAnimationFrame(step)
    }
    raf = requestAnimationFrame(step)
  }

  // centre a node at 100 %
  function focusStem(node) {
    animateCamera(centerOn({ x: node.fx ?? node.x, y: node.fy ?? node.y }, viewport, 1))
  }

  // centre the open box at 100 % — also on return from classic, where the
  // box was already open and the expansion watcher did not re-fire
  function focusExpanded() {
    const stem = expandedStem.value
    const n = stem && nodes.find((x) => x.stem === stem)
    if (!n || !viewport.w) return
    if (n.fx == null) n.fx = n.x
    if (n.fy == null) n.fy = n.y
    focusStem(n)
  }

  // the selected node's immediate kin, boxed — the view composes it from
  // its own kin computation; Space's toggle and the follow both frame it
  function focusKin() {
    if (!viewport.w || !viewport.h) return false
    measureBoxes()
    const kin = kinBoxes()
    if (!kin.length) return false
    animateCamera(fitCamera(kin, viewport))
    return true
  }

  // Space reads this before toggling back to whole-forest fit.
  function kinFitted() {
    if (!viewport.w || !viewport.h) return false
    measureBoxes()
    return atFit(camera.value, kinBoxes(), viewport)
  }

  // The walk's camera: the move re-settles the layout around the new
  // selection, and the camera eases toward the converging fit instead of
  // waiting for the settle's end — the framing motion starts when the walk
  // lands and lands exactly fitted when the layout does. `followTarget` is
  // what the walk frames (the selected node's neighbourhood in the regimes
  // that reshape on a walk) and doubles as the gate: null — the setting
  // off, a card stop, a cleared selection — breaks the follow within a
  // frame, and a user pan, zoom, drag or fit breaks it through stopGlide,
  // exactly as a glide is stopped.
  function followKin() {
    if (!viewport.w || !viewport.h) return
    measureBoxes()
    stopGlide()
    following = true
    const step = () => {
      if (!following) return
      const frame = followTarget()
      if (!frame || !frame.length) {
        following = false
        return
      }
      const target = fitCamera(frame, viewport)
      setCamera({
        x: camera.value.x + (target.x - camera.value.x) * FOLLOW_EASE,
        y: camera.value.y + (target.y - camera.value.y) * FOLLOW_EASE,
        k: camera.value.k + (target.k - camera.value.k) * FOLLOW_EASE,
      })
      raf = requestAnimationFrame(step)
    }
    raf = requestAnimationFrame(step)
  }

  // The settle's end: stop the follow and land the exact fit — the loop
  // has been easing all along, so this is the last step's remainder. A
  // follow that a gesture or a regime exit broke is left where it stopped.
  function endFollow() {
    if (!following) return
    following = false
    stopGlide()
    const frame = followTarget()
    if (frame && frame.length) setCamera(fitCamera(frame, viewport))
  }

  function focusSelected() {
    return focusKin()
  }

  // Keyboard navigation can land on a card the camera left off screen:
  // slide the map just far enough to show it, with the zoom untouched. A
  // card already in view asks for no move, so stepping around the visible
  // cluster never makes the map swim; the reveal is a smooth glide, and a
  // reduced-motion user gets the jump instead.
  function revealStem(stem) {
    if (!stem || !viewport.w) return
    measureBoxes() // the box's height is what the card actually rendered
    const box = boxFor(stem)
    if (!box) return
    const shift = revealShift(camera.value, box, viewport)
    if (!shift) return
    animateCamera({
      x: camera.value.x + shift.dx,
      y: camera.value.y + shift.dy,
      k: camera.value.k,
    })
  }

  // A saved camera from settings.json: adopt it as the first paint's view
  // and count the map as fitted, so maybeFit never yanks it back to the
  // overview. A malformed value simply leaves the first fit in charge.
  function restore(next) {
    if (!next) return
    const x = Number(next.x)
    const y = Number(next.y)
    const k = Number(next.k)
    if (!Number.isFinite(x) || !Number.isFinite(y) || !Number.isFinite(k) || k <= 0) return
    stopGlide()
    fitted = true
    setCamera({ x, y, k: clampZoom(k) })
  }

  // The live camera, or null when the map has not positioned itself yet
  // (hidden behind classic, no fit has run): App saves null rather than a
  // meaningless origin that would replace a real saved camera.
  function cameraState() {
    return fitted ? { ...camera.value } : null
  }

  // The first build fits the cards once they are in the DOM: their
  // content-sized heights are the fit's input, and the first paint is where
  // they exist. An unchanged camera is never touched again.
  function maybeFit() {
    if (fitted || !nodes.length || !viewport.w || !viewport.h) return
    measureBoxes()
    fitted = true
    fit(boxes(), viewport)
  }

  return {
    camera,
    pan,
    zoomAtPoint,
    stopGlide,
    onWheel,
    zoomBy,
    fitView,
    resetView,
    restore,
    cameraState,
    focusStem,
    focusExpanded,
    focusKin,
    followKin,
    endFollow,
    kinFitted,
    focusSelected,
    revealStem,
    maybeFit,
  }
}
