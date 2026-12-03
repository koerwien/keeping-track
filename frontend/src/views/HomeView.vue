<script setup>
// home: the roots, the orphans, and the capture input — a view, not a file
import NodeCard from '../NodeCard.vue'
import { usePinnedReorder } from '../composables/usePinnedReorder'

const props = defineProps({
  roots: { type: Array, required: true },
  pinned: { type: Array, default: () => [] },
  orphans: { type: Array, required: true },
  dragging: { type: String, default: null },
  dragOver: { type: String, default: null },
})
const capture = defineModel('capture', { type: String, default: '' })
const emit = defineEmits([
  'open',
  'del-root',
  'rotate',
  'rotate-back',
  'dragstart',
  'dragend',
  'dragover',
  'drop',
  'sweep',
  'promote-orphan',
  'submit-capture',
  'unpin',
  'go-settings',
  'reorder-pinned',
  'toggle-mode',
])

const pinnedReorder = usePinnedReorder(
  () => props.pinned,
  (ordered) => emit('reorder-pinned', ordered),
)
</script>

<template>
  <div>
    <header class="top">
      <span class="brand">keeping-track</span>
      <div class="home-actions">
        <div class="segmented mode-switch" role="group" aria-label="home display mode">
          <button class="seg active" aria-pressed="true" title="the roots as cards">classic</button>
          <button class="seg" title="the forest as a map" @click="emit('toggle-mode')">tree</button>
        </div>
        <button
          class="btn gear"
          title="settings — the nodes folder lives here"
          @click="emit('go-settings')"
        >
          ⚙
        </button>
      </div>
    </header>
    <section v-if="pinned.length" class="pinned-section" aria-label="pinned notes">
      <h2 class="section-label">★ pinned ({{ pinned.length }})</h2>
      <ul class="cards">
        <NodeCard
          v-for="p in pinned"
          :key="p.stem"
          :item="p"
          :dragging="pinnedReorder.dragging.value === p.stem"
          :drop-target="pinnedReorder.dragOver.value === p.stem"
          :draggable="true"
          :unpin="true"
          del-title="delete this note — its whole subtree is removed"
          @open="emit('open', p.stem)"
          @del="emit('unpin', p)"
          @rotate="emit('rotate', p)"
          @rotate-back="emit('rotate-back', p)"
          @dragstart="pinnedReorder.onDragStart($event, p.stem)"
          @dragend="pinnedReorder.onDragEnd"
          @dragover="pinnedReorder.onDragOver($event, p.stem)"
          @drop="pinnedReorder.onDrop($event, p.stem)"
        />
      </ul>
    </section>

    <h2 class="section-label">⌂ roots</h2>
    <ul class="cards">
      <NodeCard
        v-for="r in roots"
        :key="r.stem"
        :item="r"
        :dragging="dragging === r.stem"
        :drop-target="dragOver === r.stem"
        del-title="delete this root — its whole subtree is removed"
        @dragstart="emit('dragstart', $event, r.stem)"
        @dragend="emit('dragend')"
        @dragover="emit('dragover', r.stem)"
        @drop="emit('drop', $event, r)"
        @open="emit('open', r.stem)"
        @del="emit('del-root', r)"
        @rotate="emit('rotate', r)"
        @rotate-back="emit('rotate-back', r)"
      />
    </ul>
    <p v-if="!roots.length" class="empty">
      The forest is empty. Capture a root below.
    </p>
    <button
      v-if="orphans.length"
      class="btn sweep"
      title="delete files nothing in the tree reaches"
      @click="emit('sweep')"
    >
      🧹 sweep {{ orphans.length }} orphan{{ orphans.length === 1 ? '' : 's' }}
    </button>
    <ul v-if="orphans.length" class="orphan-list">
      <li v-for="o in orphans" :key="o">
        <button
          class="orphan-add"
          title="make this a root — its underscores are escaped (doubled)"
          @click="emit('promote-orphan', o)"
        >
          +
        </button>
        <code>{{ o }}</code>
      </li>
    </ul>
    <div class="capture">
      <input
        v-model="capture"
        placeholder="+ new root …"
        @keydown.enter.exact.prevent="emit('submit-capture')"
      />
      <span class="hint">⏎ add a root</span>
    </div>
  </div>
</template>
