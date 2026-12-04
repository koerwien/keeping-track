<script setup>
// The tree view: the whole forest as force-laid-out nodes (TREE-VIEW.md).
// Pan and zoom the map, drag a card to place it, and click a node to open
// its prose in place — one at a time — with the status chip and the ↗ node
// page beside it.
import { computed, nextTick, onBeforeUnmount, onMounted, reactive, ref, watch } from 'vue'
import {
  forceCollide,
  forceLink,
  forceManyBody,
  forceSimulation,
  forceX,
  forceY,
} from 'd3-force'
import {
  COLLAPSED_SIZE,
  DEPTH_GAP,
  ancestry,
  boxSize,
  collisionRadius,
  linkDistance,
  mergePositions,
  sameForest,
} from '../graph/layout'
import { forceTreeRepel } from '../graph/forces'
import {
  DEFAULT_EMPHASIS,
  EMPHASIS_STEP,
  emphasisFor,
  graphDistances,
} from '../graph/proximity'
import { canReparent } from '../graph/reparent'
import { nextStarred } from '../graph/starred'
import {
  atFocus,
  centerOn,
  movedBeyond,
  revealShift,
  toWorld,
  usePanZoom,
  wheelFactor,
} from '../composables/usePanZoom'

const props = defineProps({
  nodes: { type: Array, default: () => [] },
  expanded: { type: Object, default: null },
  // the mode switch keeps this view mounted — hidden while classic is up,
  // so positions and camera survive the round trip (TREE-VIEW.md §2)
  visible: { type: Boolean, default: false },
  // off: a dropped card rejoins the forces; on: it stays where placed
  pinDraggedNodes: { type: Boolean, default: false },
  // per-forest saved root placements (settings.json); children re-settle
  rootPositions: { type: Object, default: () => ({}) },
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
  'add-child',
  'add-root',
  'rename',
  'reparent',
  'toggle-pin',
  'set-status',
  'make-todo',
  'del',
  'archive-done',
  'delete-archived',
  'root-positions',
  'emphasis',
])

const surface = ref(null)
const viewport = reactive({ w: 0, h: 0 })
const simNodes = reactive([])
const links = ref([])
// one expanded node at a time — the classic node's own payload, in a box
const expandedStem = computed(() => props.expanded?.stem ?? null)
// selection is separate from expansion: a click selects, a click on the
// selected node toggles expansion, and a double-click selects + expands
const selectedStem = ref(null)
// Tab's walk: the stars in the map's own payload order. The payload carries
// only a `pinned` flag, so this is the one order both directions share.
const pinnedStems = computed(() => simNodes.filter((n) => n.pinned).map((n) => n.stem))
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
// the stops the slider can land on — derived, so a different step gets the
// right number of ticks without a second number to keep in sync
const nearStops = Math.round(1 / EMPHASIS_STEP) + 1
// the selected card's payload entry — the focus slider, the kin wash and
// the header's bulk actions all read their subject from here
const selectedNode = computed(
  () => simNodes.find((n) => n.stem === selectedStem.value) ?? null,
)
// the selected node's tree-hop distances; null when nothing is selected.
// Kept apart from the slider so dragging it never re-walks the forest.
const proximity = computed(() =>
  selectedNode.value ? graphDistances(simNodes, selectedNode.value.stem) : null,
)
// immediate kin of the selected (or expanded) node: parent red, children
// green, siblings blue, so the relation reads without tracing the edges.
// Siblings share a parent; roots have none (they are separate trees).
const kinStem = computed(() => selectedStem.value ?? expandedStem.value)
const parentStem = computed(
  () => simNodes.find((n) => n.stem === kinStem.value)?.parent ?? null,
)
const childStems = computed(
  () => new Set(simNodes.filter((n) => n.parent === kinStem.value).map((n) => n.stem)),
)
const siblingStems = computed(() => {
  const current = simNodes.find((n) => n.stem === kinStem.value)
  if (!current || current.parent == null) return new Set()
  return new Set(
    simNodes
      .filter((n) => n.stem !== current.stem && n.parent === current.parent)
      .map((n) => n.stem),
  )
})
const panning = ref(false)

const { camera, pan: panCamera, zoomAtPoint: zoomCamera, fit, center, set: setCamera } = usePanZoom()

// Direct camera moves stop an in-flight glide, so a drag or wheel cannot
// fight the camera animation for the same frame.
function pan(dx, dy) {
  cancelAnimationFrame(cameraRaf)
  panCamera(dx, dy)
}

