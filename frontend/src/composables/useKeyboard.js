// keyboard controls: navigation that works when no input or textarea is
// focused — typing always wins over navigation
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

// Escape maps by view: settings returns, a node goes up — regardless of
// the panel. The arrow keys are the family panel's keys and live in
// NodePage, where the panel state is; this composable must not handle
// them too — both window listeners fire on one keypress, so a second
// handler would act on every key twice
export function useKeyboard({ view, node, up, back, pin }) {
  function onKey(e) {
    if (editableTarget(e)) return
    // modified keys are not navigation
    if (e.ctrlKey || e.metaKey || e.altKey) return
    if (e.key === 'Escape') {
      e.preventDefault()
      if (view.value === 'settings') back()
      else if (view.value === 'node' && node.value) up()
    } else if ((e.key === 'p' || e.key === 'P') && view.value === 'node' && node.value) {
      e.preventDefault()
      pin?.()
    }
  }
  onMounted(() => window.addEventListener('keydown', onKey))
  onBeforeUnmount(() => window.removeEventListener('keydown', onKey))
}
