<script setup>
// the git row on the settings page: one remote per forest, and one
// explicit push. settings.json itself stays local and is never committed.
import InfoTip from '../InfoTip.vue'

defineProps({
  status: { type: Object, default: null },
  busy: { type: Boolean, default: false },
  message: { type: String, default: '' },
  remote: { type: String, default: '' },
})
const emit = defineEmits(['update:remote', 'save-remote', 'sync-now'])
</script>

<template>
  <div class="sync-settings">
    <hr class="settings-sep" />
    <div class="setting-row">
      <span class="setting-text">
        Git remote
        <InfoTip>
          Each forest can have its own remote — or none at all. The URL is
          remembered in the local <b>settings.json</b>; the forest's git
          repo holds only the notes. Leave it empty to keep this forest
          local.
        </InfoTip>
      </span>
      <div class="sync-actions">
        <input
          class="remote-input"
          :value="remote"
          placeholder="no remote — notes stay local"
          spellcheck="false"
          @input="emit('update:remote', $event.target.value)"
        />
        <button class="btn" :disabled="busy" @click="emit('save-remote')">save</button>
      </div>
    </div>

    <hr class="settings-sep" />
    <div class="setting-row">
      <span class="setting-text">
        Push and pull
        <InfoTip>
          Nothing is pushed until you press here: one batch of edits makes
          one commit. Remote changes are also pulled on startup; a
          conflict stops the sync and asks for a terminal instead of
          overwriting notes.
        </InfoTip>
      </span>
      <button
        class="btn"
        :disabled="busy || !status?.has_remote"
        :title="status?.has_remote ? 'commit local notes, pull, then push' : 'set a remote first'"
        @click="emit('sync-now')"
      >{{ busy ? 'working …' : '⇅ sync now' }}</button>
    </div>

    <div v-if="status?.has_remote || message" class="sync-state">
      <template v-if="status?.has_remote">
        <span v-if="status.branch">{{ status.branch }}</span>
        <span v-if="status.dirty">local notes changed</span>
        <span v-if="status.ahead">{{ status.ahead }} to push</span>
        <span v-if="status.behind">{{ status.behind }} to pull</span>
      </template>
      <span v-if="message">{{ message }}</span>
    </div>

    <hr class="settings-sep" />
  </div>
</template>