function zoomAtPoint(point, factor) {
  cancelAnimationFrame(cameraRaf)
  zoomCamera(point, factor)
}

const reduceMotion =
  typeof window !== 'undefined' &&
  window.matchMedia?.('(prefers-reduced-motion: reduce)').matches

// A firm depth band: parents settle above their children, while x stays
// free — the map keeps its force-directed feel but the hierarchy reads
// top-down. Too weak and children scatter above their parents.
const DEPTH_STRENGTH = 0.5

let sim = null
let fitted = false
let drag = null // the background pan
let nodeDrag = null // a card pulled across the map
let suppressNodeClick = false // a placement drag is not an open/collapse
let renameClickStem = null // the click that commits a rename is not a collapse
const draggingStem = ref(null)
// Ctrl/⌘ turns a placement drag into a re-parent drag; the target card,
// whether dropping on it would be a real, legal move, and a frozen layout
const reparentActive = ref(false)
const reparentTargetStem = ref(null)
const reparentTargetValid = ref(false)
// dragging near an edge pans the map, so a distant target is reachable
const EDGE_PAN_MARGIN = 56
const EDGE_PAN_SPEED = 14
let edgePanRaf = 0
// one-line "add a child" input on an expanded node; the rest is cancel
const addChildStem = ref(null)
const addChildName = ref('')
const addChildInput = ref(null)
// header "add a root" — same one-line flow, no parent
const addRootOpen = ref(false)
const addRootName = ref('')
const addRootInput = ref(null)
// the expanded node's title, clicked: the same one-line flow, in place
const renameStem = ref(null)
const renameName = ref('')
const renameInput = ref(null)

function openAddChild(stem) {
  cancelAddRoot()
  addChildStem.value = stem
  addChildName.value = ''
  nextTick(focusAddChild) // straight into typing
}

function focusAddChild() {
  const list = Array.isArray(addChildInput.value)
    ? addChildInput.value
    : [addChildInput.value]
  list.find(Boolean)?.focus?.()
}

function cancelAddChild() {
  addChildStem.value = null
  addChildName.value = ''
}

// the expanded title opens the rename input in place: focus, select the
// current name, ⏎ submits, esc cancels — the add-child input's flow
function openRename(n) {
  cancelAddChild()
  cancelAddRoot()
  renameStem.value = n.stem
  renameName.value = n.name
  nextTick(focusRename)
}

function focusRename() {
  const list = Array.isArray(renameInput.value)
    ? renameInput.value
    : [renameInput.value]
  const el = list.find(Boolean)
  el?.focus?.()
  el?.select?.()
}

function cancelRename() {
  renameStem.value = null
  renameName.value = ''
}

function submitRename(n) {
  // esc already cancelled: a blur fired by the input's removal must not save
  if (renameStem.value !== n.stem) return
  const name = renameName.value.trim()
  if (!name) return
  if (name !== n.name) emit('rename', { stem: n.stem, name })
  cancelRename()
}

// clicking away commits the name like ⏎; an empty one simply closes
function blurRename(n) {
  if (!renameName.value.trim()) {
    cancelRename()
    return
  }
  submitRename(n)
}

// the title click is a click, not the tail of a placement drag; a click on
// the expanded title renames, a collapsed title shares the node's click flow
function onNodeTitleClick(n, event) {
  if (suppressNodeClick) {
    suppressNodeClick = false
    return
  }
  if (renameClickStem === n.stem) {
    renameClickStem = null
    return
  }
  // a double-click's second click is owned by onNodeDoubleClick
  if (event?.detail > 1) return
  if (expandedStem.value === n.stem) {
    openRename(n)
    return
  }
  onNodeClick(n, event)
}

// collapsing (or switching nodes) closes an open add-child or rename input;
// an expanded node is always the selected node
watch(expandedStem, (stem) => {
  if (stem) selectedStem.value = stem
  cancelAddChild()
  cancelRename()
}, { immediate: true })

// a saved-roots update applies only to roots not currently in-session
watch(
  () => props.rootPositions,
  (positions) => {
    for (const n of simNodes) {
      if (n.parent) continue
      const saved = positions?.[n.stem]
      if (!saved || !Number.isFinite(saved.x) || !Number.isFinite(saved.y)) continue
      if (n.x === saved.x && n.y === saved.y) continue
      n.x = saved.x
      n.y = saved.y
      n.vx = 0
      n.vy = 0
    }
  },
)

function submitAddChild(n) {
  const name = addChildName.value.trim()
  if (!name) return
  emit('add-child', { parent: n.stem, name })
  cancelAddChild()
}

