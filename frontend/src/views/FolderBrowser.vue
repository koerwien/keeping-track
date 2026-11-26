<script setup>
// the folder browser: a backend-driven walk of the real filesystem
defineProps({
  browse: { type: Object, required: true },
})
const emit = defineEmits(['close', 'up', 'to', 'choose'])
</script>

<template>
  <div class="modal-veil" @click.self="emit('close')">
    <div class="browser">
      <header class="browser-top">
        <button
          class="btn"
          title="up one level"
          :disabled="!browse.parent"
          @click="emit('up')"
        >
          ↑ up
        </button>
        <span class="browser-path" :title="browse.dir">{{ browse.dir }}</span>
      </header>
      <ul class="browser-list">
        <li v-for="d in browse.dirs" :key="d">
          <button class="browser-row" :title="d" @click="emit('to', browse.dir + '/' + d)">
            {{ d }}/
          </button>
        </li>
        <li v-if="!browse.dirs.length" class="browser-empty">no subfolders here</li>
      </ul>
      <footer class="browser-foot">
        <button class="btn" @click="emit('close')">cancel</button>
        <button class="btn" title="make this folder the nodes folder" @click="emit('choose')">
          choose this folder
        </button>
      </footer>
    </div>
  </div>
</template>
