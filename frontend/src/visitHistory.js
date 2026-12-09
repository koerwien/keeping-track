// The visit trail: an ordered list of stops with a cursor on the current
// one. A stop is a stem, or null for a home stop (⌂ is a place too). A
// new visit truncates the forward tail and appends; back and forward move
// the cursor; consecutive repeats are no visit, and the trail is capped.
// A saved stop never outlives its note — a dead one is pruned by the
// caller, which then walks on. The arithmetic here is pure, so tests pin
// it without an API.

export const VISIT_CAP = 100

// the trail as stored: the cursor clamped to the list, garbage stops
// dropped
export function normalizeTrail(trail) {
  const stems = Array.isArray(trail?.stems)
    ? trail.stems.filter((s) => s === null || typeof s === 'string')
    : []
  const cursor = Math.min(
    Math.max(Number(trail?.cursor) || 0, 0),
    Math.max(stems.length - 1, 0),
  )
  return { stems, cursor }
}

// the stop the cursor is on: a stem, null for home or for an empty trail
export function currentStop(trail) {
  return trail?.stems?.[trail?.cursor] ?? null
}

// a visit: the same stop twice in a row is no visit; a new one truncates
// the forward tail, appends and caps
export function pushStop(trail, stem) {
  if (currentStop(trail) === stem) return trail
  const stems = [...(trail?.stems ?? []).slice(0, (trail?.cursor ?? 0) + 1), stem]
  while (stems.length > VISIT_CAP) stems.shift()
  return { stems, cursor: stems.length - 1 }
}

// one stop back or forward: { trail, stem, moved }. `stem` is undefined
// when there is nowhere to step, null for a home stop.
export function stepTrail(trail, delta) {
  const cursor = (trail?.cursor ?? 0) + delta
  if (cursor < 0 || cursor >= (trail?.stems?.length ?? 0)) {
    return { trail, stem: undefined, moved: false }
  }
  return { trail: { stems: trail.stems, cursor }, stem: trail.stems[cursor], moved: true }
}

// every occurrence of a stop is dropped: it cannot come back. Entries
// removed before the cursor shift it back; the current one removed leaves
// the cursor on whatever slid into its place.
export function pruneStop(trail, stem) {
  const stems = []
  let cursor = trail?.cursor ?? 0
  for (let i = 0; i < (trail?.stems ?? []).length; i++) {
    const s = trail.stems[i]
    if (s === stem) {
      if (i < cursor) cursor--
    } else {
      stems.push(s)
    }
  }
  return { stems, cursor: Math.min(cursor, Math.max(stems.length - 1, 0)) }
}
