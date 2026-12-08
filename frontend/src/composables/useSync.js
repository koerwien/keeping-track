import { computed, ref } from 'vue'
import { api } from '../api'
import { loud } from '../loud'

// per-forest git sync: push is explicit, pull on startup. the settings
// page owns the buttons; nothing here runs on a timer — the backend's
// quiet automatic syncs (settle, close, shutdown) are gated by the
// auto_sync toggle and only surface through the sync status. a sync
// with no stored credentials comes back auth-required: the card asks
// for them, and saving one re-runs the sync.
export function useSync({ flushSave, flushViewState }) {
  const status = ref(null)
  const busy = ref(false)
  const message = ref('')
  const remote = ref('')
  const authRequired = ref(null)

  // the input is a draft: it drifts from the saved remote while the user
  // types, and the settings card shows its ✓ save / ✕ cancel only then
  const remoteDirty = computed(() => remote.value !== (status.value?.remote || ''))

  function resetRemote() {
    remote.value = status.value?.remote || ''
  }

  async function loadStatus() {
    const previous = status.value?.remote || ''
    status.value = await api.syncStatus()
    // an in-progress edit — the draft differs from the remote it was
    // loaded with — is never clobbered. an empty input is not an
    // edit: a fresh tab just never met the saved remote yet.
    if (remote.value === previous) remote.value = status.value.remote || ''
  }

  async function refresh() {
    try {
      await loadStatus()
    } catch (e) {
      message.value = e.message
    }
  }

  // a background-fetch event only changed `behind`: re-read the sync
  // state quietly, without touching the message or an edited draft
  async function refreshStatus() {
    try {
      await loadStatus()
    } catch {}
  }

  const saveRemote = loud(async () => {
    busy.value = true
    try {
      const result = await api.setSyncRemote(remote.value.trim() || null)
      status.value = result
      remote.value = result.remote || '' // the input snaps to what was saved
      message.value = result.has_remote ? 'remote saved' : 'remote cleared'
    } finally {
      busy.value = false
    }
  })

  async function runSync() {
    await flushSave() // never commit prose that is still in the textarea
    await flushViewState() // the map's session state rides the sync
    busy.value = true
    try {
      const result = await api.syncNow()
      status.value = result
      message.value = result.message || result.status
      authRequired.value = result.status === 'auth-required' ? result : null
    } finally {
      busy.value = false
    }
  }

  const syncNow = loud(runSync)

  // store the token in the OS keychain, then sync with it
  const saveCredential = loud(async (username, password) => {
    await api.saveCredential(username, password)
    authRequired.value = null
    await runSync()
  })

  // the reset discards everything the remote does not have; it confirms
  // the way a delete does — what goes, and that it cannot be undone
  function confirmReset() {
    const extra = status.value?.ahead
      ? '\n\nUnpushed commits go too.'
      : ''
    return confirm(
      'Reset the notes to the remote state?\n\n' +
        'Local changes are discarded, and new notes not on the remote go too.' +
        extra +
        '\n\nThis cannot be undone.'
    )
  }

  const resetNotes = loud(async () => {
    if (!confirmReset()) return
    busy.value = true
    try {
      const result = await api.resetNotes()
      status.value = result
      message.value = result.message || result.status
      authRequired.value = result.status === 'auth-required' ? result : null
    } finally {
      busy.value = false
    }
  })

  return {
    status,
    busy,
    message,
    remote,
    remoteDirty,
    authRequired,
    refresh,
    refreshStatus,
    saveRemote,
    resetRemote,
    syncNow,
    saveCredential,
    resetNotes,
  }
}
