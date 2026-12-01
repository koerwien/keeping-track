import { ref } from 'vue'
import { api } from '../api'
import { loud } from '../loud'

// per-forest git sync: push is explicit, pull happens on startup. the
// settings page owns the buttons; nothing here runs on a timer. a sync
// with no stored credentials comes back auth-required: the card asks
// for them, and saving one re-runs the sync.
export function useSync({ flushSave }) {
  const status = ref(null)
  const busy = ref(false)
  const message = ref('')
  const remote = ref('')
  const authRequired = ref(null)

  async function refresh() {
    try {
      status.value = await api.syncStatus()
      remote.value = status.value.remote || ''
    } catch (e) {
      message.value = e.message
    }
  }

  const saveRemote = loud(async () => {
    busy.value = true
    try {
      const result = await api.setSyncRemote(remote.value.trim() || null)
      status.value = result
      message.value = result.has_remote ? 'remote saved' : 'remote cleared'
    } finally {
      busy.value = false
    }
  })

  async function runSync() {
    await flushSave() // never commit prose that is still in the textarea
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

  return {
    status,
    busy,
    message,
    remote,
    authRequired,
    refresh,
    saveRemote,
    syncNow,
    saveCredential,
  }
}
