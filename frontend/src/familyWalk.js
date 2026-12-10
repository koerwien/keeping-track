// Which card a key press selects: the node page's family panel and the home
// view's card walk (pinned and roots as one set). Both are wrapping grids, so
// "down" means the card below in the same column and "up" past the first row
// leaves the list — or the panel; down from the last row enters the capture
// input, and lastRowEntry is the way back. The DOM lives in useFamilyPanel
// and useHomeWalk; this is only the arithmetic, so it can be pinned by tests.
//
// Cards are `{ index, top }` where `top` is the card's offsetTop: cards whose
// tops are within 2px are one visual row.

// the cards grouped into their visual rows, in DOM order
export function groupCards(cards) {
  const rows = []
  let top = null
  for (const card of cards) {
    if (top === null || Math.abs(card.top - top) > 2) {
      rows.push([])
      top = card.top
    }
    rows[rows.length - 1].push(card.index)
  }
  return rows
}

// One vertical step: 'up' leaves the list (the caller closes the panel or
// navigates), null means the walk stays put, and `{ index }` is the card to
// select. Down from nowhere enters at the first card; down on the last row
// stays; up from the first row leaves.
export function verticalStep(rows, current, dir) {
  const flat = rows.flat()
  if (!flat.length) return dir < 0 ? 'up' : null
  if (!flat.includes(current)) return dir < 0 ? 'up' : { index: flat[0] }
  let row = 0
  let col = 0
  rows.forEach((cards, i) => {
    const at = cards.indexOf(current)
    if (at >= 0) {
      row = i
      col = at
    }
  })
  if (dir < 0 && row === 0) return 'up'
  if (dir > 0 && row === rows.length - 1) return null
  const target = rows[row + dir]
  // keep the column where the target row has one
  return { index: target[Math.min(col, target.length - 1)] }
}

// One horizontal step: the walk wraps, and both keys start it at the first
// card when nothing is selected yet.
export function horizontalStep(current, count, dir) {
  if (count <= 0) return null
  if (current < 0) return 0
  return (current + dir + count) % count
}

// Where the walk re-enters the cards from the capture input (the row below:
// down from the last row enters it, up from it returns here). The walked card
// when it still sits on the last row, else the row's first card.
export function lastRowEntry(rows, preferred) {
  if (!rows.length) return null
  const last = rows[rows.length - 1]
  return last.includes(preferred) ? preferred : last[0]
}
