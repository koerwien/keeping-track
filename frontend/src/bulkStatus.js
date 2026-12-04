// The two bulk status operations on a node's direct children. The classic
// status row and the tree map's header ask the same thing of the same
// endpoint, so the request, the confirm and its wording live here once;
// each view only decides what to re-read afterwards.
import { api } from './api'

// turn every done direct child into archived — no cascade down the tree.
// Returns the stems that changed.
export async function archiveDoneChildren(stem) {
  const { stems } = await api.archiveDone(stem)
  return stems
}

// delete every archived direct child — each one's whole subtree goes, so
// the confirm names what goes with it. The archived list comes from the
// server: the view preference may hide these children from the payloads.
// Returns the number of files removed (0 when the user cancels).
export async function deleteArchivedChildren(stem) {
  const archived = await api.archived(stem)
  if (!archived.length) return 0
  const total = archived.reduce((sum, c) => sum + c.size, 0)
  const rest = total - archived.length
  const extra =
    rest > 0
      ? `\n\nTheir subtrees hold ${rest} more node${rest === 1 ? '' : 's'} — they go too.`
      : ''
  const label =
    archived.length === 1 ? `“${archived[0].name}”` : `${archived.length} archived nodes`
  if (!confirm(`Delete ${label}?${extra}\n\nThis cannot be undone.`)) return 0
  const { deleted } = await api.deleteArchived(stem)
  return deleted
}
