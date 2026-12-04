// One inline one-line editor: open it on a target, the input takes the
// focus, ⏎ hands the trimmed name to the caller, esc closes it. The tree
// map has three — add a child, add a root, rename in place — and they are
// the same machine; each caller only decides what the name means.
import { nextTick, reactive, ref } from 'vue'

export function useLineEditor(input, { select = false, siblings = () => [] } = {}) {
  // what the editor is open on: a stem, `true` for a parentless form (the
  // header's add-root), or null when closed
  const target = ref(null)
  const name = ref('')

  function isOpen(what) {
    return what === undefined ? target.value !== null : target.value === what
  }

  // the input is rendered inside a v-for, so Vue hands back an array of
  // refs (one per card, only the matching one filled) — take the first
  function focus() {
    const els = Array.isArray(input.value) ? input.value : [input.value]
    const el = els.find(Boolean)
    el?.focus?.() // a select-on-focus input (rename) also preselects
    if (select) el?.select?.()
  }

  function open(what, initial = '') {
    // one editor at a time: opening closes the others. The group usually
    // holds this editor too, so it skips itself.
    for (const other of siblings()) if (other !== editor) other.cancel()
    target.value = what
    name.value = initial
    nextTick(focus) // straight into typing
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