function openAddRoot() {
  cancelAddChild()
  addRootOpen.value = true
  addRootName.value = ''
  nextTick(() => addRootInput.value?.focus?.())
}

function cancelAddRoot() {
  addRootOpen.value = false
  addRootName.value = ''
}

function submitAddRoot() {
  const name = addRootName.value.trim()
  if (!name) return
  emit('add-root', name)
  cancelAddRoot()
}

let resizeObserver = null

const worldStyle = computed(() => ({
  transform: `translate(${camera.value.x}px, ${camera.value.y}px) scale(${camera.value.k})`,
}))
const edgesTransform = computed(
  () => `translate(${camera.value.x} ${camera.value.y}) scale(${camera.value.k})`,
)

// the size-dependent forces read the open box: d3 initializes collision
// radii and link distances once, so an expand/collapse must re-apply them.
// Width always dominates these circles (190 vs at most the expanded 340),
// so the collapsed card's content-driven height never moves them.
const collideRadius = (d) => collisionRadius(boxSize(d.stem, expandedStem.value)) + 10
const linkGap = (l) =>
  linkDistance(
    boxSize(l.source.stem, expandedStem.value),
    boxSize(l.target.stem, expandedStem.value),
  )

function applySizes() {
  if (!sim) return
  sim.force('collide').radius(collideRadius)
  sim.force('link').distance(linkGap)
}

// A stiff link keeps a dragged card's kin travelling with it; too weak
// and the edges stretch while the card slides away.
const LINK_STRENGTH = 0.9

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
  // edges show through the card. The layout still never changes, so the
  // simulation, the fit and the measured boxes stay exactly where they were
  if (proximity.value) {
    const e = emphasisFor(proximity.value.get(n.stem) ?? Infinity, nearAmount.value)
    style['--near-scale'] = `${e.scale}`
    style['--near-content'] = `${e.opacity}`
    style['--near-wash'] = `${1 - e.opacity}`
  }
  return style
}

