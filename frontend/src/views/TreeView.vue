<script setup>
// The tree view: the whole forest as force-laid-out nodes (TREE-VIEW.md).
// Pan and zoom the map, drag a card to place it, and click a node to open
// its prose in place — one at a time — with the status chip and the ↗ node
// page beside it.
import { computed, nextTick, onBeforeUnmount, onMounted, reactive, ref, watch } from 'vue'
import { COLLAPSED_SIZE, boxSize } from '../graph/layout'
import {
  DEFAULT_EMPHASIS,
  EMPHASIS_STEP,
  emphasisFor,
  graphDistances,
  revealFor,
} from '../graph/proximity'
import { useLineEditor } from '../composables/useLineEditor'
import GraphNode from '../components/GraphNode.vue'
import BrandLine from '../components/BrandLine.vue'
import BulkTitles from '../components/BulkTitles.vue'
import { focusOnOpen } from '../focusOnOpen'
import { useTreeCamera } from '../composables/useTreeCamera'
import { useTreeDrag } from '../composables/useTreeDrag'
import { useTreeKeyboard } from '../composables/useTreeKeyboard'
import { useTreeSimulation } from '../composables/useTreeSimulation'

const props = defineProps({
  nodes: { type: Array, default: () => [] },
  expanded: { type: Object, default: null },
  // the mode switch keeps this view mounted — hidden while classic is up,
  // so positions and camera survive the round trip (TREE-VIEW.md §2)
  visible: { type: Boolean, default: false },
  // off: a dropped card rejoins the forces; on: it stays where placed,
  // and its spot is saved per forest
  pinDraggedNodes: { type: Boolean, default: false },
  // per-forest saved placements (stem → {x,y}); restored while
  // pinDraggedNodes is on, kept while it's off
  pinnedPositions: { type: Object, default: () => ({}) },
  // per-forest preference: the walk's camera follow (the settings toggle)
  followLayout: { type: Boolean, default: true },
  // per-forest preference: the surface texture (the settings switch)
  mapTexture: { type: String, default: 'paper' },
  // per-forest view preference: archived nodes are not on the map
  hideArchived: { type: Boolean, default: false },
  // the persisted focus strength: 0 = no emphasis, 1 = the full curve
  emphasis: { type: Number, default: DEFAULT_EMPHASIS },
})
const emit = defineEmits([
  'rotate',
  'rotate-back',
  'expand',
  'collapse',
  'open-page',
  'prose-input',
  'prose-blur',
  'toggle-mode',
  'go-settings',
  'go-info',
  'add-child',
  'add-root',
  'rename',
  'reparent',
  'pin-position',
  'toggle-pin',
  'set-status',
  'make-todo',
  'del',
  'archive-done',
  'delete-archived',
  'toggle-hide-archived',
  'emphasis',
])

const vFocusOnOpen = focusOnOpen

const surface = ref(null)
const viewport = reactive({ w: 0, h: 0 })
const simNodes = reactive([])
const links = ref([])
// one expanded node at a time — the classic node's own payload, in a box
const expandedStem = computed(() => props.expanded?.stem ?? null)
// selection is separate from expansion: a click selects, a click on the
// selected node toggles expansion, and a double-click selects + expands.
// App owns it (v-model): the map's selection is the position the classic
// side navigates to, so the parent must see it
const selectedStem = defineModel('selected')
// Tab's walk: the stars in the map's own payload order. The payload carries
// only a `pinned` flag, so this is the one order both directions share.
const starredStems = computed(() => simNodes.filter((n) => n.pinned).map((n) => n.stem))
// how strongly the map recedes away from the selected node (0 = none).
// The parent owns the persisted value; the local copy keeps dragging
// smooth, and a commit on release writes it back to this forest.
const nearAmount = ref(props.emphasis)

watch(
  () => props.emphasis,
  (amount) => {
    if (amount !== nearAmount.value) nearAmount.value = amount
  },
)
function commitEmphasis() {
  emit('emphasis', nearAmount.value)
}

