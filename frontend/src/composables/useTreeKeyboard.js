// The map's keyboard: arrows walk the forest (parent, first child, cyclic
// siblings), Enter opens, Escape closes, Tab rotates the stars, Space
// frames the selection and A toggles hiding archived nodes. It listens on
// the window, so it must ignore keys while the map is hidden — the node
// page's Escape is not the map's.
import { onBeforeUnmount, onMounted } from 'vue'
import { ownsKeys } from './useKeyboard'
import { nextStarred } from '../graph/starred'

const ARROWS = new Set(['ArrowUp', 'ArrowDown', 'ArrowLeft', 'ArrowRight'])

function xOf(node) {
  if (Number.isFinite(node?.fx)) return node.fx
  if (Number.isFinite(node?.x)) return node.x
  return 0
}

function horizontalSiblingOrder(siblings) {
  // `fx` wins while pinned/dragging; finite x only; stable stem tie-break
  return [...siblings].sort((a, b) => xOf(a) - xOf(b) || String(a.stem).localeCompare(String(b.stem)))
}

function alignedChild(nodes, parent) {
  // ↓ picks the child most x-aligned with the parent; stable tie-breaks
  const parentX = xOf(parent)
  const children = nodes.filter((n) => n.parent === parent.stem)
  if (!children.length) return parent.stem
  return [...children].sort((a, b) => {
    const da = Math.abs(xOf(a) - parentX)
    const db = Math.abs(xOf(b) - parentX)
    return da - db || xOf(a) - xOf(b) || String(a.stem).localeCompare(String(b.stem))
  })[0].stem
}

