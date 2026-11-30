<script setup>
// the settings page: the forest's location, every folder ever chosen,
// and the view preferences
defineProps({
  nodesDir: { type: String, required: true },
  forests: { type: Array, required: true },
  hideArchived: { type: Boolean, default: false },
  captureTodo: { type: Boolean, default: false },
})
const emit = defineEmits([
  'leave',
  'browse',
  'switch-forest',
  'remove-forest',
  'open-dir',
  'toggle-hide-archived',
  'toggle-capture-todo',
])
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

    <hr class="settings-sep" />

    <h2 class="settings-title">archived children</h2>
    <div class="setting-row">
      <span class="setting-text">hide archived children</span>
      <button
        class="switch"
        :class="{ active: hideArchived }"
        role="switch"
        :aria-checked="hideArchived"
        :title="hideArchived ? 'show archived children again' : 'hide archived children from the bullets and the cards'"
        @click="emit('toggle-hide-archived')"
      >
        <span class="knob"></span>
      </button>
    </div>
    <p class="settings-hint">
      A view of the current forest: hidden children stay in their files,
      and <b>delete archived</b> on a node page still reaches them.
    </p>
    <hr class="settings-sep" />

    <h2 class="settings-title">capture</h2>
    <div class="setting-row">
      <span class="setting-text">new children are todo</span>
      <button
        class="switch"
        :class="{ active: captureTodo }"
        role="switch"
        :aria-checked="captureTodo"
        :title="captureTodo ? 'capturing creates a todo child — ⇧⏎ for an unwritten note' : 'capturing creates an unwritten child — ⇧⏎ for a todo'"
        @click="emit('toggle-capture-todo')"
      >
        <span class="knob"></span>
      </button>
    </div>
    <p class="settings-hint">
      The capture keys follow this: ⏎ creates the default child, ⇧⏎ the
      other kind. New roots always start without a status.
    </p>
    <hr class="settings-sep" />

    <h2 class="settings-title">backup</h2>
    <div class="setting-row">
      <span class="setting-text">the notes as one zip</span>
      <a
        class="btn"
        href="/api/zip"
        download
        title="every note in this forest as one zip — a backup copy, or a corpus to share"
      >⤓ zip</a>
    </div>
    <p class="settings-hint">
      Every note in the current forest, orphans included — the browser
      downloads it, ready to archive or to attach to an email.
    </p>
  </div>
</template>