// click-focus-less range: preventing the press would also cancel native
// range movement, so adjust the value manually from pointer x.
function setRangeFromPointer(event) {
  const el = event.currentTarget
  const rect = el.getBoundingClientRect()
  if (!rect.width) return
  const min = Number(el.min) || 0
  const max = Number(el.max) || 1
  const step = Number(el.step) || EMPHASIS_STEP
  const raw = min + ((event.clientX - rect.left) / rect.width) * (max - min)
  const clamped = Math.min(max, Math.max(min, raw))
  const stepped = Math.round(clamped / step) * step
  const value = Math.min(max, Math.max(min, stepped))
  el.value = String(value)
  nearAmount.value = value
  el.dispatchEvent(new Event('input', { bubbles: true }))
}
// capturing the pointer at press: a release outside the track still lands
// here, so every slide ends in a commit and the layout always re-settles.
// The press itself is prevented (the label) — the slider never holds
// focus, so stepping the forest afterwards is never blocked.
function onRangePointerdown(event) {
  event.currentTarget.setPointerCapture?.(event.pointerId)
  setRangeFromPointer(event)
}
function onRangePointermove(event) {
  if (event.buttons & 1) setRangeFromPointer(event)
}
function onRangePointerup(event) {
  setRangeFromPointer(event)
  // a focused input owns the map's keys — never let the slider hold focus
  event.currentTarget.blur?.()
  commitEmphasis()
}

// the stops the slider can land on — derived, so a different step gets the
// right number of ticks without a second number to keep in sync
const nearStops = Math.round(1 / EMPHASIS_STEP) + 1
// the slider's tooltip, by stop: what each of the five regimes shows
const nearTitle = computed(() => {
  if (!proximity.value) return 'select a node to focus its neighbourhood'
  if (nearAmount.value >= 1) return 'kin only — everything past the neighbourhood is hidden'
  if (nearAmount.value > 0.5) return 'the neighbourhood in full, the rest of the forest as bubbles'
  return 'how strongly cards recede away from the selected node'
})
// the selected card's payload entry — the focus slider, the kin wash and
// the header's bulk actions all read their subject from here
const selectedNode = computed(
  () => simNodes.find((n) => n.stem === selectedStem.value) ?? null,
)
// the header's crumbs: the selected node's path from its root, walked up
// the payload's parent links — the same crumbs the classic node page
// shows, each one a click that walks the map to that stem
const crumbNodes = computed(() => {
  const out = []
  let n = selectedNode.value
  while (n) {
    out.unshift(n)
    n = simNodes.find((x) => x.stem === n.parent)
  }
  return out
})
// the selected node's tree-hop distances; null when nothing is selected.
// Kept apart from the slider so dragging it never re-walks the forest.
const proximity = computed(() =>
  selectedNode.value ? graphDistances(simNodes, selectedNode.value.stem) : null,
)
// immediate kin of the selected node — the box is the selected node's
// box, so the expanded case is the same stem: parent red, children
// green, siblings blue, so the relation reads without tracing the edges.
// Siblings share a parent; roots have none (they are separate trees).
const kinStem = computed(() => selectedStem.value)
const parentStem = computed(
  () => simNodes.find((n) => n.stem === kinStem.value)?.parent ?? null,
)
const childStems = computed(() => {
  // a root's parent is null too: without a focus every root would count as
  // the focus's child and paint green
  const current = kinStem.value
  if (!current) return new Set()
  return new Set(simNodes.filter((n) => n.parent === current).map((n) => n.stem))
})
const siblingStems = computed(() => {
  const current = simNodes.find((n) => n.stem === kinStem.value)
  if (!current || current.parent == null) return new Set()
  return new Set(
    simNodes
      .filter((n) => n.stem !== current.stem && n.parent === current.parent)
      .map((n) => n.stem),
  )
})
// the focus fit's boxes: selected + immediate kin, no duplicates
const kinStems = computed(() => [
  ...new Set(
    [kinStem.value, parentStem.value, ...childStems.value, ...siblingStems.value].filter(Boolean),
  ),
])
// what the slider reveals for one stem: the kin (selected, parent,
// children, siblings — the same set the kin classes and Space's kin-fit
// use, siblings included even though they sit at 2 hops) is always a
// card; everything else follows the slider's regime. The one home the
// render lists, the simulation and the edges all read. Without a
// selection there is no regime — the whole forest is cards, so the
// simulation must run the whole forest too.
const revealOfStem = (stem) => {
  if (!proximity.value) return 'card'
  return revealFor(
    proximity.value.get(stem) ?? Infinity,
    nearAmount.value,
    kinStems.value.includes(stem),
  )
}
// the regimes' render lists: the cards the slider reveals, and the second
// stop's structure bubbles — the paint and the simulation read the same
// mapping, so they cannot drift
const cardNodes = computed(() => {
  if (!proximity.value) return simNodes
  return simNodes.filter((n) => revealOfStem(n.stem) === 'card')
})
const bubbles = computed(() => {
  if (!proximity.value) return []
  return simNodes.filter((n) => revealOfStem(n.stem) === 'bubble')
})
const reduceMotion =
  typeof window !== 'undefined' &&
  window.matchMedia?.('(prefers-reduced-motion: reduce)').matches

