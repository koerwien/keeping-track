// Tab on the tree map walks the starred (pinned) notes: the map's own
// payload order, one star per press, and never an expansion. Pure policy —
// the view hands in the starred stems in payload order and the current
// selection, and gets back the stem to select next. Nothing here touches
// the DOM.

const wrap = (index, length) => ((index % length) + length) % length

// `direction` is a sign: forward (Tab) by default, reverse (Shift+Tab) when
// negative. With no star selected yet the walk starts at the first star
// forward and the last one backwards; the rotation then wraps cyclically.
export function nextStarred(stems, current, direction = 1) {
  if (!stems.length) return null
  const step = direction < 0 ? -1 : 1
  const index = stems.indexOf(current)
  if (index === -1) return step > 0 ? stems[0] : stems[stems.length - 1]
  return stems[wrap(index + step, stems.length)]
}
