// The pinned section's disambiguation suffixes: two pinned cards can
// share a title from different subtrees, and the card shows only the
// title. Pure policy — the pinned list in, one suffix per stem out: an
// empty string when the title is unique (the card stays as it is), the
// shortest chain of ancestor names that separates the twins otherwise.
// Sibling names are unique, so the parent name alone disambiguates when
// the parents differ; when even they collide the chain grows. The full
// path on hover lives on NodeCard's card-name title; nothing here
// touches the DOM.

// the last `depth` names of every chain, all different?
function distinct(chains, depth) {
  const seen = new Set()
  for (const chain of chains) {
    const key = chain.slice(-depth).join('\u0000')
    if (seen.has(key)) return false
    seen.add(key)
  }
  return true
}

export function pinnedSuffixes(pinned) {
  const byName = new Map()
  for (const p of pinned) {
    if (!byName.has(p.name)) byName.set(p.name, [])
    byName.get(p.name).push(p)
  }
  const suffixes = new Map()
  for (const group of byName.values()) {
    if (group.length === 1) {
      suffixes.set(group[0].stem, '')
      continue
    }
    // each twin's ancestor names, nearest last; a card without a path
    // contributes none and so earns no suffix
    const ancestors = group.map((p) => (p.path ?? []).slice(0, -1))
    const maxDepth = Math.max(0, ...ancestors.map((a) => a.length))
    // identical stems cannot happen, so the full chains always separate
    // the twins — the loop's bound is a floor, not the answer
    let depth = maxDepth
    for (let k = 1; k < maxDepth; k++) {
      if (distinct(ancestors, k)) {
        depth = k
        break
      }
    }
    for (let i = 0; i < group.length; i++) {
      suffixes.set(group[i].stem, ancestors[i].slice(-depth).join(' / '))
    }
  }
  return suffixes
}
