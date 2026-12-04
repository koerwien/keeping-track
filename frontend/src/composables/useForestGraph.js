import { ref } from 'vue'
import { api } from '../api'

// The tree view's data: the light whole-forest payload, refreshed on
// every push. The map itself owns positions and the simulation; this is
// just the server's truth, kept in one place. The payload's `roots` list
// exists for the API contract; the map derives root order from the nodes.
export function useForestGraph() {
  const nodes = ref([])

  async function refresh() {
    const data = await api.forest()
    nodes.value = data.nodes
  }

  return { nodes, refresh }
}