// --- the camera ---
// Where the map looks and every deliberate move: the wheel, the buttons, the
// fit, the focus glides, the reveal. Its boxes are the cards the view measures.
// The follow frames the selected node's neighbourhood in the two regimes
// that reshape on a walk, and null — the setting off, a card stop, a
// cleared selection — breaks it the same way a regime exit does.
function kinBoxes() {
  return kinStems.value.map((stem) => boxFor(stem)).filter(Boolean)
}
function followTarget() {
  if (!props.followLayout) return null
  if (proximity.value && nearAmount.value > 0.5) return kinBoxes()
  return null
}
const {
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
} = useTreeCamera({
  surface,
  viewport,
  nodes: simNodes,
  expandedStem,
  selectedStem,
  kinBoxes,
  followTarget,
  reduceMotion,
  measureBoxes,
  boxes,
  boxFor,
})

// a card's recede scale — the one policy the paint and the forces both
// read (proximity.js's emphasisFor), so a card's reserved circle is the
// size it is painted at and the dimmed cards pack denser
const scaleOf = (stem) =>
  proximity.value
    ? emphasisFor(proximity.value.get(stem) ?? Infinity, nearAmount.value).scale
    : 1

// --- the force layout ---
// One simulation over the view's nodes and links: the first settle, a gentle
// reheat on later payloads, the sizes an open box changes, and the pause a
// hidden view needs. useTreeSimulation owns it; the view keeps the data.
const simulation = useTreeSimulation({
  nodes: simNodes,
  links,
  expandedStem,
  reduceMotion,
  visible: () => props.visible,
  heightOf: (stem) => measured.get(stem) ?? COLLAPSED_SIZE.h,
  revealOf: revealOfStem,
  scaleOf,
  onFirstLayout: () => {
    measureBoxes()
    maybeFit()
  },
  onLayoutSettled: () => endFollow(),
  // the bubble a drag carries is in transit (the forces read this per
  // tick): its tree's circle neither chases it nor flees it while it
  // travels between trees
  draggedStem: () => draggingStem.value,
})

// the layout regime follows the committed emphasis and the selection: a
// stop crossing re-settles the simulation around what the slider reveals —
// the slider is a real zoom-out of what the map is. Without a selection
// there is no regime (the whole forest is cards), so only a change into
// or out of a selection, or a commit with one, re-settles. Within the
// recede a walk re-forms too: the scales own the reserved circles, so a
// new selection is a new equilibrium the layout must land at.
watch([() => props.emphasis, proximity], ([, prox], [, previous]) => {
  if (prox || previous) simulation.reconcile()
})

// the map's three one-line editors: add a child on an expanded node, add a
// root in the header, rename the expanded node's title in place. One
// machine, and opening any of them closes the other two (they share one
// `editors` group, so the rule cannot be forgotten at a call site). The
// card renders the first two and commits their names; the header owns the
// third. Each input focuses itself when it appears (v-focus-on-open).
const editors = []
const addChild = useLineEditor({ siblings: () => editors })
const addRoot = useLineEditor({ siblings: () => editors })
const rename = useLineEditor({ siblings: () => editors })
editors.push(addChild, addRoot, rename)

// the map's plus key: the card's + button — expand the node, then open
// its add-child input once the box is up. Opening the input during the
// expansion would be cancelled by the expandedStem watch, so the open
// waits for the box; the input focuses itself when it appears. The flag
// remembers that the plus key opened a collapsed card, so the card
// returns to where it was once the child lands (a card the + button
// opened was already open and stays open).
let plusExpandedStem = null
function requestAddChild(stem) {
  if (expandedStem.value === stem) {
    plusExpandedStem = null
    addChild.open(stem)
    return
  }
  plusExpandedStem = stem
  emit('expand', stem)
}

// the add-child commit: the plus journey ends with the card collapsed
// again, the same home the plus key expanded it from
function onTreeAddChild(payload) {
  const collapse = plusExpandedStem === payload.parent
  plusExpandedStem = null
  emit('add-child', { ...payload, onDone: collapse ? () => emit('collapse') : undefined })
}

