<script setup>
// the node page: the crumbs, the status, the prose, and the subnodes
import { ref, computed, watch, onMounted, onBeforeUnmount, nextTick } from 'vue'
import NodeCard from '../NodeCard.vue'
import { api } from '../api'
import { loud } from '../loud'
import { editableTarget, isEditable } from '../composables/useKeyboard'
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
])

// the status row's bulk buttons: the counts drive both the visibility
// and the parenthesis — archived counted preference-blind (n_archived)
const doneCount = computed(() => props.node.children.filter((c) => c.status === 'done').length)
const archivedCount = computed(() => props.node.n_archived)

// the merge dissolves the node into its parent — an empty note has
// nothing to merge, so the menu item stays hidden until there is prose
const canMerge = computed(() => Boolean(props.node.parent && props.node.prose.trim()))

// the family panel: collapsed until the strip is hovered, clicked, or
// dragged over — mouseenter never fires mid-drag, so dragenter opens it
// too. Moving the mouse out of the zone (back above the dot hint)
// collapses it again — but never while the capture box holds the focus,
// or typing would yank it away mid-sentence. Click-granted card focus
// (a chip rotate) does not count: a click inside the panel is not typing.
// With the preference on, none of that applies: it starts open, never
// collapses, and ↑ navigates instead of closing it first.
const familyOpen = ref(props.childPanelAlwaysOpen)
const panel = ref(null)
const proseWrap = ref(null)

// the family panel's scroll: opening must reveal the panel's bottom —
// the capture input sits below the fold once the prose is tall — and
// closing must put the whole prose back in view. The browser clamps
// the scroll when the page shrinks, but never scrolls to the prose,
// and never scrolls for the panel's growth. Both scrolls only run when
// there is something to gain. A drag that opens the panel scrolls
// nothing: the pointer is committed to its drop, and moving the page
// under it would move the drop targets.

// the reveal: the panel opens over 0.18s, so the capture's true bottom
// is only known once the grid transition ends — the scroll waits for
// it. A quick close before the timer fires scrolls nothing.
function revealCapture() {
  setTimeout(() => {
    if (!familyOpen.value || !panel.value) return
    const rect = panel.value.getBoundingClientRect()
    const target = rect.bottom + window.scrollY + 24 - window.innerHeight
    if (target > window.scrollY) {
      scrollTo(target)
    }
  }, 200)
}

// the restore: the prose never moves when the panel collapses, so the
// target is known at once — the prose's top, back inside the viewport.
function restoreProse() {
  if (!proseWrap.value) return
  const rect = proseWrap.value.getBoundingClientRect()
  const target = rect.top + window.scrollY - 12
  if (target < window.scrollY) {
    scrollTo(target)
  }
}

// smooth, unless the user asked for reduced motion
function scrollTo(top) {
  const reduced = window.matchMedia('(prefers-reduced-motion: reduce)').matches
  window.scrollTo({ top, behavior: reduced ? 'auto' : 'smooth' })
}

// the node menu: the top-right buttons collapsed behind a ⋯ icon —
// hover opens, leaving the menu closes
const menuOpen = ref(false)

function onMenuLeave() {
  menuOpen.value = false
}

// the ↑ button: a deliberate close first — only a closed panel navigates
// (Escape navigates regardless). The close wins over the hover: after
// it, the strip's mouseenter is ignored until the mouse leaves the
// zone — Chrome re-fires mouseenter when the layout reflows under a
// stationary cursor, which would undo the close. With the always-open
// preference there is no first click: ↑ navigates straight away.
const closeLatch = ref(false)

function upFromPanel() {
  selected.value = -1
  if (props.childPanelAlwaysOpen) {
    emit('up')
  } else {
    familyOpen.value = false
    closeLatch.value = true
    restoreProse()
  }
}

function onUpClick() {
  if (familyOpen.value) upFromPanel()
  else emit('up')
}

// opening the panel by hand — hover or the strip button — also reveals
// the capture; a drag that opens it does not
function openFamily() {
  if (familyOpen.value) return
  familyOpen.value = true
  revealCapture()
}

function onStripEnter() {
  if (closeLatch.value) return
  openFamily()
}

function onZoneLeave() {
  closeLatch.value = false // the mouse left: the hover may open again
  if (props.childPanelAlwaysOpen) return
  // only typing holds the panel open — click-granted card focus (a chip
  // rotate focuses the card's li) must not pin it
  const ae = document.activeElement
  if (isEditable(ae) && panel.value?.contains(ae)) return
  const wasOpen = familyOpen.value
  familyOpen.value = false
  selected.value = -1
  if (wasOpen) restoreProse()
}

// the panel's keys: closed, ArrowDown opens it and ArrowUp navigates;
// open, ArrowLeft/ArrowRight walk the cards (real focus, wrapping),
// ArrowUp/ArrowDown move a row up or down (up from the first row closes,
// or navigates when the panel is pinned open), Enter navigates to the
// selection — nothing happens while an editable element has the focus
const selected = ref(-1) // the walked card's index, -1 = none

// the panel's cards in DOM order: the walk's home — the visible
// children, plus the peeked archived ones while the peek is open
function cardList() {
  return [...(panel.value?.querySelectorAll('.cards > li') ?? [])]
}

// select a card by index: real focus on it, and the walked index
// follows — the one home for every selection act
function select(i) {
  const cards = cardList()
  if (!cards.length) return
  selected.value = i
  cards[i]?.focus()
}

