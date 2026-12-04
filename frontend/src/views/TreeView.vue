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
import { nextStarred } from '../graph/starred'
import {
  atFocus,
  centerOn,
  revealShift,
  usePanZoom,
  wheelFactor,
} from '../composables/usePanZoom'
import { useLineEditor } from '../composables/useLineEditor'
import { useTreeDrag } from '../composables/useTreeDrag'
import { ownsKeys } from '../composables/useKeyboard'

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
const { camera, pan: panCamera, zoomAtPoint: zoomCamera, fit, center, set: setCamera } = usePanZoom()

// Direct camera moves stop an in-flight glide, so a drag or wheel cannot
// fight the camera animation for the same frame.
function pan(dx, dy) {
  stopCameraGlide()
  panCamera(dx, dy)
}

function zoomAtPoint(point, factor) {
  stopCameraGlide()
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
// the map's three one-line editors: add a child on an expanded node, add a
// root in the header, rename the expanded node's title in place. One
// machine, and opening any of them closes the other two (they share one
// `editors` group, so the rule cannot be forgotten at a call site).
const addChildInput = ref(null)
const addRootInput = ref(null)
const renameInput = ref(null)
const editors = []
const addChild = useLineEditor(addChildInput, { siblings: () => editors })
const addRoot = useLineEditor(addRootInput, { siblings: () => editors })
const rename = useLineEditor(renameInput, { select: true, siblings: () => editors })
editors.push(addChild, addRoot, rename)

function submitRename(n) {
  // esc already cancelled: a blur fired by the input's removal must not save
  if (!rename.isOpen(n.stem)) return
  rename.submit((name) => {
    if (name !== n.name) emit('rename', { stem: n.stem, name })
  })
}

// clicking away commits the name like ⏎; an empty one simply closes
function blurRename(n) {
  if (!rename.name.trim()) {
    rename.cancel()
    return
  }
  submitRename(n)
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

// collapsing (or switching nodes) closes an open add-child or rename input;
// an expanded node is always the selected node
watch(expandedStem, (stem) => {
  if (stem) selectedStem.value = stem
  addChild.cancel()
  rename.cancel()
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
  addChild.submit((name) => emit('add-child', { parent: n.stem, name }))
}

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
      // the payload is exactly the fields the map draws: take it whole,
      // so NODE_FIELDS is the one list both this clone and sameForest read
      Object.assign(prev, n)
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

// --- the pointer gestures ---
// The background pans, a card is placed by dragging it, and Ctrl/⌘ makes
// that a re-parent drag. The gesture machine — the click slop, the frozen
// layout, the edge pan, the two click latches — is useTreeDrag.
const {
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
  stop: stopGestures,
} = useTreeDrag({
  surface,
  camera,
  simNodes,
  getSim: () => sim,
  pan,
  stopCameraGlide,
  isRenaming: (stem) => rename.isOpen(stem),
  isPinned: (node) => props.pinDraggedNodes || node.stem === expandedStem.value,
  reduceMotion,
  onReparent: (payload) => emit('reparent', payload),
  onPlace: emitRootPositions,
  onBackgroundClick: () => {
    selectedStem.value = null
    if (props.expanded) emit('collapse')
  },
})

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
  stopCameraGlide()
  fitted = true
  measureBoxes()
  fit(boxes(), viewport)
}

// reset: back to 100 %, centred on the forest — not the fit's zoom-out
function resetView() {
  stopCameraGlide()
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

// a direct camera move or a drag stops an in-flight glide, so the two
// cannot fight for the same frame
function stopCameraGlide() {
  cancelAnimationFrame(cameraRaf)
}

function animateCamera(target, ms = 260) {
  stopCameraGlide()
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

  if (key === 'Escape') {
    if (!props.expanded) return
    event.preventDefault()
    emit('collapse')
    return
  }

  // typing, or a card button, has the focus: arrows and Enter are not ours
  if (ownsKeys(event.target)) return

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
  stopCameraGlide()
  stopGestures()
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
        <div v-if="addRoot.isOpen()" class="add-root">
          <input
            ref="addRootInput"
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
              v-if="rename.isOpen(n.stem)"
              ref="renameInput"
              v-model="rename.name"
              class="rename-input"
              placeholder="node name"
              aria-label="rename node"
              @keydown.enter.stop.prevent="submitRename(n)"
              @keydown.esc.stop.prevent="rename.cancel"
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
                @click.stop="addChild.open(n.stem)"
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

          <div v-if="addChild.isOpen(n.stem)" class="add-child">
            <input
              ref="addChildInput"
              v-model="addChild.name"
              class="add-child-input"
              placeholder="new child name"
              aria-label="new child name"
              @keydown.enter.stop.prevent="submitAddChild(n)"
              @keydown.esc.stop.prevent="addChild.cancel"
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
