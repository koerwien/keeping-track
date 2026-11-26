import { ref } from 'vue'
import { api } from '../api'

// the prose save: debounced on input, then flushed on navigation. the
// server is asked what a save would do first: renames cascade silently,
// deletions need the same confirm as the delete button
export function useProseSave(node) {
  const dirty = ref(false)
  let lastSavedProse = ''
  let saveTimer = null

  function markSaved(prose) {
    lastSavedProse = prose
  }

  function onProseInput() {
    dirty.value = true
    clearTimeout(saveTimer)
    saveTimer = setTimeout(flushSave, 700)
  }

  async function flushSave() {
    clearTimeout(saveTimer)
    if (!dirty.value || !node.value || !node.value.exists) return
    const plan = await api.previewDiff(node.value.stem, node.value.prose)
    if (plan.deletions.length) {
      // the removed nodes' stems are known from the last server read
      const byName = new Map(node.value.children.map((c) => [c.name, c.stem]))
      const sizes = await Promise.all(
        plan.deletions.map((n) =>
          byName.has(n) ? api.size(byName.get(n)).then((r) => r.size) : 1
        )
      )
      const total = sizes.reduce((a, b) => a + b, 0)
      const withSubtrees =
        total > plan.deletions.length
          ? ` Together with their subtrees that is ${total} nodes.`
          : ''
      const msg =
        `You removed the subnode line(s): ${plan.deletions.join(', ')}.` +
        withSubtrees + '\n\n' +
        'Those nodes and their whole subtrees will be deleted permanently. Proceed?'
      if (!confirm(msg)) {
        node.value.prose = lastSavedProse // put the lines back
        dirty.value = false
        return
      }
    }
    dirty.value = false
    // the PUT returns the parsed node — the ghost appears instantly,
    // without waiting for the websocket push
    const data = await api.saveProse(node.value.stem, node.value.prose)
    lastSavedProse = data.prose
    if (!dirty.value) node.value = data
  }

  return { dirty, markSaved, onProseInput, flushSave }
}