// An edge recedes with its farther end: the focus cluster keeps its own
// links, and the lines leaving it fade away instead of holding the whole
// map together. Without a selection every edge is full strength.
function linkOpacity(l) {
  if (!proximity.value) return 1
  const a = proximity.value.get(l.source.stem) ?? Infinity
  const b = proximity.value.get(l.target.stem) ?? Infinity
  return emphasisFor(Math.max(a, b), nearAmount.value).opacity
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

// The observer cannot see a display:none surface, so entering the view
// measures it explicitly; the observer covers window resizes after that.
function measure() {
  if (!surface.value) return
  const rect = surface.value.getBoundingClientRect()
  viewport.w = rect.width
  viewport.h = rect.height
}

function maybeFit() {
  if (fitted || !simNodes.length || !viewport.w || !viewport.h) return
  measureBoxes()
  fitted = true
  fit(boxes(), viewport)
}

// Rebuild the simulation for a payload: known stems keep their spots, a
// newcomer spawns beside its parent, and the map nudges rather than
// reshuffles. The first build ticks out the settle before paint; later
// payloads reheat gently. An unchanged payload earns no rebuild at all.
function build(payload, { animate = false } = {}) {
  if (sameForest(payload, simNodes)) return
  const first = !simNodes.length
  const known = new Map(simNodes.map((n) => [n.stem, n]))
  const seeded = mergePositions(known, payload)
  const { depth, root } = ancestry(payload)
  const savedRoots = props.rootPositions ?? {}
  const next = payload.map((n) => {
    const prev = known.get(n.stem)
    if (prev) {
      Object.assign(prev, {
        name: n.name,
        parent: n.parent,
        status: n.status,
        ghost: n.ghost,
        hint: n.hint,
        n_children: n.n_children,
        n_done: n.n_done,
        n_archived: n.n_archived,
        pinned: n.pinned,
      })
      return prev
    }
    const seed = seeded.get(n.stem)
    const saved = !n.parent && !known.has(n.stem) ? savedRoots[n.stem] : null
    const x = !n.parent && Number.isFinite(saved?.x) ? saved.x : seed.x
    const y = !n.parent && Number.isFinite(saved?.y) ? saved.y : seed.y
    return reactive({ ...n, x, y, vx: 0, vy: 0 })
  })
  simNodes.splice(0, simNodes.length, ...next)
  links.value = payload
    .filter((n) => n.parent)
    .map((n) => ({ source: n.parent, target: n.stem }))

  sim?.stop()
  sim = null
  if (!simNodes.length) {
    emitRootPositions() // prune deleted roots
    return
  }

  sim = forceSimulation(simNodes)
    .force(
      'link',
      forceLink(links.value).id((d) => d.stem).distance(linkGap).strength(LINK_STRENGTH),
    )
    .force('charge', forceManyBody().strength(-620).distanceMax(1100))
    .force(
      'collide',
      forceCollide().radius(collideRadius).strength(1),
    )
    .force('x', forceX(0).strength(0.035))
    .force('y', forceY((d) => depth.get(d.stem) * DEPTH_GAP).strength(DEPTH_STRENGTH))
    // nodes of different trees push apart; a tree's own shape still comes
    // from link, charge and collision
    .force('trees', forceTreeRepel(root))
    .on('end', emitRootPositions)
    .stop()

  if (animate && !first) {
    sim.alpha(0.4).restart()
  } else {
    // the first build ticks the settle out before paint; a hidden view
    // settles the same way, so nothing animates behind classic. Run
    // until the sim's own end, so a later resume finds it done.
    for (let i = 0; i < 400 && sim.alpha() > sim.alphaMin(); i++) sim.tick()
    // fit only once the cards are in the DOM: their content-sized heights
    // are the fit's input, and the first paint is where they exist
    nextTick(() => {
      measureBoxes()
      maybeFit()
    })
    emitRootPositions()
  }
}

// persist only roots; children re-seed and re-settle next time
function emitRootPositions() {
  const positions = {}
  for (const n of simNodes) {
    if (n.parent || !Number.isFinite(n.x) || !Number.isFinite(n.y)) continue
    positions[n.stem] = { x: n.x, y: n.y }
  }
  emit('root-positions', positions)
}

// --- pan & zoom: the background pans, a card drags itself ---
// A plain card drag only places it: no file write, and no open/collapse.
// With Ctrl/⌘ held it becomes a re-parent drag: release over a valid
// target and the node moves under it. A press that never passes the click
// slop is still a click.

function beginNodeDrag(event, card) {
  const node = simNodes.find((n) => n.stem === card.dataset.stem)
  if (!node) return
  suppressNodeClick = false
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
  if (!sim) return
  sim.alpha(0.3).alphaTarget(0.3).restart()
}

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
    cancelAnimationFrame(cameraRaf) // the camera must not glide under the finger
    sim?.alphaTarget(0.3).restart()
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

  nodeDrag = null
  draggingStem.value = null
  suppressNodeClick = moved // the click that follows is the tail of the drag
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
    emit('reparent', { stem: node.stem, parent: target.stem })
    return
  }

  // an open box stays pinned regardless, so the camera still finds it;
  // otherwise the preference decides whether the drop keeps its exact
  // spot or the forces reclaim the card
  if (props.pinDraggedNodes || node.stem === expandedStem.value) {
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
  emitRootPositions() // roots may have moved during/after the drag
}

function onPointerDown(event) {
  if (event.button !== 0) return
  renameClickStem = null // every interaction starts a fresh suppression check
  const card = event.target.closest?.('.graph-node')
  if (card) {
    // a click on the card while its title input is open commits the rename;
    // the click that follows must not also collapse the box
    if (renameStem.value === card.dataset.stem) {
      renameClickStem = card.dataset.stem
    }
    // the editor, the chip and ↗ keep their own gestures; anywhere else
    // on the card starts a drag candidate that is still a click
    if (!event.target.closest?.('.node-editor, .chip, button, .rename-input')) {
      beginNodeDrag(event, card)
    }
    return
  }
  drag = {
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
  if (!drag || event.pointerId !== drag.id) return
  const now = { x: event.clientX, y: event.clientY }
  if (!drag.moved && movedBeyond(drag.start, now)) drag.moved = true
  if (drag.moved) pan(now.x - drag.last.x, now.y - drag.last.y)
  drag.last = now
}

function onPointerUp(event) {
  if (nodeDrag && event.pointerId === nodeDrag.id) {
    endNodeDrag(event)
    return
  }
  if (!drag || event.pointerId !== drag.id) return
  const wasClick = !drag.moved
  drag = null
  panning.value = false
  if (!wasClick) return
  // a non-drag background click blurs selection; collapse any open box
  selectedStem.value = null
  if (props.expanded) emit('collapse')
}

function onPointerCancel(event) {
  if (nodeDrag && event.pointerId === nodeDrag.id) {
    endNodeDrag(event, true)
    return
  }
  if (!drag || event.pointerId !== drag.id) return
  drag = null
  panning.value = false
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
  cancelAnimationFrame(cameraRaf)
  fitted = true
  measureBoxes()
  fit(boxes(), viewport)
}

// reset: back to 100 %, centred on the forest — not the fit's zoom-out
function resetView() {
  cancelAnimationFrame(cameraRaf)
  measureBoxes()
  const all = boxes()
  if (!all.length) return
  const minX = Math.min(...all.map((b) => b.x - b.w / 2))
  const maxX = Math.max(...all.map((b) => b.x + b.w / 2))
  const minY = Math.min(...all.map((b) => b.y - b.h / 2))
  const maxY = Math.max(...all.map((b) => b.y + b.h / 2))
  center({ x: (minX + maxX) / 2, y: (minY + maxY) / 2 }, viewport, 1)
}

// The open box arrives with its own camera move: centre it at 100 %, so
// the prose is readable whatever the overview zoom was.
let cameraRaf = null

function animateCamera(target, ms = 260) {
  cancelAnimationFrame(cameraRaf)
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
    if (t < 1) cameraRaf = requestAnimationFrame(step)
  }
  cameraRaf = requestAnimationFrame(step)
}