// the cards grouped into their visual rows: a wrapped grid, so a row is
// a run of cards sharing an offsetTop
function cardRows() {
  const cards = cardList()
  const rows = []
  let top = null
  for (const card of cards) {
    if (top === null || Math.abs(card.offsetTop - top) > 2) {
      rows.push([])
      top = card.offsetTop
    }
    rows[rows.length - 1].push(card)
  }
  return rows
}

// ArrowUp/ArrowDown: a row up or down, keeping the column where the
// target row has one. Up past the first row closes the panel — or goes
// up when it is pinned open; at the bottom, ArrowDown stays
function moveVertical(dir) {
  const rows = cardRows()
  const flat = rows.flat()
  if (!flat.length) {
    // no cards at all: up goes up, down does nothing
    if (dir < 0) upFromPanel()
    return
  }
  const current = document.activeElement
  const pos = flat.indexOf(current)
  if (pos < 0) {
    // nothing walked yet: Up goes up, Down enters the list
    if (dir < 0) {
      upFromPanel()
    } else {
      select(0) // down enters the list at the first card
    }
    return
  }
  let rowIdx = 0
  let col = 0
  rows.forEach((r, i) => {
    const c = r.indexOf(current)
    if (c >= 0) {
      rowIdx = i
      col = c
    }
  })
  if (dir < 0 && rowIdx === 0) {
    // up past the top: close, or go up when the panel is pinned open
    upFromPanel()
    return
  }
  if (dir > 0 && rowIdx === rows.length - 1) return // the bottom: stay
  const target = rows[rowIdx + dir]
  select(flat.indexOf(target[Math.min(col, target.length - 1)]))
}

function onPanelKey(e) {
  if (editableTarget(e)) return
  if (e.ctrlKey || e.metaKey || e.altKey) return
  if (!familyOpen.value) {
    // the panel is closed: ArrowDown opens it with the first card
    // already selected, ArrowUp navigates
    if (e.key === 'ArrowDown') {
      e.preventDefault()
      openFamily()
      nextTick(() => select(0)) // the cards render with the open
    } else if (e.key === 'ArrowUp') {
      e.preventDefault()
      emit('up')
    }
    return
  }
  if (e.key === 'ArrowUp' || e.key === 'ArrowDown') {
    // moveVertical handles no-cards too: up still closes
    e.preventDefault()
    moveVertical(e.key === 'ArrowDown' ? 1 : -1)
    return
  }
  const cards = cardList()
  if (!cards.length) return
  if (e.key === 'ArrowLeft' || e.key === 'ArrowRight') {
    e.preventDefault()
    const dir = e.key === 'ArrowRight' ? 1 : -1
    if (selected.value < 0) {
      select(0) // both keys start the walk at the first card
    } else {
      select((selected.value + dir + cards.length) % cards.length)
    }
    return
  }
  if (e.key === 'Enter' && selected.value >= 0) {
    e.preventDefault()
    const stem = cards[selected.value]?.dataset.stem
    if (stem) emit('open', stem)
  }
}

onMounted(() => window.addEventListener('keydown', onPanelKey))
onBeforeUnmount(() => window.removeEventListener('keydown', onPanelKey))

// the archived peek: the global hide stays on — when the node has
// archived children, a quiet disclosure under the cards reveals them as
// full cards, so the chip rotate un-archives and every card act works
const peekOpen = ref(false)
const archived = ref([])
const showPeek = computed(() => props.hideArchived && props.node.n_archived > 0)

const loadArchived = loud(async () => {
  archived.value = await api.archived(props.node.stem)
})

function togglePeek() {
  peekOpen.value = !peekOpen.value
  if (peekOpen.value) loadArchived() // fresh on every open
}

watch(
  () => props.node.n_archived,
  () => {
    if (peekOpen.value) loadArchived() // an un-archive re-lists the peek
  },
)

watch(
  () => props.node.stem,
  () => {
    familyOpen.value = props.childPanelAlwaysOpen
    menuOpen.value = false
    selected.value = -1
    closeLatch.value = false
    peekOpen.value = false
    archived.value = []
  },
)

watch(
  () => props.childPanelAlwaysOpen,
  (always) => {
    familyOpen.value = always
    if (!always) {
      selected.value = -1
      closeLatch.value = false
    }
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
      <button
        class="btn gear pin"
        :class="{ active: node.pinned }"
        :aria-pressed="node.pinned"
        :title="node.pinned ? 'unpin this note' : 'pin this note for quick access (P)'"
        @click="emit('toggle-pin')"
      >{{ node.pinned ? '★' : '☆' }}</button>
      <button class="btn gear" title="settings — the nodes folder lives here" @click="emit('go-settings')">⚙</button>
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
        <button
          v-if="doneCount"
          class="archive-done"
          title="turn every done child into archived — direct children only, no cascade down the tree"
          @click="emit('archive-done')"
        >
          archive done ({{ doneCount }})
        </button>
        <button
          v-if="archivedCount"
          class="delete-archived"
          title="delete every archived child — each one's whole subtree goes with it"
          @click="emit('delete-archived')"
        >
          delete archived ({{ archivedCount }})
        </button>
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
            @dragenter.prevent="familyOpen = true"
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
                  v-for="(c, i) in node.children.slice(0, 5)"
                  :key="i"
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
