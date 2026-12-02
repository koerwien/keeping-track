<script setup>
// The tree view: the whole forest as force-laid-out nodes (TREE-VIEW.md).
// Read-only in this step — pan, zoom, and the status chips; expanding a
// node's prose in place lands next.
import { computed, onBeforeUnmount, onMounted, reactive, ref, watch } from 'vue'
import {
  forceCollide,
  forceLink,
  forceManyBody,
  forceSimulation,
  forceX,
  forceY,
} from 'd3-force'
import { boxSize, collisionRadius, linkDistance, mergePositions } from '../graph/layout'
import { movedBeyond, usePanZoom, wheelFactor } from '../composables/usePanZoom'

const props = defineProps({
  nodes: { type: Array, default: () => [] },
})
const emit = defineEmits(['rotate', 'tap', 'toggle-mode', 'go-settings'])

const surface = ref(null)
const viewport = reactive({ w: 0, h: 0 })
const simNodes = reactive([])
const links = ref([])
const expandedStem = ref(null) // one expanded node at a time — the editor lands next
const panning = ref(false)

const { camera, pan, zoomAtPoint, fit, center } = usePanZoom()

const reduceMotion =
  typeof window !== 'undefined' &&
  window.matchMedia?.('(prefers-reduced-motion: reduce)').matches

let sim = null
let fitted = false
let drag = null
let resizeObserver = null

const worldStyle = computed(() => ({
  transform: `translate(${camera.value.x}px, ${camera.value.y}px) scale(${camera.value.k})`,
}))
const edgesTransform = computed(
  () => `translate(${camera.value.x} ${camera.value.y}) scale(${camera.value.k})`,
)

function nodeStyle(n) {
  const size = boxSize(n.stem, expandedStem.value)
  return {
    left: `${n.x ?? 0}px`,
    top: `${n.y ?? 0}px`,
    width: `${size.w}px`,
    height: `${size.h}px`,
  }
}

function boxes() {
  return simNodes.map((n) => {
    const size = boxSize(n.stem, expandedStem.value)
    return { x: n.x ?? 0, y: n.y ?? 0, w: size.w, h: size.h }
  })
}

function maybeFit() {
  if (fitted || !simNodes.length || !viewport.w || !viewport.h) return
  fitted = true
  fit(boxes(), viewport)
}

// Rebuild the simulation for a payload: known stems keep their spots, a
// newcomer spawns beside its parent, and the map nudges rather than
// reshuffles. The first build ticks out the settle before paint; later
// payloads reheat gently.
function build(payload, { animate = false } = {}) {
  const known = new Map(simNodes.map((n) => [n.stem, n]))
  const seeded = mergePositions(known, payload)
  const next = payload.map((n) => {
    const prev = known.get(n.stem)
    if (prev) {
      Object.assign(prev, {
        name: n.name,
        parent: n.parent,
        status: n.status,
        ghost: n.ghost,
        n_children: n.n_children,
      })
      return prev
    }
    const seed = seeded.get(n.stem)
    return reactive({ ...n, x: seed.x, y: seed.y, vx: 0, vy: 0 })
  })
  simNodes.splice(0, simNodes.length, ...next)
  links.value = payload
    .filter((n) => n.parent)
    .map((n) => ({ source: n.parent, target: n.stem }))

  sim?.stop()
  sim = null
  if (!simNodes.length) return

  sim = forceSimulation(simNodes)
    .force(
      'link',
      forceLink(links.value)
        .id((d) => d.stem)
        .distance((l) =>
          linkDistance(
            boxSize(l.source.stem, expandedStem.value),
            boxSize(l.target.stem, expandedStem.value),
          ),
        )
        .strength(0.65),
    )
    .force('charge', forceManyBody().strength(-620).distanceMax(1100))
    .force(
      'collide',
      forceCollide()
        .radius((d) => collisionRadius(boxSize(d.stem, expandedStem.value)) + 10)
        .strength(1),
    )
    .force('x', forceX(0).strength(0.035))
    .force('y', forceY(0).strength(0.035))
    .stop()

  if (animate) {
    sim.alpha(0.4).restart()
  } else {
    for (let i = 0; i < 280; i++) sim.tick()
    maybeFit()
  }
}