// centre a node at 100 %
function focusStem(node) {
  animateCamera(centerOn({ x: node.fx ?? node.x, y: node.fy ?? node.y }, viewport, 1))
}

// centre the open box at 100 % — also on return from classic, where the
// box was already open and the expansion watcher did not re-fire
function focusExpanded() {
  const stem = expandedStem.value
  const n = stem && simNodes.find((x) => x.stem === stem)
  if (!n || !viewport.w) return
  if (n.fx == null) n.fx = n.x
  if (n.fy == null) n.fy = n.y
  focusStem(n)
}

// the lower-right control and Space's first stroke: centre the selected
// node at 100 %. Returns whether there was one to centre.
function focusSelected() {
  const stem = selectedStem.value
  const n = stem && simNodes.find((x) => x.stem === stem)
  if (!n || !viewport.w) return false
  focusStem(n)
  return true
}

// Keyboard navigation can land on a card the camera left off screen:
// slide the map just far enough to show it, with the zoom untouched. A
// card already in view asks for no move, so stepping around the visible
// cluster never makes the map swim; the reveal is a smooth glide, and a
// reduced-motion user gets the jump instead.
function revealStem(stem) {
  const n = stem && simNodes.find((x) => x.stem === stem)
  if (!n || !viewport.w) return
  measureBoxes()
  const size = boxSize(n.stem, expandedStem.value)
  const box = {
    x: (n.fx ?? n.x) || 0,
    y: (n.fy ?? n.y) || 0,
    w: size.w,
    h: measured.get(n.stem) ?? size.h,
  }
  const shift = revealShift(camera.value, box, viewport)
  if (!shift) return
  animateCamera({
    x: camera.value.x + shift.dx,
    y: camera.value.y + shift.dy,
    k: camera.value.k,
  })
}

// Expanding pins the open node — its box grew, so the neighbours make
// room instead of the card drifting off camera; collapsing releases it.
// Only a change of stem triggers this, never a payload refresh.
watch(expandedStem, (stem, previous) => {
  const leaving = previous && simNodes.find((n) => n.stem === previous)
  if (leaving) {
    leaving.fx = null
    leaving.fy = null
  }
  const entering = stem && simNodes.find((n) => n.stem === stem)
  if (entering) {
    entering.fx = entering.x
    entering.fy = entering.y
  }
  applySizes()
  if (sim) {
    if (reduceMotion || !props.visible) {
      // no frames to animate in, and none needed: settle on the spot
      for (let i = 0; i < 120; i++) sim.tick()
    } else {
      sim.alpha(0.35).restart()
    }
  }
  if (entering) {
    focusExpanded()
    nextTick(focusProse) // straight into editing
  }
})

function focusProse() {
  surface.value?.querySelector('.node-editor')?.focus?.()
}

// The view is hidden, not destroyed: pause the settle while classic is
// up and resume exactly where it left off, so returning is the same
// place, not a re-run (TREE-VIEW.md §2).
watch(
  () => props.visible,
  (visible) => {
    if (!visible) {
      sim?.stop()
      emitRootPositions() // capture the layout before leaving tree view
      return
    }
    // flush: post — the surface has a box again, so measure it now
    measure()
    maybeFit()
    // a box left open earns the camera; otherwise the cached one stands
    if (props.expanded) focusExpanded()
    // resume only a settle that was cut short by leaving, never a finished one
    if (sim && sim.alpha() > sim.alphaMin()) sim.restart()
  },
  { flush: 'post' },
)

