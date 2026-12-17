<script setup>
// One card for a root or a subnode: drag it onto another to re-parent
// it, ✕ deletes its whole subtree. Ghosts (unwritten children) render
// dim and cannot be dragged.
defineProps({
  item: { type: Object, required: true },
  dragging: { type: Boolean, default: false },
  dropTarget: { type: Boolean, default: false },
  draggable: { type: Boolean, default: true },
  unpin: { type: Boolean, default: false },
  // the pinned section's disambiguation suffix (pinnedSuffix.js): the
  // ancestor chain that separates twins with the same title — quieter
  // than the title, and absent while the title is unique
  suffix: { type: String, default: '' },
  delTitle: {
    type: String,
    default: 'delete this node — its whole subtree is removed',
  },
})
const emit = defineEmits([
  'open',
  'del',
  'rotate',
  'rotate-back',
  'make-todo',
  'dragstart',
  'dragend',
  'dragover',
  'drop',
])
</script>

<template>
  <li
    tabindex="-1"
    :data-stem="item.stem"
    :draggable="draggable && item.exists !== false"
    :class="{ 'is-ghost': item.exists === false, dragging, 'drop-target': dropTarget }"
    @dragstart="emit('dragstart', $event, item.stem)"
    @dragend="emit('dragend')"
    @dragover.prevent="item.exists !== false && emit('dragover', item.stem)"
    @drop="emit('drop', $event, item)"
    @click="emit('open', item.stem)"
  >
    <button
      class="row-del"
      :title="unpin ? 'unpin this note — nothing is deleted' : delTitle"
      @click.stop="emit('del', item)"
    >{{ unpin ? '☆' : '✕' }}</button>
    <!-- the full path on hover for any card below a root; the suffix is
         the pinned section's twin-separator, quieter than the title -->
    <div
      class="card-name"
      :class="{ ghost: item.exists === false }"
      :title="item.path && item.path.length > 1 ? item.path.join(' / ') : undefined"
    >{{ item.name }}<span v-if="suffix" class="card-path"> · {{ suffix }}</span></div>
    <div v-if="item.hint" class="card-hint">{{ item.hint }}</div>
    <div class="card-foot">
      <span
        v-if="item.n_children"
        class="kids"
        :title="`${item.n_children} direct child${item.n_children === 1 ? '' : 'ren'}`"
      >
        <span
          v-for="(s, i) in item.statuses.slice(0, 5)"
          :key="i"
          class="dot"
          :class="s || 'plain'"
        ></span>
        <span v-if="item.n_children > 5" class="kids-n">{{ item.n_children }}</span>
      </span>
      <button
        v-if="item.exists === false"
        class="chip unwritten"
        :title="`make “${item.name}” a todo — the note becomes real here, nothing opens`"
        :aria-label="`make “${item.name}” a todo`"
        @click.stop="emit('make-todo', item)"
      >unwritten</button>
      <span
        v-else-if="item.status"
        class="chip"
        :class="item.status"
        title="click to rotate the status — right-click to step back"
        @click.stop="emit('rotate', item)"
        @contextmenu.prevent.stop="emit('rotate-back', item)"
      >{{ item.status }}</span>
    </div>
  </li>
</template>
