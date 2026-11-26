<script setup>
// the settings page: the forest's location and every folder ever chosen
defineProps({
  nodesDir: { type: String, required: true },
  forests: { type: Array, required: true },
})
const emit = defineEmits(['leave', 'browse', 'switch-forest', 'remove-forest', 'open-dir'])
</script>

<template>
  <div>
    <header class="top">
      <div class="actions">
        <button class="btn" title="back to the forest" @click="emit('leave')">← back</button>
      </div>
      <span class="brand">settings</span>
    </header>
    <h2 class="settings-title">nodes folder</h2>
    <div class="nodes-dir">
      <span class="path-text" :title="nodesDir">{{ nodesDir }}</span>
      <button class="btn" title="walk the filesystem and choose a folder" @click="emit('browse')">
        choose
      </button>
    </div>
    <ul v-if="forests.length" class="forest-list">
      <li v-for="f in forests" :key="f.nodes_dir">
        <div class="forest-row" :class="{ current: f.nodes_dir === nodesDir }">
          <button
            class="forest-go"
            :title="f.last_position ? `resume at ${f.last_position}` : 'no position saved'"
            @click="emit('switch-forest', f.nodes_dir)"
          >
            <span class="forest-path">{{ f.nodes_dir }}</span>
            <span v-if="f.last_position" class="forest-pos">{{ f.last_position }}</span>
            <span v-else-if="f.nodes_dir === nodesDir" class="forest-pos">in use</span>
          </button>
          <button
            class="row-open"
            title="open this folder in the file manager"
            @click="emit('open-dir', f.nodes_dir)"
          >
            📂
          </button>
          <button
            class="row-del"
            title="forget this folder — your files stay untouched"
            @click="emit('remove-forest', f.nodes_dir)"
          >
            ✕
          </button>
        </div>
      </li>
    </ul>
    <p class="settings-hint">
      Every folder you have ever chosen, each remembering its own last
      position — pick one to switch. <b>choose</b> walks the real
      filesystem for anything new.
    </p>
  </div>
</template>
