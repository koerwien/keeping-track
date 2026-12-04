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

  // the materialized card under the pointer, ignoring the card being dragged
  function reparentTargetAt(point) {
    const stack = document.elementsFromPoint?.(point.x, point.y) ?? []
    for (const element of stack) {
      const card = element.closest?.('.graph-node')
      if (!card || card === nodeDrag?.card) continue
      const target = simNodes.find((n) => n.stem === card.dataset.stem)
      if (target) return target
    }
    return null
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
    setReparentTarget(reparentTargetAt(point), true)
  }

  function clearReparent() {
    reparentActive.value = false
    reparentTargetStem.value = null
    reparentTargetValid.value = false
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

  // The first movement past the slop promotes the press to a drag: pin the
  // card under the pointer; a plain drag warms the sim so its neighbours
  // make room, a re-parent drag freezes the layout instead.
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
      getSim()?.alphaTarget(0.3).restart()
      startEdgePan()
    }
    nodeDrag.last = now
    placeDraggedAt(now)
    updateReparentTarget(now, event.ctrlKey || event.metaKey)
  }

  function endNodeDrag(event, cancelled = false) {
    const { node, moved } = nodeDrag
    const modifier = !!event && (event.ctrlKey || event.metaKey)
    const target =
      !cancelled && moved && modifier
        ? reparentTargetAt({ x: event.clientX, y: event.clientY })
        : null
    const didReparent = !!target && canReparent(simNodes, node.stem, target.stem)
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
      onReparent({ stem: node.stem, parent: target.stem })
      return
    }

    // an open box stays pinned regardless, so the camera still finds it;
    // otherwise the preference decides whether the drop keeps its exact
    // spot or the forces reclaim the card
    if (isPinned(node)) {
      node.fx = node.x
      node.fy = node.y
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
    onPlace() // roots may have moved during/after the drag
  }

  // --- pointer dispatch ----------------------------------------------

  function onPointerDown(event) {
    if (event.button !== 0) return
    renameCommitStem = null // every interaction starts a fresh suppression check
    const card = event.target.closest?.('.graph-node')
    if (card) {
      // a click on the card while its title input is open commits the rename;
      // the click that follows must not also collapse the box
      if (isRenaming(card.dataset.stem)) {
        renameCommitStem = card.dataset.stem
      }
      // the editor, the chip and ↗ keep their own gestures; anywhere else
      // on the card starts a drag candidate that is still a click
      if (!event.target.closest?.('.node-editor, .chip, button, .rename-input')) {
        beginNodeDrag(event, card)
      }
      return
    }
    panDrag = {
      id: event.pointerId,
      start: { x: event.clientX, y: event.clientY },
      last: { x: event.clientX, y: event.clientY },
      moved: false,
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
    panDrag = null
    panning.value = false
    if (!wasClick) return
    // a non-drag background click blurs selection; collapse any open box
    onBackgroundClick()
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
    consumedByGesture,
    onPointerDown,
    onPointerMove,
    onPointerUp,
    onPointerCancel,
    stop,
  }
}
