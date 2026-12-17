// keyboard controls: navigation that works when no input or textarea is
// focused — typing always wins over navigation. F1 is the one exception:
// it types nothing, so it drives the tree hotkeys even mid-typing.
import { onMounted, onBeforeUnmount } from 'vue'

// is typing happening in this element?
export function isEditable(el) {
  return (
    !!el &&
    (el.tagName === 'INPUT' ||
      el.tagName === 'TEXTAREA' ||
      el.tagName === 'SELECT' ||
      el.isContentEditable)
  )
}

// is the event aimed at an editable element? the keydown fires on the
// focused element, so an editable target means typing is happening
export function editableTarget(e) {
  return isEditable(e.target)
}

// the elements that own their own keys: typing anywhere, plus the map's
// card buttons (star, ↗, status chip). A selector, so one list answers
// for the element and for any ancestor of it.
const KEY_OWNERS = 'input, textarea, select, button, [contenteditable]'

// does this element — or an ancestor — own the key? The map's window
// handler asks exactly this; typing alone is a narrower question and is
// `isEditable`'s (a focused button still holds the family panel open).
export function ownsKeys(target) {
  return !!target?.closest?.(KEY_OWNERS)
}

// Escape maps by view: the overlay pages (settings, info) return, a node
// goes up — regardless of the panel. The plain arrow keys are the family
// panel's keys and live in NodePage, where the panel state is; this
// composable must not handle them too — both window listeners fire on
// one keypress, so a second handler would act on every key twice. The
// alt/⌘-arrows are the visit trail's, and the map's handler ignores
// modified keys, so no keypress is acted on twice.
export function useKeyboard({
  view,
  node,
  up,
  back,
  pin,
  toggleMode,
  home,
  showOnMap,
  visitBack,
  visitForward,
}) {
  function onKey(e) {
    // F1 types nothing, so it keeps working while an input or the prose
    // editor holds focus; `v` is a letter, so typing wins over it
    if (editableTarget(e) && e.key !== 'F1') return
    // the visit trail's keys: alt/⌘-arrows walk it in any view — an
    // editable keeps its native word and line jumps (the guard above)
    if (e.key === 'ArrowLeft' && (e.altKey || e.metaKey)) {
      e.preventDefault()
      visitBack?.()
      return
    }
    if (e.key === 'ArrowRight' && (e.altKey || e.metaKey)) {
      e.preventDefault()
      visitForward?.()
      return
    }
    // modified keys are not navigation
    if (e.ctrlKey || e.metaKey || e.altKey) return
    if (e.key === 'Escape') {
      e.preventDefault()
      if (view.value === 'settings' || view.value === 'info') back()
      else if (view.value === 'node' && node.value) up()
    } else if ((e.key === 'p' || e.key === 'P') && view.value === 'node' && node.value) {
      e.preventDefault()
      pin?.()
    } else if (e.key === 'v' || e.key === 'V' || e.key === 'F1') {
      // the tree's keys act where a tree affordance is visible: the node
      // page's ↗ tree carries the current node to the map (an orphan says
      // so, loud); home and tree flip the classic | tree mode
      if (view.value === 'node' && node.value) {
        e.preventDefault()
        showOnMap?.(node.value.stem)
      } else if (view.value === 'home' || view.value === 'tree') {
        e.preventDefault()
        toggleMode?.()
      }
    } else if ((e.key === 'h' || e.key === 'H') && (view.value === 'node' || view.value === 'tree')) {
      // the one way home from the map or a node page — the overlay pages
      // keep their Escape return
      e.preventDefault()
      home?.()
    }
  }
  onMounted(() => window.addEventListener('keydown', onKey))
  onBeforeUnmount(() => window.removeEventListener('keydown', onKey))

  return { onKey }
}