// the title click is a click, not the tail of a placement drag; a click on
// the expanded title renames, a collapsed title shares the node's click flow
function onNodeTitleClick(n, event) {
  if (consumedByGesture(n.stem)) return
  // a double-click's second click is owned by onNodeDoubleClick
  if (event?.detail > 1) return
  if (expandedStem.value === n.stem) {
    // the title opens the rename input in place, current name selected
    rename.open(n.stem, n.name)
    return
  }
  onNodeClick(n, event)
}

// collapsing (or switching nodes) closes an open add-child or rename
// input; that the box is always the selected node's box is App's
// invariant — the selection and the box are one stem there
watch(expandedStem, (stem) => {
  addChild.cancel()
  rename.cancel()
  // a plus request the box never honoured — a failed expansion, or the
  // box opened elsewhere — is dropped with the box change; a collapse
  // ends the plus journey too
  if (plusExpandedStem && plusExpandedStem !== stem) plusExpandedStem = null
}, { immediate: true })

function submitAddRoot() {
  addRoot.submit((name) => emit('add-root', name))
}

let resizeObserver = null

const worldStyle = computed(() => ({
  transform: `translate(${camera.value.x}px, ${camera.value.y}px) scale(${camera.value.k})`,
}))
const edgesTransform = computed(
  () => `translate(${camera.value.x} ${camera.value.y}) scale(${camera.value.k})`,
)

// A collapsed card is as tall as its content, so the box grows with a hint
// and stays short without one. The browser lays the card out; the map only
// fixes its width, leaving the height to CSS (the open box keeps its size).
function nodeStyle(n) {
  const size = boxSize(n.stem, expandedStem.value)
  const style = {
    left: `${n.x ?? 0}px`,
    top: `${n.y ?? 0}px`,
    width: `${size.w}px`,
    minHeight: `${COLLAPSED_SIZE.h}px`,
  }
  if (n.stem === expandedStem.value) style.height = `${size.h}px`
  // proximity is painted by CSS: a transform scale, an inner canvas wash
  // and faded contents — never card opacity, which would let the map's
  // edges show through the card. The forces reserve the circles the
  // paint implies (scaleOf): the size a card is painted at is the size
  // the layout packs it at, and a selection change or a commit that
  // moves the scales re-settles at the new sizes. The fit and the
  // measured boxes keep their full-size inputs
  if (proximity.value) {
    const e = emphasisFor(proximity.value.get(n.stem) ?? Infinity, nearAmount.value)
    style['--near-scale'] = `${e.scale}`
    style['--near-content'] = `${e.opacity}`
    style['--near-wash'] = `${1 - e.opacity}`
  }
  return style
}

// a bubble sits on its node's position — the one spot the simulation,
// the collision circles and the edges all use — so every edge meets its
// ball. The ball's 30px are centred on that spot with a half-margin.
function bubbleStyle(n) {
  return {
    left: `${n.x ?? 0}px`,
    top: `${n.y ?? 0}px`,
  }
}

// the drag's classes are the same for bubbles and cards — which node is
// carried, and what the pointer capture says about the target under it.
// The dragged element carries the cursor (the capture retargets hover),
// so the valid/blocked states land on it, not only on the target.
function dragClasses(n) {
  const carried = draggingStem.value === n.stem
  return {
    dragging: carried,
    reparenting: carried && reparentActive.value,
    'reparent-ok':
      carried &&
      reparentActive.value &&
      reparentTargetStem.value !== null &&
      reparentTargetValid.value,
    'reparent-blocked':
      carried &&
      reparentActive.value &&
      reparentTargetStem.value !== null &&
      !reparentTargetValid.value,
    'reparent-target':
      reparentTargetStem.value === n.stem && reparentTargetValid.value,
    'reparent-invalid':
      reparentTargetStem.value === n.stem && !reparentTargetValid.value,
  }
}

// a ball is the node's stand-in: a click selects it, and the regime
// re-forms around it — the ball becomes its card. The same guard as a
// card's click: a drag's tail is not a selection.
function onBubbleClick(n) {
  if (consumedByGesture(n.stem)) return
  selectedStem.value = n.stem
}

// a link's endpoint is a stem until its force resolves it to the node
const endpointStem = (endpoint) => (typeof endpoint === 'object' ? endpoint.stem : endpoint)

