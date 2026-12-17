<script setup>
// the node page: the brand line, the crumbs, the status, the prose, and
// the subnodes
import { ref, computed, watch, toRef } from 'vue'
import NodeCard from '../NodeCard.vue'
import BrandLine from '../components/BrandLine.vue'
import BulkTitles from '../components/BulkTitles.vue'
import { useFamilyPanel } from '../composables/useFamilyPanel'
import { STATUS_ORDER } from '../status'

const props = defineProps({
  node: { type: Object, required: true },
  captureTodo: { type: Boolean, default: false },
  hideArchived: { type: Boolean, default: false },
  childPanelAlwaysOpen: { type: Boolean, default: false },
  dragging: { type: String, default: null },
  dragOver: { type: String, default: null },
})
const capture = defineModel('capture', { type: String, default: '' })
const emit = defineEmits([
  'home',
  'up',
  'open',
  'tree',
  'move-to-root',
  'merge',
  'rename',
  'del',
  'go-settings',
  'go-info',
  'set-status',
  'toggle-pin',
  'prose-input',
  'prose-blur',
  'del-child',
  'rotate',
  'rotate-back',
  'make-todo',
  'dragstart',
  'dragend',
  'dragover',
  'drop',
  'submit-capture',
  'archive-done',
  'delete-archived',
  'add-child-to',
])

// the status row's bulk buttons: the payload's preference-blind name
// lists drive the visibility, the parenthesis and the hover popups
const doneNames = computed(() => props.node.done_names ?? [])
const archivedNames = computed(() => props.node.archived_names ?? [])
const doneCount = computed(() => doneNames.value.length)
const archivedCount = computed(() => props.node.n_archived)

// the merge dissolves the node into its parent — an empty note has
// nothing to merge, so the menu item stays hidden until there is prose
const canMerge = computed(() => Boolean(props.node.parent && props.node.prose.trim()))

// the family panel's open/close, keyboard walk, scroll and archived peek are
// one concern; useFamilyPanel owns them (familyWalk.js holds the walk's math)
const panel = ref(null)
const proseWrap = ref(null)
const {
  familyOpen,
  peekOpen,
  archived,
  showPeek,
  openFamily,
  openByDrag,
  onStripEnter,
  onZoneLeave,
  onUpClick,
  togglePeek,
} = useFamilyPanel({
  node: toRef(props, 'node'),
  hideArchived: toRef(props, 'hideArchived'),
  alwaysOpen: toRef(props, 'childPanelAlwaysOpen'),
  panel,
  proseWrap,
  openNode: (stem) => emit('open', stem),
  up: () => emit('up'),
  onRotate: (stem) => {
    const child = findChild(stem)
    if (child) emit('rotate', child)
  },
  onRotateBack: (stem) => {
    const child = findChild(stem)
    if (child) emit('rotate-back', child)
  },
  // the selected child's ✕ and +, the same actions as its card buttons
  onDel: (stem) => {
    const child = findChild(stem)
    if (child) emit('del-child', child)
  },
  onAdd: (stem) => {
    const child = findChild(stem)
    if (child) emit('add-child-to', { stem: child.stem, name: child.name })
  },
  // no child selected: the displayed node itself — its own clean delete
  // and the popup naming a new child of it
  onDelNode: () => emit('del'),
  onAddNode: () => emit('add-child-to', { stem: props.node.stem, name: props.node.name }),
})

function findChild(stem) {
  return props.node.children.find((c) => c.stem === stem) ?? archived.value.find((c) => c.stem === stem)
}

// the node menu: the top-right buttons collapsed behind a ⋯ icon —
// hover opens, leaving the menu closes
const menuOpen = ref(false)

function onMenuLeave() {
  menuOpen.value = false
}

watch(
  () => props.node.stem,
  () => {
    menuOpen.value = false
  },
)

// dropping a child card on the prose moves it up one level: it becomes
// a sibling of this node — or a root when this node is one (the empty
// parent stem means root level, and the move endpoint handles the
// clash auto-rename). Native text drags keep their default: only card
// drags (dragging is set) are hijacked.
const proseOver = ref(false)

