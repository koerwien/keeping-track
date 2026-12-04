<script setup>
// One card on the tree map: the head with its one-line editors, the prose
// box of the open card, the hint and the status chip. Where the card sits
// and how strongly it recedes are the map's own business — it hands in
// `style`, the state classes and `data-stem`; this is the card's markup.
//
// The three editors are shared machines (useLineEditor) so opening one
// closes the others — the rename and add-child ones render here, the
// header's add-root one lives in the view. The card only decides what a
// committed name means for its own node.
import { computed } from 'vue'
import { focusOnOpen } from '../focusOnOpen'

// the editors' inputs take the focus themselves when they appear; Vue only
// resolves a local directive from a binding named `vFocusOnOpen`
const vFocusOnOpen = focusOnOpen

const props = defineProps({
  node: { type: Object, required: true },
  // the classic payload of the open node — its prose is the editor's model
  expanded: { type: Object, default: null },
  rename: { type: Object, required: true },
  addChild: { type: Object, required: true },
})
const emit = defineEmits([
  'select',
  'expand',
  'title-click',
  'editor-key',
  'prose-input',
  'prose-blur',
  'open-page',
  'add-child',
  'rename',
  'toggle-pin',
  'del',
  'set-status',
  'make-todo',
  'rotate',
  'rotate-back',
])

// the one open box, not just "some box": a card is open when the payload's
// stem is its own
const open = computed(() => !!props.expanded && props.expanded.stem === props.node.stem)

// ⏎ in the rename input commits the name like clicking away does; esc has
// already cancelled, so a blur fired by the input's removal must not save
function submitRename() {
  if (!props.rename.isOpen(props.node.stem)) return
  props.rename.submit((name) => {
    if (name !== props.node.name) emit('rename', { stem: props.node.stem, name })
  })
}

function blurRename() {
  if (!props.rename.name.trim()) {
    props.rename.cancel()
    return
  }
  submitRename()
}

function submitAddChild() {
  props.addChild.submit((name) => emit('add-child', { parent: props.node.stem, name }))
}
</script>

<template>
  <div
    class="graph-node"
    @click.stop="emit('select', $event)"
    @dblclick.stop="emit('expand', $event)"
  >
    <div class="node-head">
      <input
        v-if="rename.isOpen(node.stem)"
        v-focus-on-open="{ select: true }"
        v-model="rename.name"
        class="rename-input"
        placeholder="node name"
        aria-label="rename node"
        @keydown.enter.stop.prevent="submitRename"
        @keydown.esc.stop.prevent="rename.cancel"
        @keydown.stop
        @blur="blurRename"
        @click.stop
        @pointerdown.stop
        @dblclick.stop
      />
      <span
        v-else
        class="node-name"
        :class="{ renameable: open }"
        :title="node.name"
        @click.stop="emit('title-click', $event)"
      >{{ node.name }}</span>
      <span class="node-actions" @mousedown.prevent>
        <button
          v-if="open"
          class="node-open"
          title="open the node page — merge, rename, delete archived"
          @click.stop="emit('open-page', node.stem)"
        >↗</button>
        <button
          v-if="open"
          class="node-add"
          title="add a child node"
          @click.stop="addChild.open(node.stem)"
        >+</button>
        <button
          v-if="open && !node.status"
          class="node-todo"
          title="make this note a todo"
          @click.stop="emit('set-status', 'todo')"
        >todo</button>
        <button
          v-if="open"
          class="node-pin-toggle"
          :title="node.pinned ? 'unpin this note' : 'pin this note for quick access'"
          @click.stop="emit('toggle-pin')"
        >{{ node.pinned ? '★' : '☆' }}</button>
        <button
          v-if="open"
          class="node-del"
          :title="node.parent ? 'delete this subnode — its whole subtree is removed' : 'delete this root — its whole subtree is removed'"
          @click.stop="emit('del', node)"
        >✕</button>
      </span>
    </div>

    <div v-if="addChild.isOpen(node.stem)" class="add-child">
      <input
        v-focus-on-open
        v-model="addChild.name"
        class="add-child-input"
        placeholder="new child name"
        aria-label="new child name"
        @keydown.enter.stop.prevent="submitAddChild"
        @keydown.esc.stop.prevent="addChild.cancel"
        @keydown.stop
        @click.stop
        @pointerdown.stop
      />
      <span class="add-child-hint">⏎ add · esc cancel</span>
    </div>

    <textarea
      v-if="open && expanded"
      v-model="expanded.prose"
      class="node-editor"
      placeholder="Free prose. Lines starting with “- ” declare subnodes."
      @input="emit('prose-input')"
      @blur="emit('prose-blur')"
      @click.stop
      @pointerdown.stop
      @wheel.stop
      @keydown="emit('editor-key', $event)"
    ></textarea>

    <div
      v-if="node.hint && !open"
      class="card-hint"
      :title="node.hint"
    >{{ node.hint }}</div>

    <button
      v-if="node.ghost"
      class="chip unwritten"
      :title="`make “${node.name}” a todo — the note becomes real here, nothing opens`"
      :aria-label="`make “${node.name}” a todo`"
      @click.stop="emit('make-todo', node)"
      @mousedown.prevent
    >unwritten</button>
    <span
      v-else-if="node.status"
      class="chip"
      :class="node.status"
      title="click to rotate the status — right-click to step back"
      @click.stop="emit('rotate', node)"
      @contextmenu.prevent.stop="emit('rotate-back', node)"
    >{{ node.status }}</span>
    <span
      v-if="node.pinned && !open"
      class="node-pin"
      role="img"
      aria-label="pinned"
    >★</span>
  </div>
</template>