// An edge recedes with its farther end: the focus cluster keeps its own
// links, and the lines leaving it fade away instead of holding the whole
// map together. An edge touching a hidden node hides with it; an edge
// between two revealed cards always paints, at the farther end's
// strength. Without a selection every edge is full strength.
function linkOpacity(l) {
  if (!proximity.value) return 1
  const a = endpointStem(l.source)
  const b = endpointStem(l.target)
  if (revealOfStem(a) === 'hidden' || revealOfStem(b) === 'hidden') return 0
  const far = Math.max(proximity.value.get(a) ?? Infinity, proximity.value.get(b) ?? Infinity)
  return emphasisFor(far, nearAmount.value).opacity
}

// Measured heights of the rendered cards — the fit must see what the
// content actually needs, not a guess. Hidden surfaces measure zero, so a
// zero is never trusted.
let measured = new Map()

function measureBoxes() {
  if (!surface.value) return
  const heights = new Map()
  for (const card of surface.value.querySelectorAll('.graph-node')) {
    if (card.offsetHeight > 0) heights.set(card.dataset.stem, card.offsetHeight)
  }
  if (heights.size) measured = heights
}

function boxes() {
  return simNodes.map((n) => {
    const size = boxSize(n.stem, expandedStem.value)
    return {
      x: n.x ?? 0,
      y: n.y ?? 0,
      w: size.w,
      h: measured.get(n.stem) ?? size.h,
    }
  })
}

// one card's measured box — the reveal's input (the fit takes all of them)
function boxFor(stem) {
  const n = simNodes.find((x) => x.stem === stem)
  if (!n) return null
  const size = boxSize(stem, expandedStem.value)
  return {
    x: (n.fx ?? n.x) || 0,
    y: (n.fy ?? n.y) || 0,
    w: size.w,
    h: measured.get(stem) ?? size.h,
  }
}

// The observer cannot see a display:none surface, so entering the view
// measures it explicitly; the observer covers window resizes after that.
function measure() {
  if (!surface.value) return
  const rect = surface.value.getBoundingClientRect()
  viewport.w = rect.width
  viewport.h = rect.height
}

// --- the pointer gestures ---
// restore saved placements while pin_dragged_nodes is on; saved map
// untouched otherwise
function applySavedPinnedPositions({ skipStem = null } = {}) {
  if (!props.pinDraggedNodes) return
  simulation.applyPinnedPositions(props.pinnedPositions ?? {}, { skipStem })
}

// a kept normal drop: remember this card's exact spot for this forest.
// A drop with pin_dragged_nodes off moves nothing lasting; re-parent
// drops never reach here; a cancelled drag saves nothing.
function onPinPosition(n) {
  if (!props.pinDraggedNodes) return
  emit('pin-position', { stem: n.stem, x: n.x ?? 0, y: n.y ?? 0 })
}

// The background pans, a card is placed by dragging it, and Ctrl/⌘ makes
// that a re-parent drag. The gesture machine — the click slop, the frozen
// layout, the edge pan, the two click latches — is useTreeDrag. The root
// drop band joins it: a release over the band re-parents the dragged card
// to the root level (parent null — the same move endpoint a root drop of
// the classic prose uses).
const rootBand = ref(null)
const {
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
  stop: stopGestures,
} = useTreeDrag({
  surface,
  camera,
  simNodes,
  getSim: simulation.getSim,
  pan,
  stopCameraGlide: stopGlide,
  isRenaming: (stem) => rename.isOpen(stem),
  isPinned: (node) => props.pinDraggedNodes || node.stem === expandedStem.value,
  reduceMotion,
  rootDropBand: () => rootBand.value,
  onReparent: (payload) => emit('reparent', payload),
  onPlace: onPinPosition,
  onBackgroundClick: (target) => {
    // a click's subject decides: a bubble is the node's stand-in — the
    // click selects it and the regime re-forms into its card; anywhere
    // else blurs the selection (the composable owns the click dispatch,
    // since the pointer capture retargets the click to the surface)
    const bubble = target?.closest?.('.tree-bubble')
    if (bubble) {
      selectedStem.value = bubble.dataset.stem
      return
    }
    selectedStem.value = null
    if (props.expanded) emit('collapse')
  },
})

