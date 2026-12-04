// One inline one-line editor: open it on a target, ⏎ hands the trimmed
// name to the caller, esc closes it. The tree map has three — add a child,
// a root, and a rename in place — and they are the same machine; each
// caller only decides what the name means. Focusing the input is the
// input's own business (v-focus-on-open): this is the state, not the DOM.
import { reactive, ref } from 'vue'

export function useLineEditor({ siblings = () => [] } = {}) {
  // what the editor is open on: a stem, `true` for a parentless form (the
  // header's add-root), or null when closed
  const target = ref(null)
  const name = ref('')

  function isOpen(what) {
    return what === undefined ? target.value !== null : target.value === what
  }

  function open(what, initial = '') {
    // one editor at a time: opening closes the others. The group usually
    // holds this editor too, so it skips itself.
    for (const other of siblings()) if (other !== editor) other.cancel()
    target.value = what
    name.value = initial
  }

  function cancel() {
    target.value = null
    name.value = ''
  }

  // trim and hand the name over. An empty name leaves the editor open —
  // esc is the way out — so ⏎ never silently commits a blank name.
  // Closing first means the commit's re-render cannot re-submit through
  // the input's own blur.
  function submit(commit) {
    const value = name.value.trim()
    if (!value) return false
    cancel()
    commit(value)
    return true
  }

  // reactive, not a plain object: the view binds `v-model="editor.name"`
  // and reads `editor.target`, and refs nested in a plain object are not
  // unwrapped in templates
  const editor = reactive({ target, name, open, cancel, submit, isOpen })
  return editor
}
