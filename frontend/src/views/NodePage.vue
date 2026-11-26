<script setup>
// the node page: the crumbs, the status, the prose, and the subnodes
import NodeCard from '../NodeCard.vue'

defineProps({
  node: { type: Object, required: true },
  dragging: { type: String, default: null },
  dragOver: { type: String, default: null },
})
const capture = defineModel('capture', { type: String, default: '' })
const emit = defineEmits([
  'home',
  'up',
  'open',
  'move-to-root',
  'rename',
  'del',
  'go-settings',
  'set-status',
  'prose-input',
  'prose-blur',
  'del-child',
  'rotate',
  'dragstart',
  'dragend',
  'dragover',
  'drop',
  'submit-capture',
])
</script>

<template>
  <div>
    <header class="top">
      <div class="actions">
        <button class="btn" title="jump to the home view" @click="emit('home')">⌂ home</button>
        <button class="btn" title="go to the parent" @click="emit('up')">↑ up</button>
      </div>
      <nav class="crumbs">
        <template v-for="(c, i) in node.crumbs" :key="c.stem">
          <span v-if="i" class="sep">/</span>
          <button class="link" @click="emit('open', c.stem)">{{ c.name }}</button>
        </template>
      </nav>
      <div class="actions">
        <button
          v-if="node.parent"
          class="btn"
          title="move this node to the root level — its subtree follows"
          @click="emit('move-to-root')"
        >
          ⤒ root
        </button>
        <button class="btn" title="rename — cascades through descendant filenames" @click="emit('rename')">✎ rename</button>
        <button class="btn danger" title="the clean two-file delete" @click="emit('del')">✕ del</button>
        <button class="btn gear" title="settings — the nodes folder lives here" @click="emit('go-settings')">⚙</button>
      </div>
    </header>

    <div class="status-row">
      <span class="label">status:</span>
      <div class="segmented">
        <button
          v-for="s in ['todo', 'doing', 'done']"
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
    </div>

    <textarea
      class="prose"
      v-model="node.prose"
      @input="emit('prose-input')"
      @blur="emit('prose-blur')"
      placeholder="Free prose. Lines starting with “- ” declare subnodes."
    ></textarea>

    <section v-if="node.children.length" class="subnodes">
      <h2>subnodes</h2>
      <ul class="cards">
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
        />
      </ul>
    </section>

    <div class="capture">
      <input
        v-model="capture"
        placeholder="+ capture …"
        @keydown.enter.exact.prevent="emit('submit-capture')"
      />
      <span class="hint">⏎ add a child</span>
    </div>
  </div>
</template>