// Expanding pins the open node — its box grew, so the neighbours make
// room instead of the card drifting off camera; collapsing releases it.
// Only a change of stem triggers this, never a payload refresh.
watch(expandedStem, (stem, previous) => {
  const leaving = previous && simNodes.find((n) => n.stem === previous)
  if (leaving) {
    // collapsing restores a saved pinned spot when pin_dragged_nodes is
    // on; otherwise the card rejoins the forces
    const pin = props.pinDraggedNodes ? props.pinnedPositions?.[leaving.stem] : null
    if (pin && Number.isFinite(pin.x) && Number.isFinite(pin.y)) {
      leaving.fx = pin.x
      leaving.fy = pin.y
    } else {
      leaving.fx = null
      leaving.fy = null
    }
  }
  const entering = stem && simNodes.find((n) => n.stem === stem)
  if (entering) {
    entering.fx = entering.x
    entering.fy = entering.y
  }
  simulation.boxResized()
  if (entering) {
    focusExpanded()
    if (plusExpandedStem === stem) {
      nextTick(() => addChild.open(stem))
    } else {
      nextTick(focusProse) // straight into editing
    }
  }
})

function focusProse() {
  surface.value?.querySelector('.node-editor')?.focus?.()
}

// the saved map and the preference drive what is restored: turning
// pin_dragged_nodes on re-pins matching cards, off releases them back to
// the forces (the disk map is neither read nor written here); a saved
// map arriving (app start, forest switch) re-applies while on; a kept
// drop's update re-applies what was just saved
watch(
  () => props.pinnedPositions,
  () => applySavedPinnedPositions(),
)
watch(
  () => props.pinDraggedNodes,
  (on, previous) => {
    if (on) applySavedPinnedPositions()
    else if (previous) simulation.releasePinnedPositions({ keepStem: expandedStem.value })
  },
)

// The view is hidden, not destroyed: pause the settle while classic is
// up and resume exactly where it left off, so returning is the same
// place, not a re-run (TREE-VIEW.md §2).
watch(
  () => props.visible,
  (visible) => {
    if (!visible) {
      simulation.hide()
      return
    }
    // flush: post — the surface has a box again, so measure it now
    measure()
    maybeFit()
    // a box left open earns the camera; otherwise the cached one stands
    if (props.expanded) focusExpanded()
    simulation.show()
  },
  { flush: 'post' },
)

// the root drop band: only during a ⌘-drag of a child — a root is already
// one. The gesture machine arms it from the pointer's position; a release
// over it re-parents the dragged card to the root level.
const draggedNode = computed(() => simNodes.find((n) => n.stem === draggingStem.value) ?? null)
const rootBandVisible = computed(() => reparentActive.value && !!draggedNode.value?.parent)

function onNodeClick(n, event) {
  // a drag ends in a click event, and the click that blurs an open rename
  // commits it — neither is a selection change
  if (consumedByGesture(n.stem)) return
  // the second click of a double-click is owned by onNodeDoubleClick
  if (event?.detail > 1) return

  const wasSelected = selectedStem.value === n.stem
  const expandedBefore = expandedStem.value
  selectedStem.value = n.stem
  if (!wasSelected) {
    // selecting another node first collapses any open box; no implicit expand
    if (expandedBefore && expandedBefore !== n.stem) emit('collapse')
    return
  }
  // click on an already-selected node toggles expansion
  if (expandedStem.value === n.stem) emit('collapse')
  else emit('expand', n.stem)
}

// double-click on any node selects + expands it; `.stop` keeps background fitView away
function onNodeDoubleClick(n, event) {
  event?.stopPropagation()
  if (consumedByGesture(n.stem)) return
  if (rename.isOpen(n.stem)) return
  // interactive controls inside a card keep their own gestures
  if (event?.target?.closest?.('button, .chip, .rename-input, .node-editor, .add-child-input')) return
  selectedStem.value = n.stem
  if (expandedStem.value !== n.stem) emit('expand', n.stem)
}

// --- the keyboard ---
// The walk, the star rotation, Enter/Escape/Space — and its own window
// listener, which ignores keys while the map is hidden.
const { onEditorKeydown, walkTo } = useTreeKeyboard({
  visible: () => props.visible,
  expanded: () => props.expanded,
  nodes: simNodes,
  selectedStem,
  expandedStem,
  starredStems,
  camera,
  viewport,
  revealStem,
  focusKin,
  kinFitted,
  fitView,
  onExpand: (stem) => emit('expand', stem),
  onCollapse: () => emit('collapse'),
  onRotate: (node) => onTreeRotate(node),
  onRotateBack: (node) => emit('rotate-back', node),
  onToggleHideArchived: () => emit('toggle-hide-archived'),
  onDelete: onTreeDelete,
  onAddChild: requestAddChild,
  onWalk: (moved) => {
    // a walk whose regime follows re-settles the layout around the new
    // selection, and the camera follows the converging fit instead of
    // waiting for the settle
    if (!moved || !followTarget()) return
    followKin()
  },
})