function onProseDragOver(event) {
  if (!props.dragging) return
  event.preventDefault()
  proseOver.value = true
}

function onProseDrop(event) {
  proseOver.value = false
  if (!props.dragging) return
  event.preventDefault()
  emit('drop', event, { stem: props.node.parent ?? null })
}
</script>

<template>
  <div>
    <header class="top">
      <div class="brand-line">
        <BrandLine
          mode="classic"
          @switch="emit('tree')"
          @go-settings="emit('go-settings')"
          @go-info="emit('go-info')"
        />
      </div>
      <div class="actions">
        <button class="btn" title="jump to the home view" @click="emit('home')">⌂ home</button>
        <button
          class="btn"
          :title="childPanelAlwaysOpen ? 'go to the parent' : 'go to the parent — the panel closes first when it’s open'"
          @click="onUpClick"
        >↑ up</button>
      </div>
      <nav class="crumbs">
        <template v-for="(c, i) in node.crumbs" :key="c.stem">
          <span v-if="i" class="sep">/</span>
          <button class="link" @click="emit('open', c.stem)">{{ c.name }}</button>
        </template>
      </nav>
      <button
        class="btn gear pin"
        :class="{ active: node.pinned }"
        :aria-pressed="node.pinned"
        :title="node.pinned ? 'unpin this note' : 'pin this note for quick access (P)'"
        @click="emit('toggle-pin')"
      >{{ node.pinned ? '★' : '☆' }}</button>
      <div class="menu-zone" @mouseleave="onMenuLeave">
        <button
          class="btn dots"
          title="the node actions — hover to open"
          @mouseenter="menuOpen = true"
          @click="menuOpen = true"
        >
          <svg class="dots-icon" viewBox="0 0 16 16" width="16" height="16" aria-hidden="true">
            <circle cx="3" cy="8" r="1.7" fill="currentColor" />
            <circle cx="8" cy="8" r="1.7" fill="currentColor" />
            <circle cx="13" cy="8" r="1.7" fill="currentColor" />
          </svg>
        </button>
        <div class="menu" :class="{ open: menuOpen }" :inert="!menuOpen">
          <button
            v-if="node.parent"
            class="btn"
            title="move this node to the root level — its subtree follows"
            @click="emit('move-to-root')"
          >
            ⤒ root
          </button>
          <button
            v-if="canMerge"
            class="btn"
            title="merge into the parent — its text joins the parent, its subnodes follow"
            @click="emit('merge')"
          >
            ⤓ merge
          </button>
          <button class="btn" title="rename — cascades through descendant filenames" @click="emit('rename')">✎ rename</button>
          <button class="btn danger" title="the clean two-file delete" @click="emit('del')">✕ del</button>
        </div>
      </div>
    </header>

    <div class="status-row">
      <span class="label">status:</span>
      <div class="segmented">
        <button
          v-for="s in STATUS_ORDER"
          :key="s"
          class="seg"
          :class="[s, { active: node.status === s }]"
          @click="emit('set-status', s)"
        >
          {{ s }}
        </button>
        <button
          class="seg unset"
          :class="{ active: !node.status }"
          title="remove the status line — the file becomes a plain note"
          @click="emit('set-status', null)"
        >
          —
        </button>
      </div>
      <div class="row-actions">
        <span v-if="doneCount" class="bulk-wrap">
          <button
            class="archive-done"
            @click="emit('archive-done')"
          >
            archive done ({{ doneCount }})
          </button>
          <BulkTitles :titles="doneNames" />
        </span>
        <span v-if="archivedCount" class="bulk-wrap">
          <button
            class="delete-archived"
            @click="emit('delete-archived')"
          >
            delete archived ({{ archivedCount }})
          </button>
          <BulkTitles :titles="archivedNames" />
        </span>
      </div>
    </div>

    <div class="prose-wrap" ref="proseWrap">
      <textarea
        class="prose"
        :class="{ 'drop-parent': dragging && proseOver }"
        v-model="node.prose"
        @input="emit('prose-input')"
        @blur="emit('prose-blur')"
        @dragover="onProseDragOver"
        @dragleave="proseOver = false"
        @drop="onProseDrop"
        placeholder="Free prose. Lines starting with “- ” declare subnodes."
      ></textarea>
      <button
        class="prose-open"
        title="show this node on the tree map"
        @click="emit('tree')"
      >↗</button>
    </div>

    <div class="family-zone" @mouseleave="onZoneLeave">
      <div class="strip-wrap" :class="{ open: familyOpen }">
        <div class="strip-clip">
          <button
            class="family-strip"
            title="hover to open"
            @mouseenter="onStripEnter"
            @click="openFamily"
            @dragenter.prevent="openByDrag"
          >
            <svg class="strip-caret" viewBox="0 0 16 16" width="12" height="12" aria-hidden="true">
              <path
                d="M3.5 6 L8 10.5 L12.5 6"
                fill="none"
                stroke="currentColor"
                stroke-width="1.8"
                stroke-linecap="round"
                stroke-linejoin="round"
              />
            </svg>
            <template v-if="node.children.length">
              <span class="kids">
                <span
                  v-for="c in node.children"
                  :key="c.stem"
                  class="dot"
                  :class="c.status || 'plain'"
                ></span>
              </span>
              <span class="strip-label">
                {{ node.children.length }} {{ node.children.length === 1 ? 'child' : 'children' }}
              </span>
            </template>
            <span v-else class="strip-label">add a child</span>
          </button>
        </div>
      </div>

      <div class="family" :class="{ open: familyOpen }">
        <div class="family-panel" ref="panel" :inert="!familyOpen">
          <ul v-if="node.children.length" class="cards">
            <NodeCard
              v-for="(c, i) in node.children"
              :key="i"
              :item="c"
              :dragging="dragging === c.stem"
              :drop-target="dragOver === c.stem"
              del-title="delete this subnode — its whole subtree is removed"
              @dragstart="emit('dragstart', $event, c.stem)"
              @dragend="emit('dragend')"
              @dragover="emit('dragover', c.stem)"
              @drop="emit('drop', $event, c)"
              @open="emit('open', c.stem)"
              @del="emit('del-child', c)"
              @rotate="emit('rotate', c)"
              @rotate-back="emit('rotate-back', c)"
              @make-todo="emit('make-todo', $event)"
            />
          </ul>

          <div v-if="showPeek" class="peek" :class="{ open: peekOpen }">
            <button class="peek-row" @click="togglePeek">
              <svg class="peek-caret" viewBox="0 0 16 16" width="12" height="12" aria-hidden="true">
                <path
                  d="M3.5 6 L8 10.5 L12.5 6"
                  fill="none"
                  stroke="currentColor"
                  stroke-width="1.8"
                  stroke-linecap="round"
                  stroke-linejoin="round"
                />
              </svg>
              {{ node.n_archived }} archived
            </button>
            <ul v-if="peekOpen && archived.length" class="cards archived">
              <NodeCard
                v-for="c in archived"
                :key="c.stem"
                :item="c"
                :dragging="dragging === c.stem"
                :drop-target="dragOver === c.stem"
                del-title="delete this subnode — its whole subtree is removed"
                @dragstart="emit('dragstart', $event, c.stem)"
                @dragend="emit('dragend')"
                @dragover="emit('dragover', c.stem)"
                @drop="emit('drop', $event, c)"
                @open="emit('open', c.stem)"
                @del="emit('del-child', c)"
                @rotate="emit('rotate', c)"
                @rotate-back="emit('rotate-back', c)"
              />
            </ul>
          </div>

          <div class="capture">
            <input
              v-model="capture"
              placeholder="+ new child …"
              @keydown.enter.exact.prevent="emit('submit-capture', captureTodo ? 'todo' : undefined)"
              @keydown.enter.shift.prevent="emit('submit-capture', captureTodo ? undefined : 'todo')"
            />
            <span class="hint">{{ captureTodo ? '⏎ add todo · ⇧⏎ add child' : '⏎ add child · ⇧⏎ add todo' }}</span>
          </div>
        </div>
      </div>
    </div>
  </div>
</template>
