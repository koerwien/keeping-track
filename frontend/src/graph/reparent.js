// Re-parenting on the tree map: which cards may receive a dragged node,
// and where an open node's stem lands after the move cascades.

// A drag can land on any materialized node outside the dragged subtree.
// Ghosts have no file to become a parent, and the current parent is a
// no-op. Moving under a further ancestor is a real move and stays valid.
export function canReparent(nodes, sourceStem, targetStem) {
  const byStem = new Map(nodes.map((n) => [n.stem, n]))
  const source = byStem.get(sourceStem)
  const target = byStem.get(targetStem)
  if (!source || !target || source.ghost || target.ghost) return false
  if (target.stem === source.stem || target.stem === source.parent) return false
  let parent = target.parent
  while (parent) {
    if (parent === source.stem) return false
    parent = byStem.get(parent)?.parent ?? null
  }
  return true
}

// The moved subtree's files cascade to the new stem; an open node in that
// subtree keeps its place by swapping the old lineage for the new.
export function followMovedStem(stem, oldStem, newStem) {
  if (!stem) return null
  if (stem === oldStem) return newStem
  if (stem.startsWith(`${oldStem}_`)) return newStem + stem.slice(oldStem.length)
  return stem
}
