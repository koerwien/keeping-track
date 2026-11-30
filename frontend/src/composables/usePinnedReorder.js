import { ref } from 'vue'

// reorder pinned cards by dragging — reorder only, never re-parent
export const PINNED_MIME = 'application/x-keeping-track-pinned'

export function usePinnedReorder(pinned, emit) {
  const dragging = ref(null) // stem being dragged
  const dragOver = ref(null) // stem hovered as drop target

  function onDragStart(event, stem) {
    dragging.value = stem
    event.dataTransfer.effectAllowed = 'move'
    // a custom type: plain-text stems are NOT dropped onto roots (no re-parenting)
    event.dataTransfer.setData(PINNED_MIME, stem)
  }

  function onDragOver(_event, stem) {
    dragOver.value = stem
  }

  function onDragEnd() {
    dragging.value = null
    dragOver.value = null
  }

  function onDrop(event, targetStem) {
    event.preventDefault()
    event.stopPropagation()
    const source = dragging.value || event.dataTransfer.getData(PINNED_MIME)
    onDragEnd()
    if (!source || source === targetStem) return

    const ordered = [...pinned()]
    const from = ordered.findIndex((p) => p.stem === source)
    const to = ordered.findIndex((p) => p.stem === targetStem)
    if (from < 0 || to < 0) return // only pinned → pinned; no re-parenting

    const [item] = ordered.splice(from, 1)
    ordered.splice(to, 0, item)
    emit(ordered)
  }

  return { dragging, dragOver, onDragStart, onDragOver, onDragEnd, onDrop }
}
