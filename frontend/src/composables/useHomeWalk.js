// The home view's keyboard walk: the pinned and root cards are one set, and
// the arrows and Enter walk it like the node page's family panel. The walk's
// arithmetic is familyWalk.js; this file is the state and the DOM.
import { ref, onMounted, onBeforeUnmount } from 'vue'
import { editableTarget } from './useKeyboard'
import { groupCards, horizontalStep, verticalStep } from '../familyWalk'

// `root` is the template ref of the home view's element; `open` navigates to
// a stem. The first arrow press enters at the first card (pinned first, then
// roots — DOM order); up past the first row stays put, the walk has nowhere
// to leave on home.
export function useHomeWalk({ root, open }) {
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
    // 'up' past the first row stays: home has no panel to leave
    if (step && step !== 'up') select(step.index)
  }

  function onHomeKey(e) {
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
    if (e.key === 'Enter' && selected.value >= 0) {
      e.preventDefault()
      const stem = cards[selected.value]?.dataset.stem
      if (stem) open(stem)
    }
  }

  onMounted(() => window.addEventListener('keydown', onHomeKey))
  onBeforeUnmount(() => window.removeEventListener('keydown', onHomeKey))
}
