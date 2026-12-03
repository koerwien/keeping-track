import { api } from '../api'
import { loud } from '../loud'
import { nextStatus, previousStatus } from '../status'

// edits to the tree: delete (with the subtree-count confirm), rename,
// move, and status. every action throws on failure into the caller's
// loud wrappers
export function useTreeActions({
  node,
  setNode,
  refreshHome,
  flushSave,
  openStem,
  goHome,
}) {
  // how big the subtree is that a delete would take too
  async function subtreeWarning(stem) {
    const { size } = await api.size(stem)
    if (size < 2) return ''
    const rest = size - 1
    return (
      `\n\nIts subtree holds ${rest} more node${rest === 1 ? '' : 's'}` +
      ' — they go too.'
    )
  }

  // every delete confirms the same way: the target's name, what goes
  // with it, and that it cannot be undone
  async function confirmDelete(target, detail = '') {
    const extra = await subtreeWarning(target.stem)
    const lead = detail ? `${detail} ` : ''
    return confirm(
      `Delete “${target.name}”?${extra}\n\n${lead}This cannot be undone.`
    )
  }

  const del = loud(async () => {
    const n = node.value
    if (
      !(await confirmDelete(
        n,
        'Its file, its dash line here, and every subnode file below it are removed.'
      ))
    )
      return
    await api.remove(n.stem)
    if (n.parent) openStem(n.parent)
    else goHome()
  })

  const renameNode = loud(async () => {
    const n = node.value
    const name = prompt('New name', n.name)
    if (!name || !name.trim() || name.trim() === n.name) return
    // the rename cascades through descendant filenames; navigate to the new stem
    const { stem } = await api.rename(n.stem, name.trim())
    await openStem(stem)
  })

  const moveToRoot = loud(async () => {
    const n = node.value
    if (!n.parent) return
    // the move cascades through descendant filenames; stay on the node
    await flushSave()
    const { stem } = await api.move(n.stem, null)
    setNode(await api.node(stem))
  })

  const mergeIntoParent = loud(async () => {
    const n = node.value
    if (!n.parent) return
    const parentName = n.crumbs[n.crumbs.length - 2].name
    // the merge drops the node's status: the parent keeps its own
    const statusNote = n.status
      ? '\n\nIts status goes — the parent keeps its own.'
      : ''
    if (
      !confirm(
        `Merge “${n.name}” into “${parentName}”?` +
          '\n\nIts text joins the parent and its subnodes follow.' +
          statusNote +
          '\n\nThis cannot be undone.'
      )
    )
      return
    // the merge reads this node's file — pending prose edits land first
    await flushSave()
    const { parent } = await api.merge(n.stem)
    openStem(parent)
  })

  const delChild = loud(async (child) => {
    if (!(await confirmDelete(child))) return
    // the scratch edits THIS node's prose — save pending edits first
    await flushSave()
    await api.remove(child.stem)
    setNode(await api.node(node.value.stem))
  })

  const delRoot = loud(async (root) => {
    if (!(await confirmDelete(root))) return
    await api.remove(root.stem)
    await refreshHome()
  })

  const setStatus = loud(async (s) => {
    setNode(await api.setStatus(node.value.stem, s))
  })

  // card status chip: click rotates todo → doing → done → archived → todo
  const rotateStatus = loud(async (c) => {
    const next = nextStatus(c.status)
    c.status = next // optimistic — trivial PATCH, and the push reconciles anyway
    await api.setStatus(c.stem, next)
  })

  // right-click walks the chip back. todo has no reverse step: its only
  // predecessor would be archived, which is forward-only.
  const rotateStatusBack = loud(async (c) => {
    const previous = previousStatus(c.status)
    if (!previous) return
    c.status = previous // the same optimistic flow as the forward click
    await api.setStatus(c.stem, previous)
  })

  // status row: archive every done child in one click — direct children
  // only, no cascade down the tree
  const archiveDone = loud(async () => {
    const { stems } = await api.archiveDone(node.value.stem)
    if (stems.length) setNode(await api.node(node.value.stem))
  })

  // status row: delete every archived child — each one's whole subtree
  // goes, so it confirms the same way a single delete does. The
  // archived list comes from the server: the view preference may hide
  // these children from the payloads
  const deleteArchived = loud(async () => {
    const archived = await api.archived(node.value.stem)
    if (!archived.length) return
    const total = archived.reduce((sum, c) => sum + c.size, 0)
    const rest = total - archived.length
    const extra =
      rest > 0
        ? `\n\nTheir subtrees hold ${rest} more node${rest === 1 ? '' : 's'} — they go too.`
        : ''
    const label =
      archived.length === 1 ? `“${archived[0].name}”` : `${archived.length} archived nodes`
    if (!confirm(`Delete ${label}?${extra}\n\nThis cannot be undone.`)) return
    const { deleted } = await api.deleteArchived(node.value.stem)
    if (deleted) setNode(await api.node(node.value.stem))
  })

  return { del, renameNode, moveToRoot, mergeIntoParent, delChild, delRoot, setStatus, rotateStatus, rotateStatusBack, archiveDone, deleteArchived, confirmDelete }
}