// --- pan & zoom: the background pans, nodes are inert on drag ---

function onPointerDown(event) {
  if (event.button !== 0) return
  if (event.target.closest?.('.graph-node')) return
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
  if (!drag || event.pointerId !== drag.id) return
  const now = { x: event.clientX, y: event.clientY }
  if (!drag.moved && movedBeyond(drag.start, now)) drag.moved = true
  if (drag.moved) pan(now.x - drag.last.x, now.y - drag.last.y)
  drag.last = now
}

function onPointerUp(event) {
  if (!drag || event.pointerId !== drag.id) return
  drag = null
  panning.value = false
}

function onWheel(event) {
  const rect = surface.value.getBoundingClientRect()
  const point = { x: event.clientX - rect.left, y: event.clientY - rect.top }
  zoomAtPoint(point, wheelFactor(event.deltaY, event.ctrlKey ? 0.01 : 0.0015))
}

function zoomBy(factor) {
  zoomAtPoint({ x: viewport.w / 2, y: viewport.h / 2 }, factor)
}

function fitView() {
  fitted = true
  fit(boxes(), viewport)
}

// reset: back to 100 %, centred on the forest — not the fit's zoom-out
function resetView() {
  const all = boxes()
  if (!all.length) return
  const minX = Math.min(...all.map((b) => b.x - b.w / 2))
  const maxX = Math.max(...all.map((b) => b.x + b.w / 2))
  const minY = Math.min(...all.map((b) => b.y - b.h / 2))
  const maxY = Math.max(...all.map((b) => b.y + b.h / 2))
  center({ x: (minX + maxX) / 2, y: (minY + maxY) / 2 }, viewport, 1)
}

onMounted(() => {
  if (props.nodes.length) build(props.nodes)
  resizeObserver = new ResizeObserver(() => {
    if (!surface.value) return
    const rect = surface.value.getBoundingClientRect()
    viewport.w = rect.width
    viewport.h = rect.height
    maybeFit()
  })
  resizeObserver.observe(surface.value)
})

onBeforeUnmount(() => {
  resizeObserver?.disconnect()
  sim?.stop()
})

watch(
  () => props.nodes,
  (payload) => {
    if (!payload.length && !simNodes.length) return
    build(payload, { animate: !reduceMotion })
  },
)
</script>

<template>
  <div class="tree-view">
    <header class="tree-top">
      <span class="brand">keeping-track</span>
      <div class="home-actions">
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
      @pointercancel="onPointerUp"
      @wheel.prevent="onWheel"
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
          />
        </g>
      </svg>

      <div class="tree-world" :style="worldStyle">
        <div
          v-for="n in simNodes"
          :key="n.stem"
          class="graph-node"
          :class="{ ghost: n.ghost, root: !n.parent }"
          :style="nodeStyle(n)"
          :title="n.name"
          @click.stop="emit('tap', n)"
        >
          <span class="node-dot" :class="n.status || 'plain'"></span>
          <span class="node-name">{{ n.name }}</span>
          <span v-if="n.ghost" class="chip unwritten">unwritten</span>
          <span
            v-else-if="n.status"
            class="chip"
            :class="n.status"
            title="click to rotate the status"
            @click.stop="emit('rotate', n)"
          >{{ n.status }}</span>
        </div>
      </div>

      <div class="tree-controls">
        <button class="btn" title="fit the whole forest" @click="fitView">⤢</button>
        <button class="btn" title="zoom in" @click="zoomBy(1.25)">+</button>
        <button class="btn" title="zoom out" @click="zoomBy(0.8)">−</button>
        <button class="btn" title="100 %, at the forest's centre" @click="resetView">1:1</button>
      </div>

      <p v-if="!simNodes.length" class="tree-empty">
        The forest is empty. Capture your first root on the classic home.
      </p>
    </div>
  </div>
</template>
