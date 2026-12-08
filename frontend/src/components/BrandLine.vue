<script setup>
// the header's brand cluster, every view but settings: the branding left
// — an optional named `title` slot may follow it (the tree's selected
// card fills it) — and the actions right: the view's own controls arrive
// via the default slot, then the classic | tree switch, the info button
// and the settings gear. `mode` says which side is active; clicking the
// other side is one `switch` event the view wires to its own path (home
// and tree flip the mode, a node page carries the node to the map).
// mousedown is prevented: a focused header button would hold the map's
// keys (ownsKeys), and costs nothing where no map listens.
defineProps({
  mode: { type: String, default: 'classic' },
})
const emit = defineEmits(['switch', 'go-settings', 'go-info'])
</script>

<template>
  <span class="brand">keeping-track</span>
  <slot name="title" />
  <div class="home-actions">
    <slot />
    <div class="segmented mode-switch" role="group" aria-label="display mode" @mousedown.prevent>
      <button
        class="seg"
        :class="{ active: mode === 'classic' }"
        :aria-pressed="mode === 'classic'"
        title="the roots as cards"
        @click="mode !== 'classic' && emit('switch')"
      >classic</button>
      <button
        class="seg"
        :class="{ active: mode === 'tree' }"
        :aria-pressed="mode === 'tree'"
        title="the forest as a map"
        @click="mode !== 'tree' && emit('switch')"
      >tree</button>
    </div>
    <button class="btn gear" title="what this app is about — the hotkeys" @click="emit('go-info')" @mousedown.prevent>ⓘ</button>
    <button class="btn gear" title="settings — the nodes folder lives here" @click="emit('go-settings')" @mousedown.prevent>⚙</button>
  </div>
</template>
