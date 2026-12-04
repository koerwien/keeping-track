// An inline editor's input appears when its editor opens: it takes the
// focus there, and a rename also selects the current name so typing
// replaces it. The companion of useLineEditor — that machine owns the
// editor's state; this owns what its element does when it enters the DOM.
import { nextTick } from 'vue'

export const focusOnOpen = {
  // Next tick, not the mount itself: a v-model's own mounted hook writes
  // `el.value` after this one and would collapse the selection back to a
  // caret at the end. The tick also matches the old editor's open().
  mounted(el, binding) {
    nextTick(() => {
      el.focus?.()
      if (binding.value?.select) el.select?.()
    })
  },
}