export function useTreeKeyboard({
  visible,
  expanded,
  nodes,
  selectedStem,
  expandedStem,
  starredStems,
  camera,
  viewport,
  revealStem,
  focusKin,
  kinFitted,
  fitView,
  onExpand,
  onCollapse,
  onRotate,
  onRotateBack,
  onToggleHideArchived,
  onDelete,
  onAddChild,
  onWalk,
}) {
  function currentStem() {
    return selectedStem.value ?? expandedStem.value ?? nodes[0]?.stem ?? null
  }

  function targetFor(currentStem, key) {
    const current = nodes.find((n) => n.stem === currentStem)
    if (!current) return currentStem
    if (key === 'ArrowUp') return current.parent ?? currentStem
    if (key === 'ArrowDown') return alignedChild(nodes, current)
    if (key === 'ArrowLeft' || key === 'ArrowRight') {
      const siblings = horizontalSiblingOrder(nodes.filter((n) => n.parent === current.parent))
      if (siblings.length < 2) return currentStem
      const index = siblings.findIndex((n) => n.stem === currentStem)
      if (index === -1) return currentStem
      const delta = key === 'ArrowLeft' ? -1 : 1
      return siblings[(index + delta + siblings.length) % siblings.length].stem
    }
    return currentStem
  }

  function moveTo(target) {
    if (!target) return
    const moved = target !== selectedStem.value
    // match clicks: moving selection collapses any open box
    if (expandedStem.value && expandedStem.value !== target) onCollapse()
    selectedStem.value = target
    // a target the camera left behind is glided into view; one already on
    // screen leaves the map exactly where it is
    revealStem(target)
    // the walk's regime: a kin-only move re-settles the layout around the
    // new kin, and once it settles the camera frames the whole kin. A walk
    // that stayed put re-settles nothing, so it asks for no fit.
    onWalk?.(moved)
  }

  // Tab's star jump: rotate to the next/previous pinned note, always landing
  // collapsed. Returns whether a star was there to land on. The prose editor
  // handles Tab through this too, since expanding a note focuses its textarea.
  function rotateStar(direction) {
    const target = nextStarred(starredStems.value, selectedStem.value, direction)
    if (!target) return false
    // moveTo keeps an open box when it is the target itself; Tab closes it
    // anyway, so the star it lands on is always collapsed
    if (expandedStem.value === target) onCollapse()
    moveTo(target)
    return true
  }

  // Tab in the prose editor is the map's star jump, not a focus move; the
  // other keys fall through to the window handler, whose editable guard
  // leaves them to the editor.
  function onEditorKeydown(event) {
    if (event.key !== 'Tab') return
    if (event.ctrlKey || event.metaKey || event.altKey || event.isComposing) return
    if (!rotateStar(event.shiftKey ? -1 : 1)) return
    event.preventDefault()
  }

  // Escape closes an open box (the map has no ↑ to fall back to); a
  // collapse flushes prose and keeps selection. With nothing expanded,
  // Escape on a selected collapsed node clears the selection.
  function onKey(event) {
    if (!visible()) return
    if (event.ctrlKey || event.metaKey || event.altKey || event.isComposing) return
    const key = event.key

    if (key === 'Escape') {
      if (expanded()) {
        event.preventDefault()
        onCollapse()
        return
      }
      if (selectedStem.value) {
        event.preventDefault()
        selectedStem.value = null
      }
      return
    }

    // typing, or a card button, has the focus: arrows and Enter are not ours
    if (ownsKeys(event.target)) return

    // A: toggle the per-forest hide-archived view preference
    if (key === 'a' || key === 'A') {
      event.preventDefault()
      onToggleHideArchived?.()
      return
    }

    // S / Shift+S: the status chip's left / right click on the selected node
    if (key === 's' || key === 'S') {
      const stem = selectedStem.value ?? expandedStem.value
      const node = stem && nodes.find((n) => n.stem === stem)
      if (!node) return
      event.preventDefault()
      if (event.shiftKey) onRotateBack?.(node)
      else onRotate?.(node)
      return
    }

    // Backspace: the selected card's ✕ — the same confirm as the button
    if (key === 'Backspace') {
      const stem = selectedStem.value ?? expandedStem.value
      const node = stem && nodes.find((n) => n.stem === stem)
      if (!node) return
      event.preventDefault()
      onDelete?.(node)
      return
    }

    // +: the card's + button — expand the selection and open its
    // add-child input
    if (key === '+') {
      const stem = currentStem()
      if (!stem) return
      event.preventDefault()
      onAddChild?.(stem)
      return
    }

    if (key === 'Enter') {
      const stem = currentStem()
      if (!stem) return
      event.preventDefault()
      selectedStem.value = stem
      if (expandedStem.value !== stem) onExpand(stem)
      return
    }

    // Tab is the star jump list: rotate the selection through the pinned
    // notes in map order, always landing collapsed. With no stars there is
    // nothing to walk, so Tab keeps its native focus move.
    if (key === 'Tab') {
      if (!rotateStar(event.shiftKey ? -1 : 1)) return
      event.preventDefault()
      return
    }

    // Space reads the camera first: if kin is already fitted it fits the
    // whole forest; otherwise it fits kin. With no selection there is no
    // kin, so it just fits every time. Holding Space must not flicker
    // between the two views, so a repeat is swallowed.
    if (key === ' ') {
      event.preventDefault()
      if (event.repeat) return
      if (kinFitted()) {
        fitView()
        return
      }
      if (!focusKin()) fitView()
      return
    }

    if (!ARROWS.has(key)) return
    event.preventDefault()
    // with no selection and no open box, any arrow enters the forest at
    // the first root — the walk's implicit current at nodes[0] made ↓
    // step past it into a child and ←/→ cycle from the second root
    if (!selectedStem.value && !expandedStem.value) {
      if (nodes[0]) moveTo(nodes[0].stem)
      return
    }
    moveTo(targetFor(currentStem(), key))
  }

  onMounted(() => window.addEventListener('keydown', onKey))
  onBeforeUnmount(() => window.removeEventListener('keydown', onKey))

  // the walk's move, named for callers outside the map's keys: the visit
  // trail's back/forward lands a stop on the map through the same home
  // the arrow keys walk through
  return { onEditorKeydown, onKey, walkTo: moveTo }
}
