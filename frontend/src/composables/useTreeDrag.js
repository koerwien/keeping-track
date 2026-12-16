// The map's pointer gestures: the background pans, a card is placed by
// dragging it, and Ctrl/⌘ turns that placement drag into a re-parent. A
// press that never passes the click slop is still a click, so this file
// also owns the two latches the card handlers consult: the click that
// tails a drag, and the click that commits an open rename. One function
// answers both, so no handler can honour one and forget the other.
//
// The DOM and the data belong to the view (surface, camera, simNodes, the
// simulation); this is the gesture machine over them.
import { ref } from 'vue'
import { canReparent } from '../graph/reparent'
import { movedBeyond, toWorld } from './usePanZoom'

// dragging near an edge pans the map, so a distant target is reachable
const EDGE_PAN_MARGIN = 56
const EDGE_PAN_SPEED = 14

// A drag runs the sim hot: the link chain must keep up with the pointer,
// so the kin travel with the carried card instead of trailing behind it
// while the links stretch.
const DRAG_ALPHA = 0.6

// The layout wakes only once the drag has travelled this far: below it
// the pinned card follows the pointer while the map holds still, so
// starting to drag does nothing to the whole layout. A grab also freezes
// the card's own tree's separation and charge, which only matters once
// the card is genuinely on its way somewhere.
const DRAG_TRAVEL = 40