function onNodeClick(n, event) {
  // a drag also ends in a click event; placing a card must not select/open it
  if (suppressNodeClick) {
    suppressNodeClick = false
    return
  }
  // the click that blurs an open rename commits it; it is not a selection change
  if (renameClickStem === n.stem) {
    renameClickStem = null
    return
  }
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
  if (suppressNodeClick) {
    suppressNodeClick = false
    return
  }
  if (renameClickStem === n.stem) {
    renameClickStem = null
    return
  }
  if (renameStem.value === n.stem) return
  // interactive controls inside a card keep their own gestures
  if (event?.target?.closest?.('button, .chip, .rename-input, .node-editor, .add-child-input')) return
  selectedStem.value = n.stem
  if (expandedStem.value !== n.stem) emit('expand', n.stem)
}

// Keyboard navigation reuses selection: arrows move `selectedStem` in
// forest order (parent / first child / cyclic siblings), Enter opens,
// Escape closes, Tab / Shift+Tab rotate through the starred notes, and
// Space fits the forest unless the selected node is already focused.
// Keystrokes inside editable controls are left alone, except Escape still
// collapses and the prose editor hands Tab to the star walk; Ctrl/⌘/Alt
// combos are not hijacked.
const KEYBOARD_ARROWS = new Set(['ArrowUp', 'ArrowDown', 'ArrowLeft', 'ArrowRight'])

function currentKeyboardStem() {
  return selectedStem.value ?? expandedStem.value ?? simNodes[0]?.stem ?? null
}

function keyboardTargetFor(currentStem, key) {
  const current = simNodes.find((n) => n.stem === currentStem)
  if (!current) return currentStem
  if (key === 'ArrowUp') return current.parent ?? currentStem
  if (key === 'ArrowDown') return simNodes.find((n) => n.parent === currentStem)?.stem ?? currentStem
  if (key === 'ArrowLeft' || key === 'ArrowRight') {
    const siblings = simNodes.filter((n) => n.parent === current.parent)
    if (siblings.length < 2) return currentStem
    const index = siblings.findIndex((n) => n.stem === currentStem)
    if (index === -1) return currentStem
    const delta = key === 'ArrowLeft' ? -1 : 1
    return siblings[(index + delta + siblings.length) % siblings.length].stem
  }
  return currentStem
}

function moveKeyboardSelection(target) {
  if (!target) return
  // match clicks: moving selection collapses any open box
  if (expandedStem.value && expandedStem.value !== target) emit('collapse')
  selectedStem.value = target
  // a target the camera left behind is glided into view; one already on
  // screen leaves the map exactly where it is
  revealStem(target)
}

