import { ref } from 'vue'
import { api } from '../api'

// The tree view's data: the light whole-forest payload, refreshed on
// every push. The map itself owns positions and the simulation; this is
// just the server's truth, kept in one place.
export function useForestGraph() {
  const nodes = ref([])
  const roots = ref([])

  async function refresh() {
    const data = await api.forest()
    nodes.value = data.nodes
    roots.value = data.roots
  }

  return { nodes, roots, refresh }
}
