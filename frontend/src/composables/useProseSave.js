import { ref } from 'vue'
import { api } from '../api'

// the prose save: debounced on input, then flushed on navigation. the
// server is asked what a save would do first: renames cascade silently,
// deletions need the same confirm as the delete button, and a note
// deleted elsewhere while open is asked about — restore or discard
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
    if (!dirty.value || !node.value) return
    const stem = node.value.stem
    const prose = node.value.prose
    const plan = await api.previewDiff(stem, prose)
    if (!plan.exists) {
      // the note is gone — deleted or renamed elsewhere while this tab
      // had it open: ask, never guess. restore materializes it with
      // the prose typed here; cancel discards that prose.
      if (
        !confirm(
          'This note no longer exists — it was deleted or renamed in another view.\n\n' +
            'Restore it here with the prose you typed?\n\n' +
            'Cancel discards that prose.'
        )
      ) {
        if (node.value?.stem === stem) node.value.prose = ''
        dirty.value = false
        return
      }
      await api.resolve(stem)
    } else if (plan.deletions.length) {
      // the removed nodes' stems are known from the last server read; a
      // ghost keeps no file, so its line is just the scratch — deleting
      // one needs no confirm (the server's delete is a no-op on it)
      const children = new Map(node.value.children.map((c) => [c.name, c]))
      const deletions = plan.deletions.filter(
        (name) => children.get(name)?.exists !== false
      )
      const sizes = await Promise.all(
        deletions.map((n) =>
          children.has(n) ? api.size(children.get(n).stem).then((r) => r.size) : 1
        )
      )
      const total = sizes.reduce((a, b) => a + b, 0)
      const withSubtrees =
        total > deletions.length
          ? ` Together with their subtrees that is ${total} nodes.`
          : ''
      const msg =
        `You removed the subnode line(s): ${deletions.join(', ')}.` +
        withSubtrees + '\n\n' +
        'Those nodes and their whole subtrees will be deleted permanently. Proceed?'
      if (deletions.length && !confirm(msg)) {
        if (node.value?.stem === stem) node.value.prose = lastSavedProse // put the lines back
        dirty.value = false
        return
      }
    }
    dirty.value = false
    // the (stem, prose) pair was captured at entry: navigation meanwhile
    // must never redirect the save onto another node, and the PUT's
    // parsed node must never clobber the node the user has since opened
    const data = await api.saveProse(stem, prose)
    lastSavedProse = data.prose
    if (!dirty.value && node.value?.stem === stem) node.value = data
  }

  return { dirty, markSaved, onProseInput, flushSave }
}
