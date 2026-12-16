// The tree map's edits: add a child or a root, rename in place, re-parent by
// drag, delete a card, and the header's two bulk actions. Each writes
// through the API and re-reads the map, and the two that cascade a stem
// keep `repointing` set so the broadcast's refresh cannot mistake the old
// stem's absence for a deletion (the reader is App's refresh).
import { ref } from 'vue'
import { api } from '../api'
import { loud } from '../loud'
import { followMovedStem } from '../graph/reparent'
import { archiveDoneChildren, deleteArchivedChildren } from '../bulkStatus'

export function useTreeMapActions({
  node,
  expanded,
  selectedStem,
  forestNodes,
  setNode,
  refreshForest,
  flushSave,
  dirty,
  confirmDelete,
}) {
  // A rename or re-parent cascades the open box's stem. While such a request
  // is in flight the old stem is absent from the refreshed map, so a
  // broadcast's refresh must not read that absence as a deletion and close
  // the box — the action re-points it when it lands. Counted, so two
  // overlapping actions cannot clear the guard too early.
  const repointing = ref(0)

  // the expanded card's one-line input; child, then re-read the parent.
  // An optional onDone runs once the child has landed — the view's plus
  // key uses it to return a card it expanded to where it was
  const addChild = loud(async ({ parent, name, onDone }) => {
    const title = name.trim()
    if (!title) return
    await flushSave() // pending prose first; capture appends to the parent
    await api.capture(parent, title, null) // existing sanctioned write
    await refreshForest()
    if (node.value?.stem === parent) setNode(await api.node(parent))
    await onDone?.()
  })

  const addRoot = loud(async (name) => {
    const title = name.trim()
    if (!title) return
    await flushSave()
    await api.capture(null, title, null) // existing root capture
    await refreshForest()
  })

  // the header carries the classic status row's two bulk actions, aimed at
  // the selected node. Same shared operations, same wording; the delete
  // rewrites dash lines, so pending prose is flushed first — the broadcast
  // then re-reads the map (and any open box) on its own.
  const archiveDoneInTree = loud(async (stem) => {
    if ((await archiveDoneChildren(stem)).length) await refreshForest()
  })

  const deleteArchivedInTree = loud(async (stem) => {
    await flushSave()
    if (await deleteArchivedChildren(stem)) await refreshForest()
  })

  // Ctrl/⌘-drag: the moved subtree cascades to a new lineage. Refresh the
  // forest first, then let an open box follow to its new stem (or reload in
  // place) so its prose never lags the dash-line rewrite.
  const reparentNode = loud(async ({ stem, parent }) => {
    await flushSave()
    // a ghost's move to the root level has no prose to hold its dash line —
    // the move endpoint refuses it — so a band drop materializes the ghost
    // first, the ghost rule as everywhere, and the move renames the file
    // to the root stem
    if (forestNodes.value.some((n) => n.stem === stem && n.ghost)) {
      await api.resolve(stem)
    }
    const expandedBefore = node.value?.stem ?? null
    repointing.value += 1
    try {
      const { stem: newStem } = await api.move(stem, parent)
      const expandedAfter = followMovedStem(expandedBefore, stem, newStem)
      await refreshForest()
      // the selection follows the move too: any selected card inside the
      // moved subtree takes its new stem, the same walk the open box takes
      const selectedAfter = followMovedStem(selectedStem.value, stem, newStem)
      if (selectedAfter) selectedStem.value = selectedAfter
      if (!expandedAfter) return
      const data = await api.node(expandedAfter)
      if (data.exists) setNode(data)
      else {
        expanded.value = false // the box closes with the vanished stem
        node.value = null
      }
    } finally {
      repointing.value -= 1
    }
  })

  // the expanded node's title, edited in place: a rename cascades stems, so
  // the map refreshes and the open box follows to the new stem
  const renameTreeNode = loud(async ({ stem, name }) => {
    const title = name.trim()
    if (!title) return
    await flushSave() // pending prose first; the rename rewrites the parent's line
    repointing.value += 1
    try {
      const { stem: newStem } = await api.rename(stem, title)
      // the box follows the lineage swap — a descendant's box included
      const boxAfter = followMovedStem(node.value?.stem ?? null, stem, newStem)
      await refreshForest()
      // the selection follows the rename too, the same walk the box takes
      const selectedAfter = followMovedStem(selectedStem.value, stem, newStem)
      if (selectedAfter) selectedStem.value = selectedAfter
      if (!boxAfter || dirty.value) return
      setNode(await api.node(boxAfter))
    } finally {
      repointing.value -= 1
    }
  })

  // a card's ✕: the same confirm as a classic card, then the map re-reads
  const delTreeNode = loud(async (target) => {
    if (!(await confirmDelete(target))) return // one home for delete confirms
    const boxStem = node.value?.stem ?? null
    const restoreStem = boxStem && boxStem !== target.stem ? boxStem : null
    await flushSave() // pending prose first
    await api.remove(target.stem)
    await refreshForest()
    if (boxStem === target.stem) {
      node.value = null // the box's node is gone
      expanded.value = false // the box closes with it
    }
    if (restoreStem) {
      try {
        setNode(await api.node(restoreStem))
      } catch {}
    }
    target.onDeleted?.() // tree selection follows to the parent
  })

  return {
    repointing,
    addChild,
    addRoot,
    archiveDoneInTree,
    deleteArchivedInTree,
    reparentNode,
    renameTreeNode,
    delTreeNode,
  }
}
