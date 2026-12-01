import { ref } from 'vue'
import { api } from '../api'

// drop a card onto another to re-parent it — works on the home list and
// among subnodes alike. The node page's prose is a drop target too: the
// view passes { stem: node.parent } (or { stem: null } for a root), so
// the dropped child lands one level up, a sibling of its parent. onDrop
// throws on failure: the caller wraps it in loud
export function useDragDrop({ view, node, setNode, refreshHome, flushSave }) {
  const dragging = ref(null) // stem being dragged
  const dragOver = ref(null) // stem currently hovered as a drop target

  function onDragStart(event, stem) {
    dragging.value = stem
    event.dataTransfer.effectAllowed = 'move'
    event.dataTransfer.setData('text/plain', stem)
  }

  function onDragEnd() {
    dragging.value = null
    dragOver.value = null
  }

  async function onDrop(event, target) {
    event.preventDefault()
    dragOver.value = null
    const stem = dragging.value || event.dataTransfer.getData('text/plain')
    dragging.value = null
    if (!stem || stem === target.stem || target.exists === false) return
    // the move scratches THIS node's prose — save pending edits first
    if (view.value === 'node') await flushSave()
    await api.move(stem, target.stem)
    if (view.value === 'node') setNode(await api.node(node.value.stem))
    else await refreshHome()
  }

  return { dragging, dragOver, onDragStart, onDragEnd, onDrop }
}
