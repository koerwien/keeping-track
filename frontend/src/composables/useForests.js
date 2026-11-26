import { ref } from 'vue'
import { api } from '../api'
import { loud } from '../loud'

// the forest's location and the settings page's state: every chosen
// folder, the folder browser, and the switching logic. switchToForest is
// raw (returns true, throws on failure) so the caller can append the
// navigation tail; removeForest is loud on its own
export function useForests() {
  const nodesDir = ref('') // the forest's location (display, settings page)
  const forests = ref([]) // every forest ever chosen: {nodes_dir, last_position}
  const browse = ref(null) // the folder browser modal: {dir, parent, dirs} | null
  const dirSwitched = ref(false) // a forest switch invalidates the return position

  async function refreshForests() {
    const state = await api.state()
    forests.value = state.forests
    nodesDir.value = state.nodes_dir
  }

  async function openBrowser() {
    // the backend decides where the walk starts: the current forest
    browse.value = await api.browse()
  }

  async function browseTo(dir) {
    browse.value = await api.browse(dir)
  }

  async function browseUp() {
    if (browse.value.parent) browse.value = await api.browse(browse.value.parent)
  }

  async function switchToForest(dir) {
    if (dir !== nodesDir.value) {
      try {
        const res = await api.setNodesDir(dir)
        dirSwitched.value = true // back now restores the NEW forest's own position
        nodesDir.value = res.dir
      } finally {
        await refreshForests() // the list follows, failure or not
      }
    }
    return true
  }

  const removeForest = loud(async (dir) => {
    // forgets the list entry only — the files on disk stay untouched
    await api.removeForest(dir)
    await refreshForests()
  })

  return {
    nodesDir,
    forests,
    browse,
    dirSwitched,
    refreshForests,
    openBrowser,
    browseTo,
    browseUp,
    switchToForest,
    removeForest,
  }
}