function onTreeRotate(n) {
  emit('rotate', n, {
    onArchived: ({ parent }) => {
      // hidden archived nodes disappear; keep focus on the parent
      if (props.hideArchived) selectedStem.value = parent ?? null
    },
  })
}

function onTreeDelete(n) {
  emit('del', {
    ...n,
    onDeleted: () => {
      selectedStem.value = n.parent ?? null
    },
  })
}

onMounted(() => {
  if (props.nodes.length) {
    if (simulation.build(props.nodes)) applySavedPinnedPositions()
  }
  resizeObserver = new ResizeObserver(() => {
    const firstLayout = !viewport.w || !viewport.h
    measure()
    maybeFit()
    // shown again with a box already open: bring it into view (a return
    // with nothing open keeps the cached camera)
    if (firstLayout && props.visible && props.expanded) focusExpanded()
  })
  resizeObserver.observe(surface.value)
})

onBeforeUnmount(() => {
  resizeObserver?.disconnect()
  stopGlide()
  stopGestures()
  simulation.stop()
})

// The map's session state is saved by App at a sync and when the tab goes
// away: the live camera is read here, and the saved one is adopted back.
// A map that never positioned itself (hidden behind classic, no fit yet)
// has no camera worth saving.
defineExpose({
  cameraState,
  restoreCamera: restore,
  walkTo,
})

watch(
  () => props.nodes,
  (payload) => {
    if (!payload.length && !simNodes.length) return
    const changed = simulation.build(payload, { animate: !reduceMotion && props.visible })
    // structure changed: restore saved spots — a card in hand keeps its
    // current drag; the rest re-pin to what was saved
    if (changed) applySavedPinnedPositions({ skipStem: draggingStem.value })
  },
)
</script>

