// keyboard controls: navigation that works when no input or textarea is
// focused — typing always wins over navigation
import { onMounted, onBeforeUnmount } from 'vue'

// is the event aimed at an editable element? the keydown fires on the
// focused element, so an editable target means typing is happening
export function editableTarget(e) {
  const t = e.target
  return (
    !!t &&
    (t.tagName === 'INPUT' ||
      t.tagName === 'TEXTAREA' ||
      t.tagName === 'SELECT' ||
      t.isContentEditable)
  )
}

export function useKeyboard({ view, node, up, back, openFamily, arrowUp }) {
  function onKey(e) {
    if (editableTarget(e)) return
    // modified keys are not navigation
    if (e.ctrlKey || e.metaKey || e.altKey) return
    if (e.key === 'Escape') {
      e.preventDefault()
      if (view.value === 'settings') back()
      else if (view.value === 'node' && node.value) up()
      return
    }
    if (e.key === 'ArrowDown' && view.value === 'node' && node.value) {
      e.preventDefault()
      openFamily()
      return
    }
    // ArrowUp closes the panel first; only Escape navigates regardless
    if (e.key === 'ArrowUp' && view.value === 'node' && node.value) {
      e.preventDefault()
      arrowUp()
    }
  }
  onMounted(() => window.addEventListener('keydown', onKey))
  onBeforeUnmount(() => window.removeEventListener('keydown', onKey))
}
