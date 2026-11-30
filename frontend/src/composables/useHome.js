import { ref } from 'vue'
import { api } from '../api'
import { loud } from '../loud'

// the home view's data: the roots, the orphans (unreferenced files from
// external edits), and the two orphan actions
export function useHome(nodesDir) {
  const roots = ref([]) // home list
  const pinned = ref([]) // pinned notes, in pin order
  const orphans = ref([]) // unreferenced files (external-edit leftovers)

  async function refreshHome() {
    const home = await api.home()
    roots.value = home.roots
    nodesDir.value = home.nodes_dir
    pinned.value = (await api.pinned()).pinned
    orphans.value = (await api.orphans()).orphans
  }

  const sweep = loud(async () => {
    if (!orphans.value.length) return
    const msg =
      `Sweep ${orphans.value.length} orphan file(s)?\n\n` +
      orphans.value.join('\n') +
      '\n\nOrphans are files nothing in the tree reaches — usually ' +
      'leftovers from edits made outside the app. This cannot be undone.'
    if (!confirm(msg)) return
    await api.sweep()
    await refreshHome()
  })

  const promoteOrphan = loud(async (name) => {
    // escape the underscores — the raw text becomes one root name,
    // the file's content untouched
    await api.promoteOrphan(name)
    await refreshHome()
  })

  return { roots, pinned, orphans, refreshHome, sweep, promoteOrphan }
}