export function useTreeDrag({
  surface,
  camera,
  simNodes,
  getSim,
  pan,
  stopCameraGlide,
  isRenaming,
  isPinned,
  reduceMotion,
  rootDropBand,
  onReparent,
  onPlace,
  onBackgroundClick,
}) {
  const panning = ref(false)
  const draggingStem = ref(null)
  // Ctrl/⌘ turns a placement drag into a re-parent drag; the target card,
  // whether dropping on it would be a real, legal move
  const reparentActive = ref(false)
  const reparentTargetStem = ref(null)
  const reparentTargetValid = ref(false)
  // the root drop band is armed: the pointer is over it, so a release
  // moves the dragged card to the root level (parent null)
  const reparentRootArmed = ref(false)

  let panDrag = null // the background pan
  let nodeDrag = null // a card pulled across the map
  let dragEndedInClick = false // a placement drag is not an open/collapse
  let renameCommitStem = null // the click that commits a rename is not a collapse
  let edgePanRaf = 0

  // --- the click latches ---------------------------------------------
  // True once per gesture tail: the caller swallows that click.
  function consumedByGesture(stem) {
    if (dragEndedInClick) {
      dragEndedInClick = false
      return true
    }
    if (renameCommitStem === stem) {
      renameCommitStem = null
      return true
    }
    return false
  }

  // --- a card drag ---------------------------------------------------

  function beginNodeDrag(event, card) {
    const node = simNodes.find((n) => n.stem === card.dataset.stem)
    if (!node) return
    dragEndedInClick = false
    nodeDrag = {
      id: event.pointerId,
      node,
      card,
      start: { x: event.clientX, y: event.clientY },
      last: { x: event.clientX, y: event.clientY },
      startWorld: null,
      moved: false,
      woke: false,
      base: null,
    }
  }

  function placeDraggedAt(point) {
    if (!nodeDrag) return
    // the drag's anchor is fixed in world space when the drag starts, so an
    // auto-pan under a still pointer carries the card along with the map
    const to = toWorld(camera.value, point)
    const n = nodeDrag.node
    n.fx = nodeDrag.base.x + (to.x - nodeDrag.startWorld.x)
    n.fy = nodeDrag.base.y + (to.y - nodeDrag.startWorld.y)
    n.x = n.fx
    n.y = n.fy
  }

  // the node under the pointer — card or bubble — ignoring the dragged one
  function reparentTargetAt(point) {
    const stack = document.elementsFromPoint?.(point.x, point.y) ?? []
    for (const element of stack) {
      const el = element.closest?.('.graph-node, .tree-bubble')
      if (!el || el === nodeDrag?.card) continue
      const target = simNodes.find((n) => n.stem === el.dataset.stem)
      if (target) return target
    }
    return null
  }

  // is the pointer over the root drop band? The band is screen space, the
  // same coordinates the pointer events report
  function overRootBand(point) {
    const band = rootDropBand?.()
    if (!band) return false
    const rect = band.getBoundingClientRect()
    return (
      point.x >= rect.left &&
      point.x <= rect.right &&
      point.y >= rect.top &&
      point.y <= rect.bottom
    )
  }

  function setReparentTarget(target, active) {
    const wasActive = reparentActive.value
    reparentActive.value = active
    reparentTargetStem.value = active && target ? target.stem : null
    reparentTargetValid.value =
      active && target ? canReparent(simNodes, nodeDrag.node.stem, target.stem) : false
    if (active && !wasActive) freezeSimulationForReparent()
    else if (!active && wasActive) resumeSimulationAfterReparent()
  }

  function updateReparentTarget(point, modifier) {
    if (!nodeDrag?.moved || !modifier) {
      setReparentTarget(null, false)
      return
    }
    // the band wins over any card under it: the pointer there means root
    // level, so no card target and no card highlight
    if (overRootBand(point)) {
      reparentRootArmed.value = true
      setReparentTarget(null, true)
      return
    }
    reparentRootArmed.value = false
    setReparentTarget(reparentTargetAt(point), true)
  }

  function clearReparent() {
    reparentActive.value = false
    reparentTargetStem.value = null
    reparentTargetValid.value = false
    reparentRootArmed.value = false
  }

  // re-parent mode freezes the map: only the dragged card moves, so a
  // target cannot drift away. Pinned cards stay pinned; the rest are
  // stopped with their velocities zeroed.
  function freezeSimulationForReparent() {
    const sim = getSim()
    if (!sim) return
    sim.stop()
    sim.alphaTarget(0)
    for (const n of simNodes) {
      if (n === nodeDrag?.node) continue
      n.vx = 0
      n.vy = 0
    }
  }

  // leaving re-parent mode before a valid drop resumes ordinary placement
  function resumeSimulationAfterReparent() {
    const sim = getSim()
    if (!sim) return
    sim.alpha(0.3).alphaTarget(0.3).restart()
  }

  // --- the edge pan --------------------------------------------------

  // pointer distance from the nearest surface edge → per-frame camera move;
  // zero away from the margins, strongest at (or beyond) the edge
  function edgePanVector(point) {
    const rect = surface.value?.getBoundingClientRect()
    if (!rect) return { dx: 0, dy: 0 }
    const pull = (distance) =>
      Math.max(0, Math.min(1, (EDGE_PAN_MARGIN - distance) / EDGE_PAN_MARGIN))
    const left = pull(point.x - rect.left)
    const right = pull(rect.right - point.x)
    const top = pull(point.y - rect.top)
    const bottom = pull(rect.bottom - point.y)
    return {
      dx: EDGE_PAN_SPEED * (left - right),
      dy: EDGE_PAN_SPEED * (top - bottom),
    }
  }

  function edgePanStep() {
    if (!nodeDrag?.moved) {
      edgePanRaf = 0
      return
    }
    const point = nodeDrag.last
    const { dx, dy } = edgePanVector(point)
    if (dx || dy) {
      pan(dx, dy)
      placeDraggedAt(point) // the card stays under the pointer as the map moves
      wakeOnTravel() // the pan can carry the card past the travel threshold
      if (reparentActive.value) updateReparentTarget(point, true)
    }
    edgePanRaf = requestAnimationFrame(edgePanStep)
  }

  function startEdgePan() {
    if (!edgePanRaf) edgePanRaf = requestAnimationFrame(edgePanStep)
  }

  function stopEdgePan() {
    cancelAnimationFrame(edgePanRaf)
    edgePanRaf = 0
  }

  // unmount: the edge-pan loop must not outlive the map
  function stop() {
    stopEdgePan()
  }

  // The first movement past the slop promotes the press to a drag: pin
  // the card under the pointer. The layout stays frozen until the drag
  // has travelled (wakeOnTravel); a re-parent drag freezes it instead.
  function moveNodeDrag(event) {
    const now = { x: event.clientX, y: event.clientY }
    if (!nodeDrag.moved) {
      if (!movedBeyond(nodeDrag.start, now)) return
      nodeDrag.moved = true
      nodeDrag.base = { x: nodeDrag.node.x ?? 0, y: nodeDrag.node.y ?? 0 }
      nodeDrag.startWorld = toWorld(camera.value, nodeDrag.start)
      nodeDrag.node.fx = nodeDrag.base.x
      nodeDrag.node.fy = nodeDrag.base.y
      nodeDrag.card.setPointerCapture?.(event.pointerId)
      draggingStem.value = nodeDrag.node.stem
      stopCameraGlide() // the camera must not glide under the finger
      startEdgePan()
    }
    nodeDrag.last = now
    placeDraggedAt(now)
    wakeOnTravel()
    updateReparentTarget(now, event.ctrlKey || event.metaKey)
  }

  // waking the layout: only a drag that has travelled far enough that its
  // neighbours must make room — a small grab holds the map still. A
  // re-parent drag keeps the map frozen, so a target cannot drift away.
  function wakeOnTravel() {
    if (!nodeDrag?.moved || nodeDrag.woke || reparentActive.value) return
    const n = nodeDrag.node
    const travel = Math.hypot(n.fx - nodeDrag.base.x, n.fy - nodeDrag.base.y)
    if (travel < DRAG_TRAVEL) return
    nodeDrag.woke = true
    getSim()?.alphaTarget(DRAG_ALPHA).restart()
  }

  function endNodeDrag(event, cancelled = false) {
    const { node, moved } = nodeDrag
    const modifier = !!event && (event.ctrlKey || event.metaKey)
    const overBand =
      !cancelled && moved && modifier && overRootBand({ x: event.clientX, y: event.clientY })
    const target =
      !cancelled && moved && modifier && !overBand
        ? reparentTargetAt({ x: event.clientX, y: event.clientY })
        : null
    const didReparent =
      overBand || (!!target && canReparent(simNodes, node.stem, target.stem))
    const wasReparenting = reparentActive.value
    const sim = getSim()

    nodeDrag = null
    draggingStem.value = null
    dragEndedInClick = moved // the click that follows is the tail of the drag
    stopEdgePan()
    clearReparent()
    if (!moved) return

    if (didReparent) {
      // the refreshed forest rebuilds this branch under its new parent
      node.fx = null
      node.fy = null
      node.vx = 0
      node.vy = 0
      if (sim) {
        sim.alphaTarget(0)
        if (reduceMotion) {
          for (let i = 0; i < 120; i++) sim.tick()
          sim.stop()
        }
      }
      onReparent({ stem: node.stem, parent: overBand ? null : target.stem })
      return
    }

    // an open box stays pinned regardless, so the camera still finds it;
    // otherwise the preference decides whether the drop keeps its exact
    // spot or the forces reclaim the card
    if (isPinned(node)) {
      node.fx = node.x
      node.fy = node.y
      // a *completed* normal drop (not a re-parent, not cancelled): the
      // caller decides whether the spot is kept and saved
      if (!cancelled) onPlace?.(node)
    } else {
      node.fx = null
      node.fy = null
      node.vx = 0
      node.vy = 0
    }
    if (sim) {
      sim.alphaTarget(0)
      // an invalid drop after a frozen re-parent drag resumes placement forces
      if (wasReparenting) sim.alpha(0.3).restart()
      if (reduceMotion) {
        for (let i = 0; i < 120; i++) sim.tick()
        sim.stop()
      }
    }
  }

  // --- pointer dispatch ----------------------------------------------

  function onPointerDown(event) {
    if (event.button !== 0) return
    renameCommitStem = null // every interaction starts a fresh suppression check
    const card = event.target.closest?.('.graph-node')
    // a bubble is the node's stand-in: dragging one places its node
    // through the same machinery a card drag runs
    const draggable = card ?? event.target.closest?.('.tree-bubble')
    if (draggable) {
      // a click on the card while its title input is open commits the rename;
      // the click that follows must not also collapse the box
      if (card && isRenaming(card.dataset.stem)) {
        renameCommitStem = card.dataset.stem
      }
      // the editor, the chip and ↗ keep their own gestures; anywhere else
      // on the card starts a drag candidate that is still a click
      if (!event.target.closest?.('.node-editor, .chip, button, .rename-input')) {
        beginNodeDrag(event, draggable)
      }
      return
    }
    panDrag = {
      id: event.pointerId,
      start: { x: event.clientX, y: event.clientY },
      last: { x: event.clientX, y: event.clientY },
      moved: false,
      // the element the gesture started on: the click's subject when the
      // gesture is a click (the pointer capture retargets the derived
      // click to the surface, so this is the only record of it)
      target: event.target,
    }
    panning.value = true
    surface.value?.setPointerCapture?.(event.pointerId)
  }

  function onPointerMove(event) {
    if (nodeDrag && event.pointerId === nodeDrag.id) {
      moveNodeDrag(event)
      return
    }
    if (!panDrag || event.pointerId !== panDrag.id) return
    const now = { x: event.clientX, y: event.clientY }
    if (!panDrag.moved && movedBeyond(panDrag.start, now)) panDrag.moved = true
    if (panDrag.moved) pan(now.x - panDrag.last.x, now.y - panDrag.last.y)
    panDrag.last = now
  }

  function onPointerUp(event) {
    if (nodeDrag && event.pointerId === nodeDrag.id) {
      endNodeDrag(event)
      return
    }
    if (!panDrag || event.pointerId !== panDrag.id) return
    const wasClick = !panDrag.moved
    const target = panDrag.target
    panDrag = null
    panning.value = false
    if (!wasClick) return
    // a non-drag click reports the element it started on: the view
    // decides — a background blurs selection, a bubble selects its node
    onBackgroundClick(target)
  }

  function onPointerCancel(event) {
    if (nodeDrag && event.pointerId === nodeDrag.id) {
      endNodeDrag(event, true)
      return
    }
    if (!panDrag || event.pointerId !== panDrag.id) return
    panDrag = null
    panning.value = false
  }

  return {
    panning,
    draggingStem,
    reparentActive,
    reparentTargetStem,
    reparentTargetValid,
    reparentRootArmed,
    consumedByGesture,
    onPointerDown,
    onPointerMove,
    onPointerUp,
    onPointerCancel,
    stop,
  }
}