<template>
  <div class="tree-view">
    <header class="tree-top">
      <BrandLine
        mode="tree"
        @switch="emit('toggle-mode')"
        @go-settings="emit('go-settings')"
        @go-info="emit('go-info')"
      >
        <template #title>
          <nav
            v-if="crumbNodes.length"
            class="crumbs"
            aria-label="the selected node's path"
            @mousedown.prevent
          >
            <template v-for="(c, i) in crumbNodes" :key="c.stem">
              <span v-if="i" class="sep">/</span>
              <button class="link" @click="walkTo(c.stem)">{{ c.name }}</button>
            </template>
          </nav>
        </template>
        <div v-if="addRoot.isOpen()" class="add-root">
          <input
            v-focus-on-open
            v-model="addRoot.name"
            class="add-root-input"
            placeholder="new root name"
            aria-label="new root name"
            @keydown.enter.stop.prevent="submitAddRoot"
            @keydown.esc.stop.prevent="addRoot.cancel"
            @keydown.stop
            @click.stop
          />
        </div>
        <button
          class="btn add-root-button"
          title="add a root node"
          @click.stop="addRoot.open(true)"
          @mousedown.prevent
        >+</button>
        <label
          class="near-control"
          :class="{ idle: !proximity }"
          :title="nearTitle"
          @pointerdown.prevent
        >
          <span class="near-label" aria-hidden="true">focus</span>
          <span class="near-slider">
            <input
              v-model.number="nearAmount"
              class="near-range"
              type="range"
              min="0"
              max="1"
              :step="EMPHASIS_STEP"
              aria-label="how strongly cards recede away from the selected node"
              @change="commitEmphasis"
              @pointerdown="onRangePointerdown"
              @pointermove="onRangePointermove"
              @pointerup="onRangePointerup"
            />
            <!-- one tick per reachable stop, so the notches say where the
                 slider can land; the thumb covers the one it is on -->
            <span class="near-ticks" aria-hidden="true">
              <i v-for="stop in nearStops" :key="stop"></i>
            </span>
          </span>
        </label>
        <!-- the classic status row's bulk actions, aimed at the selected
             card: shown only when that node actually has such children -->
        <span v-if="selectedNode && (selectedNode.n_done || selectedNode.n_archived)" class="node-bulk" @mousedown.prevent>
          <span v-if="selectedNode.n_done" class="bulk-wrap">
            <button
              class="archive-done"
              @click.stop="emit('archive-done', selectedNode.stem)"
            >archive done ({{ selectedNode.n_done }})</button>
            <BulkTitles :titles="selectedNode.done_names ?? []" />
          </span>
          <span v-if="selectedNode.n_archived" class="bulk-wrap">
            <button
              class="delete-archived"
              @click.stop="emit('delete-archived', selectedNode.stem)"
            >delete archived ({{ selectedNode.n_archived }})</button>
            <BulkTitles :titles="selectedNode.archived_names ?? []" />
          </span>
        </span>
      </BrandLine>
    </header>

    <div
      ref="surface"
      class="tree-surface"
      :class="{ panning, 'tex-paper': mapTexture === 'paper', 'tex-kraft': mapTexture === 'kraft' }"
      @pointerdown="onPointerDown"
      @pointermove="onPointerMove"
      @pointerup="onPointerUp"
      @pointercancel="onPointerCancel"
      @wheel="onWheel"
      @dblclick="fitView"
    >
      <svg class="tree-edges" aria-hidden="true">
        <g :transform="edgesTransform">
          <line
            v-for="(l, i) in links"
            :key="i"
            :x1="l.source.x ?? 0"
            :y1="l.source.y ?? 0"
            :x2="l.target.x ?? 0"
            :y2="l.target.y ?? 0"
            :stroke-opacity="linkOpacity(l)"
          />
        </g>
      </svg>

      <div class="tree-world" :style="worldStyle">
        <div
          v-for="n in bubbles"
          :key="n.stem"
          class="tree-bubble"
          :class="{
            ghost: n.ghost,
            root: !n.parent,
            pinned: n.pinned,
            ...dragClasses(n),
          }"
          :style="bubbleStyle(n)"
          :data-stem="n.stem"
          :title="n.name"
          @click.stop="onBubbleClick(n)"
        ><span v-if="!n.parent" class="bubble-title">{{ n.name }}</span></div>
        <GraphNode
          v-for="n in cardNodes"
          :key="n.stem"
          :node="n"
          :expanded="expanded"
          :rename="rename"
          :add-child="addChild"
          :style="nodeStyle(n)"
          :data-stem="n.stem"
          :class="{
            ghost: n.ghost,
            root: !n.parent,
            pinned: n.pinned,
            expanded: expandedStem === n.stem,
            selected: selectedStem === n.stem,
            ...dragClasses(n),
            'kin-parent': n.stem === parentStem,
            'kin-child': childStems.has(n.stem),
            'kin-sibling': siblingStems.has(n.stem),
            'kin-self': n.stem === kinStem,
          }"
          @select="onNodeClick(n, $event)"
          @expand="onNodeDoubleClick(n, $event)"
          @title-click="onNodeTitleClick(n, $event)"
          @editor-key="onEditorKeydown"
          @prose-input="emit('prose-input')"
          @prose-blur="emit('prose-blur')"
          @open-page="emit('open-page', $event)"
          @add-child="onTreeAddChild"
          @rename="emit('rename', $event)"
          @toggle-pin="emit('toggle-pin')"
          @del="onTreeDelete"
          @set-status="emit('set-status', $event)"
          @make-todo="emit('make-todo', $event)"
          @rotate="onTreeRotate"
          @rotate-back="emit('rotate-back', $event)"
        />
      </div>

      <div
        class="tree-controls"
        @pointerdown.stop
        @mousedown.prevent
        @pointerup.stop
        @dblclick.stop
      >
        <button
          class="btn"
          title="fit the selected node, parent, children and siblings — Space toggles kin with whole-forest fit"
          :disabled="!selectedStem"
          @click.stop="focusSelected"
        >◎</button>
        <button class="btn" title="fit the whole forest" @click.stop="fitView">⤢</button>
        <button class="btn" title="zoom in" @click.stop="zoomBy(1.25)">+</button>
        <button class="btn" title="zoom out" @click.stop="zoomBy(0.8)">−</button>
        <button class="btn" title="100 %, at the forest's centre" @click.stop="resetView">1:1</button>
      </div>

      <div
        v-if="rootBandVisible"
        ref="rootBand"
        class="root-drop-band"
        :class="{ armed: reparentRootArmed }"
      >
        release here to make “{{ draggedNode.name }}” a root
      </div>

      <p v-if="!simNodes.length" class="tree-empty">
        The forest is empty. Capture your first root on the classic home.
      </p>
    </div>
  </div>
</template>
