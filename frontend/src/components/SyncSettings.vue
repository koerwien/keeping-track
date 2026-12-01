<script setup>
// the git row on the settings page: one remote per forest, and one
// explicit push. settings.json itself stays local and is never committed.
// a sync that comes back auth-required opens the credential form here —
// the token goes to the OS keychain, never into a file.
import { computed, ref } from 'vue'
import InfoTip from '../InfoTip.vue'

const props = defineProps({
  status: { type: Object, default: null },
  busy: { type: Boolean, default: false },
  message: { type: String, default: '' },
  remote: { type: String, default: '' },
  remoteDirty: { type: Boolean, default: false },
  authRequired: { type: Object, default: null },
  autoSync: { type: Boolean, default: true },
})
const emit = defineEmits(['update:remote', 'save-remote', 'reset-remote', 'sync-now', 'save-credential', 'reset-notes', 'toggle-auto-sync'])

// the button's tooltip says what this sync will do: a dirty forest gets
// its notes committed; a behind forest pulls the remote's commits
const syncTitle = computed(() => {
  const status = props.status
  if (!status?.has_remote) return 'save a remote first'
  const parts = []
  if (status.dirty) parts.push('commit local notes')
  if (status.behind) parts.push(`pull ${status.behind} remote commit(s)`)
  if (!parts.length) parts.push('pull remote notes')
  return parts.join(', ') + ', then push'
})

const credentialUsername = ref('')
const credentialToken = ref('')

function submitCredential() {
  const username = credentialUsername.value.trim()
  if (!username || !credentialToken.value) return
  emit('save-credential', username, credentialToken.value)
  credentialUsername.value = ''
  credentialToken.value = ''
}
</script>

<template>
  <div class="sync-settings">
    <hr class="settings-sep" />
    <div class="setting-row">
      <span class="setting-text">
        Git sync
        <InfoTip>
          Each forest can have its own remote — or none at all. The URL is
          remembered in the local <b>settings.json</b>; the forest's git
          repo holds only the notes. Nothing is pushed until you press
          sync: one batch of edits makes one commit. Remote changes are
          also pulled on startup; a conflict stops and asks for a
          terminal instead of overwriting notes. Reset discards local
          changes and matches the remote instead.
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
        <button
          v-if="remoteDirty"
          class="btn confirm"
          :disabled="busy"
          title="remember this remote — leave it empty to keep the forest local"
          @click="emit('save-remote')"
        >✓</button>
        <button
          v-if="remoteDirty"
          class="btn danger"
          :disabled="busy"
          title="undo this edit — the saved remote returns to the input"
          @click="emit('reset-remote')"
        >✕</button>
        <button
          v-if="status?.dirty || status?.behind"
          class="btn"
          :class="{ 'sync-due': status?.behind }"
          :disabled="busy || !status?.has_remote"
          :title="syncTitle"
          @click="emit('sync-now')"
        >{{ busy ? 'working …' : status?.behind ? `⇅ sync (${status.behind} to pull)` : '⇅ sync now' }}</button>
        <button
          v-if="status?.dirty || status?.behind"
          class="btn danger"
          :disabled="busy"
          title="discard local changes and reset the notes to the remote state"
          @click="emit('reset-notes')"
        >⟲ reset</button>
      </div>
    </div>

    <div v-if="authRequired" class="credential-form">
      <span class="credential-hint">
        {{ authRequired.host }} needs a login before syncing. Enter your
        username and a <b>personal access token</b> — GitHub no longer
        accepts the account password, and a 2FA code is never asked here.
        The token is stored in the OS keychain.
      </span>
      <div class="sync-actions">
        <input
          class="remote-input"
          v-model="credentialUsername"
          placeholder="username"
          spellcheck="false"
          autocomplete="off"
        />
        <input
          class="remote-input"
          v-model="credentialToken"
          type="password"
          placeholder="personal access token"
          autocomplete="off"
          @keyup.enter="submitCredential"
        />
        <button
          class="btn"
          :disabled="busy || !credentialUsername.trim() || !credentialToken"
          title="store the token in the OS keychain, then sync"
          @click="submitCredential"
        >store &amp; sync</button>
      </div>
    </div>

    <div v-if="status?.has_remote || message" class="sync-state">
      <template v-if="status?.has_remote">
        <span v-if="status.branch">{{ status.branch }}</span>
        <span v-if="status.dirty">local notes changed</span>
        <span v-if="status.ahead">{{ status.ahead }} to push</span>
        <span v-if="status.behind" class="sync-behind">
          {{ status.behind }} new on the remote — sync to pull
        </span>
      </template>
      <span v-if="message && !status?.dirty && !status?.behind">{{ message }}</span>
      <span v-if="status?.auto?.status === 'error'">auto · {{ status.auto.message }}</span>
    </div>

    <div class="setting-row auto-sync-row">
      <span class="setting-text">
        Automatic syncs
        <InfoTip>
          When on, the forest syncs quietly by itself: a few minutes
          after the last edit, when you switch forests or the last
          browser tab leaves, and when the app shuts down. Nothing
          alerts — failures and conflicts surface here.
        </InfoTip>
      </span>
      <button
        class="switch"
        :class="{ active: autoSync }"
        role="switch"
        :aria-checked="autoSync"
        :title="autoSync ? 'quiet automatic syncs are on — turn off to sync only by hand' : 'quiet automatic syncs are off — sync now and startup pulls only'"
        @click="emit('toggle-auto-sync')"
      >
        <span class="knob"></span>
      </button>
    </div>

    <hr class="settings-sep" />
  </div>
</template>
