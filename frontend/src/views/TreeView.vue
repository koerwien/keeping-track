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
} from '../graph/proximity'
import { useLineEditor } from '../composables/useLineEditor'
import GraphNode from '../components/GraphNode.vue'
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
  // off: a dropped card rejoins the forces; on: it stays where placed
  pinDraggedNodes: { type: Boolean, default: false },
  // per-forest saved root placements (settings.json); children re-settle
  rootPositions: { type: Object, default: () => ({}) },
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
  'toggle-hide-archived',
  'root-positions',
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

// click-focus-less range: preventing mousedown would also cancel native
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
function onRangeMousedown(event) {
  setRangeFromPointer(event)
}
function onRangeMousemove(event) {
  if (event.buttons & 1) setRangeFromPointer(event)
}
function onRangeMouseup(event) {
  setRangeFromPointer(event)
  commitEmphasis()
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
const reduceMotion =
  typeof window !== 'undefined' &&
  window.matchMedia?.('(prefers-reduced-motion: reduce)').matches

// --- the camera ---
// Where the map looks and every deliberate move: the wheel, the buttons, the
// fit, the focus glides, the reveal. Its boxes are the cards the view measures.
const {
  camera,
  pan,
  zoomAtPoint,
  stopGlide,
  onWheel,
  zoomBy,
  fitView,
  resetView,
  focusStem,
  focusExpanded,
  focusKin,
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
  kinStems: () => kinStems.value,
  reduceMotion,
  measureBoxes,
  boxes,
  boxFor,
})

// --- the force layout ---
// One simulation over the view's nodes and links: the first settle, a gentle
// reheat on later payloads, the sizes an open box changes, and the pause a
// hidden view needs. useTreeSimulation owns it; the view keeps the data.
const simulation = useTreeSimulation({
  nodes: simNodes,
  links,
  expandedStem,
  rootPositions: () => props.rootPositions,
  reduceMotion,
  visible: () => props.visible,
  onSettled: emitRootPositions,
  onFirstLayout: () => {
    measureBoxes()
    maybeFit()
  },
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
  getSim: simulation.getSim,
  pan,
  stopCameraGlide: stopGlide,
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
  simulation.boxResized()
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
      simulation.hide()
      emitRootPositions() // capture the layout before leaving tree view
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
const { onEditorKeydown } = useTreeKeyboard({
  visible: () => props.visible,
  expanded: () => props.expanded,
  nodes: simNodes,
  selectedStem,
  expandedStem,
  pinnedStems,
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
  if (props.nodes.length) simulation.build(props.nodes)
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
  emitRootPositions()
  resizeObserver?.disconnect()
  stopGlide()
  stopGestures()
  simulation.stop()
})

watch(
  () => props.nodes,
  (payload) => {
    if (!payload.length && !simNodes.length) return
    simulation.build(payload, { animate: !reduceMotion && props.visible })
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
              @mousedown.prevent="onRangeMousedown"
              @mousemove="onRangeMousemove"
              @mouseup="onRangeMouseup"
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
        <div class="segmented mode-switch" role="group" aria-label="home display mode" @mousedown.prevent>
          <button class="seg" title="the roots as cards" @click="emit('toggle-mode')">classic</button>
          <button class="seg active" aria-pressed="true" title="the forest as a map">tree</button>
        </div>
        <button class="btn gear" title="settings — the nodes folder lives here" @click="emit('go-settings')" @mousedown.prevent>⚙</button>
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
        <GraphNode
          v-for="n in simNodes"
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
          @select="onNodeClick(n, $event)"
          @expand="onNodeDoubleClick(n, $event)"
          @title-click="onNodeTitleClick(n, $event)"
          @editor-key="onEditorKeydown"
          @prose-input="emit('prose-input')"
          @prose-blur="emit('prose-blur')"
          @open-page="emit('open-page', $event)"
          @add-child="emit('add-child', $event)"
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

      <p v-if="!simNodes.length" class="tree-empty">
        The forest is empty. Capture your first root on the classic home.
      </p>
    </div>
  </div>
</template>
