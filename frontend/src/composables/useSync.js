import { ref } from 'vue'
import { api } from '../api'
import { loud } from '../loud'

// per-forest git sync: push is explicit, pull happens on startup. the
// settings page owns the buttons; nothing here runs on a timer.
export function useSync({ flushSave }) {
  const status = ref(null)
  const busy = ref(false)
  const message = ref('')
  const remote = ref('')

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

  const syncNow = loud(async () => {
    await flushSave() // never commit prose that is still in the textarea
    busy.value = true
    try {
      const result = await api.syncNow()
      status.value = result
      message.value = result.message || result.status
    } finally {
      busy.value = false
    }
  })

  return { status, busy, message, remote, refresh, saveRemote, syncNow }
}
