// The home view's keyboard walk: the pinned and root cards are one set, and
// the arrows and Enter walk it like the node page's family panel. The walk's
// arithmetic is familyWalk.js; this file is the state and the DOM.
import { ref, onMounted, onBeforeUnmount } from 'vue'
import { editableTarget } from './useKeyboard'
import { groupCards, horizontalStep, lastRowEntry, verticalStep } from '../familyWalk'

// `root` is the template ref of the home view's element; `open` navigates to
// a stem. The first arrow press enters at the first card (pinned first, then
// roots — DOM order); up past the first row stays put, the walk has nowhere
// to leave on home.
export function useHomeWalk({ root, open, del, add }) {
  const selected = ref(-1) // the walked card's index, -1 = none

  // the home's cards in DOM order: the walk's home — pinned first, then
  // roots, one set of cards (the orphan list is not cards)
  function cardList() {
    return [...(root.value?.querySelectorAll('.cards > li') ?? [])]
  }

  // select a card by index: real focus on it, and the walked index follows —
  // the one home for every selection act
  function select(i) {
    const cards = cardList()
    if (!cards.length) return
    selected.value = i
    cards[i]?.focus()
  }

  function moveVertical(dir) {
    const cards = cardList()
    const rows = groupCards(cards.map((card, index) => ({ index, top: card.offsetTop })))
    // the walk starts from the focused card, not from the last selection
    const step = verticalStep(rows, cards.indexOf(document.activeElement), dir)
    if (step === 'up') return // 'up' past the first row stays: home has no panel
    if (step) select(step.index)
    else if (dir > 0) captureInput()?.focus() // down from the last row: the capture
  }

  // the capture input joins the walk as the row below the cards
  function captureInput() {
    return root.value?.querySelector('.capture input') ?? null
  }

  // back to the cards from the input: the walked card when it still sits on
  // the last row, else the row's first
  function selectLastRow() {
    const cards = cardList()
    if (!cards.length) return
    const rows = groupCards(cards.map((card, index) => ({ index, top: card.offsetTop })))
    const entry = lastRowEntry(rows, selected.value)
    if (entry !== null) select(entry)
  }

  function onHomeKey(e) {
    // the capture input's arrows walk: up returns to the cards, down stays —
    // a single-line input types nothing with the plain arrows, so they are
    // safe to take; every other key (and any modified arrow) keeps typing
    if (
      document.activeElement === captureInput() &&
      !e.ctrlKey && !e.metaKey && !e.altKey && !e.shiftKey &&
      (e.key === 'ArrowUp' || e.key === 'ArrowDown')
    ) {
      e.preventDefault()
      if (e.key === 'ArrowUp') selectLastRow()
      return
    }
    if (editableTarget(e)) return
    if (e.ctrlKey || e.metaKey || e.altKey) return
    if (e.key === 'ArrowUp' || e.key === 'ArrowDown') {
      e.preventDefault()
      moveVertical(e.key === 'ArrowDown' ? 1 : -1)
      return
    }
    const cards = cardList()
    if (!cards.length) return
    if (e.key === 'ArrowLeft' || e.key === 'ArrowRight') {
      e.preventDefault()
      const next = horizontalStep(selected.value, cards.length, e.key === 'ArrowRight' ? 1 : -1)
      if (next !== null) select(next)
      return
    }
    // Backspace and +: the walked card's ✕ and +, like the family panel's
    if (e.key === 'Backspace' || e.key === '+') {
      if (selected.value < 0) return
      e.preventDefault()
      if (e.key === 'Backspace') del?.(selected.value)
      else add?.(selected.value)
      return
    }
    if (e.key === 'Enter' && selected.value >= 0) {
      e.preventDefault()
      const stem = cards[selected.value]?.dataset.stem
      if (stem) open(stem)
    }
  }

  onMounted(() => window.addEventListener('keydown', onHomeKey))
  onBeforeUnmount(() => window.removeEventListener('keydown', onHomeKey))
}
