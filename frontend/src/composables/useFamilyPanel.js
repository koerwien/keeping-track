// The node page's family panel: the collapsed-until-hovered strip, the scroll
// choreography that reveals the capture (and puts the prose back when the
// panel closes), the keyboard walk over the cards, and the archived peek.
// The walk's arithmetic is familyWalk.js; this file is the state and the DOM.
import { ref, computed, watch, nextTick, onMounted, onBeforeUnmount } from 'vue'
import { api } from '../api'
import { loud } from '../loud'
import { editableTarget, isEditable } from './useKeyboard'
import { groupCards, horizontalStep, lastRowEntry, verticalStep } from '../familyWalk'

// `node`, `hideArchived` and `alwaysOpen` are refs; `panel` and `proseWrap` are
// the template refs of the panel and the prose block; `openNode` and `up` are
// the page's navigation. Collapsed until the strip is hovered, clicked, or
// dragged over — mouseenter never fires mid-drag, so dragenter opens it too.
// Moving the mouse out of the zone (back above the dot hint) collapses it
// again — but never while the capture box holds the focus, or typing would
// yank it away mid-sentence. Click-granted card focus (a chip rotate) does not
// count: a click inside the panel is not typing. With the preference on, none
// of that applies: it starts open, never collapses.
export function useFamilyPanel({ node, hideArchived, alwaysOpen, panel, proseWrap, openNode, up, onRotate, onRotateBack, onDel, onAdd, onDelNode, onAddNode }) {
  const familyOpen = ref(alwaysOpen.value)
  // the ↑ button: a deliberate close first — only a closed panel navigates
  // (Escape navigates regardless). The close wins over the hover: after it,
  // the strip's mouseenter is ignored until the mouse leaves the zone —
  // Chrome re-fires mouseenter when the layout reflows under a stationary
  // cursor, which would undo the close. With the always-open preference there
  // is no first click: ↑ navigates straight away.
  const closeLatch = ref(false)
  const selected = ref(-1) // the walked card's index, -1 = none

  // --- the scroll choreography ---------------------------------------
  // Opening must reveal the panel's bottom — the capture input sits below the
  // fold once the prose is tall — and closing must put the whole prose back in
  // view. The browser clamps the scroll when the page shrinks, but never
  // scrolls to the prose, and never scrolls for the panel's growth. Both
  // scrolls only run when there is something to gain.
  function scrollTo(top) {
    const reduced = window.matchMedia('(prefers-reduced-motion: reduce)').matches
    window.scrollTo({ top, behavior: reduced ? 'auto' : 'smooth' })
  }

  // the panel opens over 0.18s, so the capture's true bottom is only known
  // once the grid transition ends — the scroll waits for it. A quick close
  // before the timer fires scrolls nothing.
  function revealCapture() {
    setTimeout(() => {
      if (!familyOpen.value || !panel.value) return
      const rect = panel.value.getBoundingClientRect()
      const target = rect.bottom + window.scrollY + 24 - window.innerHeight
      if (target > window.scrollY) scrollTo(target)
    }, 200)
  }

  // the prose never moves when the panel collapses, so the target is known at
  // once — the prose's top, back inside the viewport
  function restoreProse() {
    if (!proseWrap.value) return
    const rect = proseWrap.value.getBoundingClientRect()
    const target = rect.top + window.scrollY - 12
    if (target < window.scrollY) scrollTo(target)
  }

  // --- opening and closing -------------------------------------------
  // opening the panel by hand — hover or the strip button — also reveals the
  // capture; a drag that opens it does not, the pointer is committed to its
  // drop and moving the page under it would move the drop targets
  function openFamily() {
    if (familyOpen.value) return
    familyOpen.value = true
    revealCapture()
  }

  function openByDrag() {
    familyOpen.value = true
  }

  function onStripEnter() {
    if (closeLatch.value) return
    openFamily()
  }

  function closeFamily() {
    const wasOpen = familyOpen.value
    familyOpen.value = false
    selected.value = -1
    if (wasOpen) restoreProse()
  }

  function onZoneLeave() {
    closeLatch.value = false // the mouse left: the hover may open again
    if (alwaysOpen.value) return
    // only typing holds the panel open — click-granted card focus (a chip
    // rotate focuses the card's li) must not pin it
    const active = document.activeElement
    if (isEditable(active) && panel.value?.contains(active)) return
    closeFamily()
  }

  // --- the walk ------------------------------------------------------
  // the panel's cards in DOM order: the walk's home — the visible children,
  // plus the peeked archived ones while the peek is open
  function cardList() {
    return [...(panel.value?.querySelectorAll('.cards > li') ?? [])]
  }

  // select a card by index: real focus on it, and the walked index follows —
  // the one home for every selection act
  function select(i) {
    const cards = cardList()
    if (!cards.length) return
    selected.value = i
    cards[i]?.focus()
  }

  // ↑ from the panel: close it, or navigate when the panel is pinned open
  function upFromPanel() {
    selected.value = -1
    if (alwaysOpen.value) {
      up()
      return
    }
    closeLatch.value = true
    closeFamily()
  }

  function onUpClick() {
    if (familyOpen.value) upFromPanel()
    else up()
  }

  function moveVertical(dir) {
    const cards = cardList()
    const rows = groupCards(cards.map((card, index) => ({ index, top: card.offsetTop })))
    // the walk starts from the focused card, not from the last selection: a
    // chip rotate focuses its card without touching the walked index
    const step = verticalStep(rows, cards.indexOf(document.activeElement), dir)
    if (step === 'up') upFromPanel()
    else if (step) select(step.index)
    else if (dir > 0) captureInput()?.focus() // down from the last row: the capture
  }

  // the capture input joins the walk as the row below the cards
  function captureInput() {
    return panel.value?.querySelector('.capture input') ?? null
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

  // the walked or focused child card, if any — S acts on it like its chip
  function selectedCard(cards) {
    const active = document.activeElement?.closest?.('.cards > li')
    if (active && cards.includes(active)) return active
    if (selected.value >= 0 && selected.value < cards.length) return cards[selected.value]
    return null
  }

  function onPanelKey(e) {
    // the capture input's arrows walk: up returns to the cards, down stays —
    // a single-line input types nothing with the plain arrows, so they are
    // safe to take; every other key (and any modified arrow) keeps typing
    if (
      familyOpen.value &&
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
    // Backspace / +: the selected child's ✕ and +, the same confirm and
    // popup as the buttons; with no child selected — the prose is out of
    // focus and the walk has nothing — they act on the displayed node
    if (e.key === 'Backspace' || e.key === '+') {
      e.preventDefault()
      const stem = selectedCard(cardList())?.dataset.stem
      if (stem) {
        if (e.key === 'Backspace') onDel?.(stem)
        else onAdd?.(stem)
      } else {
        if (e.key === 'Backspace') onDelNode?.()
        else onAddNode?.()
      }
      return
    }
    if (!familyOpen.value) {
      // the panel is closed: ArrowDown opens it with the first card already
      // selected, ArrowUp navigates
      if (e.key === 'ArrowDown') {
        e.preventDefault()
        openFamily()
        nextTick(() => select(0))
      } else if (e.key === 'ArrowUp') {
        e.preventDefault()
        up()
      }
      return
    }
    if (e.key === 'ArrowUp' || e.key === 'ArrowDown') {
      e.preventDefault()
      moveVertical(e.key === 'ArrowDown' ? 1 : -1)
      return
    }
    const cards = cardList()
    if (!cards.length) return
    // S / Shift+S: the chip's left / right click on the selected child
    if (e.key === 's' || e.key === 'S') {
      e.preventDefault()
      const stem = selectedCard(cards)?.dataset.stem
      if (!stem) return
      if (e.shiftKey) onRotateBack?.(stem)
      else onRotate?.(stem)
      return
    }
    if (e.key === 'ArrowLeft' || e.key === 'ArrowRight') {
      e.preventDefault()
      const next = horizontalStep(selected.value, cards.length, e.key === 'ArrowRight' ? 1 : -1)
      if (next !== null) select(next)
      return
    }
    if (e.key === 'Enter' && selected.value >= 0) {
      e.preventDefault()
      const stem = cards[selected.value]?.dataset.stem
      if (stem) openNode(stem)
    }
  }

  onMounted(() => window.addEventListener('keydown', onPanelKey))
  onBeforeUnmount(() => window.removeEventListener('keydown', onPanelKey))

  // --- the archived peek ---------------------------------------------
  // the global hide stays on — when the node has archived children, a quiet
  // disclosure under the cards reveals them as full cards, so the chip rotate
  // un-archives and every card act works
  const peekOpen = ref(false)
  const archived = ref([])
  const showPeek = computed(() => hideArchived.value && node.value.n_archived > 0)

  const loadArchived = loud(async () => {
    archived.value = await api.archived(node.value.stem)
  })

  function togglePeek() {
    peekOpen.value = !peekOpen.value
    if (peekOpen.value) loadArchived() // fresh on every open
  }

  watch(
    () => node.value.n_archived,
    () => {
      if (peekOpen.value) loadArchived() // an un-archive re-lists the peek
    },
  )

  // another node: the panel starts as the preference says, nothing walked,
  // no peek
  watch(
    () => node.value.stem,
    () => {
      familyOpen.value = alwaysOpen.value
      selected.value = -1
      closeLatch.value = false
      peekOpen.value = false
      archived.value = []
    },
  )

  watch(alwaysOpen, (always) => {
    familyOpen.value = always
    if (!always) {
      selected.value = -1
      closeLatch.value = false
    }
  })

  return {
    familyOpen,
    peekOpen,
    archived,
    showPeek,
    openFamily,
    openByDrag,
    onStripEnter,
    onZoneLeave,
    onUpClick,
    togglePeek,
  }
}