// Tab's star jump: rotate to the next/previous pinned note, always landing
// collapsed. Returns whether a star was there to land on. The prose editor
// handles Tab through this too, since expanding a note focuses its textarea.
function rotateStar(direction) {
  const target = nextStarred(pinnedStems.value, selectedStem.value, direction)
  if (!target) return false
  // moveKeyboardSelection keeps an open box when it is the target itself;
  // Tab closes it anyway, so the star it lands on is always collapsed
  if (expandedStem.value === target) emit('collapse')
  moveKeyboardSelection(target)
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

// Escape closes the open box (the map has no ↑ to fall back to); a
// collapse flushes the prose, so typing gets no free pass. The handler
// listens on the window, so it must ignore keys while the map is hidden
// — the node page's own Escape belongs to the node page.
function onKey(event) {
  if (!props.visible) return
  if (event.ctrlKey || event.metaKey || event.altKey || event.isComposing) return
  const key = event.key
  const editable = event.target?.closest?.('input, textarea, select, button, [contenteditable]')

  if (key === 'Escape') {
    if (!props.expanded) return
    event.preventDefault()
    emit('collapse')
    return
  }

  // don't steal arrows/Enter from prose, rename, add-child or other inputs
  if (editable) return

  if (key === 'Enter') {
    const stem = currentKeyboardStem()
    if (!stem) return
    event.preventDefault()
    selectedStem.value = stem
    if (expandedStem.value !== stem) emit('expand', stem)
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

  // Space reads the camera first: if the selected node already sits
  // centred at 1:1 (within a couple of pixels and a hair of zoom), it
  // fits the whole forest; otherwise it centres the node. With no
  // selection there is no focus to make, so it just fits every time.
  // Holding Space must not flicker between the two views, so a repeat
  // is swallowed.
  if (key === ' ') {
    event.preventDefault()
    if (event.repeat) return
    const stem = selectedStem.value
    const node = stem && simNodes.find((n) => n.stem === stem)
    if (node && !atFocus(camera.value, { x: node.fx ?? node.x, y: node.fy ?? node.y }, viewport)) {
      focusStem(node)
      return
    }
    fitView()
    return
  }

  if (!KEYBOARD_ARROWS.has(key)) return
  event.preventDefault()
  const currentStem = currentKeyboardStem()
  if (!currentStem) {
    if (simNodes[0]) moveKeyboardSelection(simNodes[0].stem)
    return
  }
  moveKeyboardSelection(keyboardTargetFor(currentStem, key))
}

onMounted(() => {
  if (props.nodes.length) build(props.nodes)
  resizeObserver = new ResizeObserver(() => {
    const firstLayout = !viewport.w || !viewport.h
    measure()
    maybeFit()
    // shown again with a box already open: bring it into view (a return
    // with nothing open keeps the cached camera)
    if (firstLayout && props.visible && props.expanded) focusExpanded()
  })
  resizeObserver.observe(surface.value)
  window.addEventListener('keydown', onKey)
})

onBeforeUnmount(() => {
  emitRootPositions()
  resizeObserver?.disconnect()
  window.removeEventListener('keydown', onKey)
  cancelAnimationFrame(cameraRaf)
  stopEdgePan()
  sim?.stop()
})

watch(
  () => props.nodes,
  (payload) => {
    if (!payload.length && !simNodes.length) return
    build(payload, { animate: !reduceMotion && props.visible })
  },
)
</script>

<template>
  <div class="tree-view">
    <header class="tree-top">
      <span class="brand">keeping-track</span>
      <div class="home-actions">
        <div v-if="addRootOpen" class="add-root">
          <input
            ref="addRootInput"
            v-model="addRootName"
            class="add-root-input"
            placeholder="new root name"
            aria-label="new root name"
            @keydown.enter.stop.prevent="submitAddRoot"
            @keydown.esc.stop.prevent="cancelAddRoot"
            @keydown.stop
            @click.stop
          />
        </div>
        <button
          class="btn add-root-button"
          title="add a root node"
          @click.stop="openAddRoot"
        >+</button>
        <label
          class="near-control"
          :class="{ idle: !proximity }"
          :title="proximity
            ? 'how strongly cards recede away from the selected node'
            : 'select a node to highlight its neighbourhood'"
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
        <span v-if="selectedNode && (selectedNode.n_done || selectedNode.n_archived)" class="node-bulk">
          <button
            v-if="selectedNode.n_done"
            class="archive-done"
            :title="`archive the done children of “${selectedNode.name}” — direct children only, no cascade down the tree`"
            @click.stop="emit('archive-done', selectedNode.stem)"
          >archive done ({{ selectedNode.n_done }})</button>
          <button
            v-if="selectedNode.n_archived"
            class="delete-archived"
            :title="`delete the archived children of “${selectedNode.name}” — each one's whole subtree goes with it`"
            @click.stop="emit('delete-archived', selectedNode.stem)"
          >delete archived ({{ selectedNode.n_archived }})</button>
        </span>
        <div class="segmented mode-switch" role="group" aria-label="home display mode">
          <button class="seg" title="the roots as cards" @click="emit('toggle-mode')">classic</button>
          <button class="seg active" aria-pressed="true" title="the forest as a map">tree</button>
        </div>
        <button class="btn gear" title="settings — the nodes folder lives here" @click="emit('go-settings')">⚙</button>
      </div>
    </header>

    <div
      ref="surface"
      class="tree-surface"
      :class="{ panning }"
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
          v-for="n in simNodes"
          :key="n.stem"
          class="graph-node"
          :class="{
            ghost: n.ghost,
            root: !n.parent,
            pinned: n.pinned,
            expanded: expandedStem === n.stem,
            selected: selectedStem === n.stem,
            dragging: draggingStem === n.stem,
            reparenting: draggingStem === n.stem && reparentActive,
            'reparent-blocked':
              draggingStem === n.stem &&
              reparentActive &&
              reparentTargetStem !== null &&
              !reparentTargetValid,
            'reparent-target': reparentTargetStem === n.stem && reparentTargetValid,
            'reparent-invalid': reparentTargetStem === n.stem && !reparentTargetValid,
            'kin-parent': n.stem === parentStem,
            'kin-child': childStems.has(n.stem),
            'kin-sibling': siblingStems.has(n.stem),
            'kin-self': n.stem === kinStem,
          }"
          :style="nodeStyle(n)"
          :data-stem="n.stem"
          @click.stop="onNodeClick(n, $event)"
          @dblclick.stop="onNodeDoubleClick(n, $event)"
        >
          <div class="node-head">
            <input
              v-if="renameStem === n.stem"
              ref="renameInput"
              v-model="renameName"
              class="rename-input"
              placeholder="node name"
              aria-label="rename node"
              @keydown.enter.stop.prevent="submitRename(n)"
              @keydown.esc.stop.prevent="cancelRename"
              @keydown.stop
              @blur="blurRename(n)"
              @click.stop
              @pointerdown.stop
              @dblclick.stop
            />
            <span
              v-else
              class="node-name"
              :class="{ renameable: expandedStem === n.stem }"
              :title="n.name"
              @click.stop="onNodeTitleClick(n, $event)"
            >{{ n.name }}</span>
            <span class="node-actions">
              <button
                v-if="expandedStem === n.stem"
                class="node-open"
                title="open the node page — merge, rename, delete archived"
                @click.stop="emit('open-page', n.stem)"
              >↗</button>
              <button
                v-if="expandedStem === n.stem"
                class="node-add"
                title="add a child node"
                @click.stop="openAddChild(n.stem)"
              >+</button>
              <button
                v-if="expandedStem === n.stem && !n.status"
                class="node-todo"
                title="make this note a todo"
                @click.stop="emit('set-status', 'todo')"
              >todo</button>
              <button
                v-if="expandedStem === n.stem"
                class="node-pin-toggle"
                :title="n.pinned ? 'unpin this note' : 'pin this note for quick access'"
                @click.stop="emit('toggle-pin')"
              >{{ n.pinned ? '★' : '☆' }}</button>
              <button
                v-if="expandedStem === n.stem"
                class="node-del"
                :title="n.parent ? 'delete this subnode — its whole subtree is removed' : 'delete this root — its whole subtree is removed'"
                @click.stop="emit('del', n)"
              >✕</button>
            </span>
          </div>

          <div v-if="addChildStem === n.stem" class="add-child">
            <input
              ref="addChildInput"
              v-model="addChildName"
              class="add-child-input"
              placeholder="new child name"
              aria-label="new child name"
              @keydown.enter.stop.prevent="submitAddChild(n)"
              @keydown.esc.stop.prevent="cancelAddChild"
              @keydown.stop
              @click.stop
              @pointerdown.stop
            />
            <span class="add-child-hint">⏎ add · esc cancel</span>
          </div>

          <textarea
            v-if="expandedStem === n.stem && expanded"
            v-model="expanded.prose"
            class="node-editor"
            placeholder="Free prose. Lines starting with “- ” declare subnodes."
            @input="emit('prose-input')"
            @blur="emit('prose-blur')"
            @click.stop
            @pointerdown.stop
            @wheel.stop
            @keydown="onEditorKeydown"
          ></textarea>

          <div
            v-if="n.hint && expandedStem !== n.stem"
            class="card-hint"
            :title="n.hint"
          >{{ n.hint }}</div>

          <button
            v-if="n.ghost"
            class="chip unwritten"
            :title="`make “${n.name}” a todo — the note becomes real here, nothing opens`"
            :aria-label="`make “${n.name}” a todo`"
            @click.stop="emit('make-todo', n)"
          >unwritten</button>
          <span
            v-else-if="n.status"
            class="chip"
            :class="n.status"
            title="click to rotate the status — right-click to step back"
            @click.stop="emit('rotate', n)"
            @contextmenu.prevent.stop="emit('rotate-back', n)"
          >{{ n.status }}</span>
          <span
            v-if="n.pinned && expandedStem !== n.stem"
            class="node-pin"
            role="img"
            aria-label="pinned"
          >★</span>
        </div>
      </div>

      <div
        class="tree-controls"
        @pointerdown.stop
        @pointerup.stop
        @dblclick.stop
      >
        <button
          class="btn"
          title="focus the selected node at 100 % — Space toggles this with the whole-forest fit"
          :disabled="!selectedStem"
          @click.stop="focusSelected"
        >◎</button>
        <button class="btn" title="fit the whole forest" @click.stop="fitView">⤢</button>
        <button class="btn" title="zoom in" @click.stop="zoomBy(1.25)">+</button>
        <button class="btn" title="zoom out" @click.stop="zoomBy(0.8)">−</button>
        <button class="btn" title="100 %, at the forest's centre" @click.stop="resetView">1:1</button>
      </div>

      <p v-if="!simNodes.length" class="tree-empty">
        The forest is empty. Capture your first root on the classic home.
      </p>
    </div>
  </div>
</template>
