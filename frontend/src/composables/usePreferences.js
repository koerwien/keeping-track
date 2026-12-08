// The per-forest view preferences, the home mode (tree_view), the tree
// map's focus strength, saved card placements (`pinned_positions`), and
// its session state (the open box and camera). Each forest keeps its own
// set in settings.json, so both an app start and a forest switch
// re-hydrate from the same `/api/state` payload.
// `refresh` re-renders the current view after a toggle, whose payloads
// change shape.
import { ref } from 'vue'
import { api } from '../api'
import { loud } from '../loud'
import { DEFAULT_EMPHASIS } from '../graph/proximity'

export function usePreferences({ refresh }) {
  // the server's defaults arrive with the first /api/state, so these only
  // cover the pre-hydration paint; the one home for the defaults is the
  // backend's PREFERENCE_DEFAULTS
  const hideArchived = ref(false)
  const captureTodo = ref(false)
  const verboseMerge = ref(false)
  const childPanelAlwaysOpen = ref(false)
  const pinDraggedNodes = ref(false)
  const pinnedPositions = ref({}) // per-forest saved card placements, keyed by stem
  const autoSync = ref(false)
  const followLayout = ref(true) // default on: the backend's default too
  const treeView = ref(false)
  const treeEmphasis = ref(DEFAULT_EMPHASIS)
  const mapTexture = ref('paper') // default on: the backend's default too
  const treeExpanded = ref(false)
  const treeCamera = ref(null)

  // the server's preference name -> the ref it drives: hydration and the
  // toggle factory both walk this one table, so a new preference is a line
  // here rather than a ref, a toggle and two hydration lists that drift
  const booleanRefs = {
    hide_archived: hideArchived,
    capture_todo: captureTodo,
    verbose_merge: verboseMerge,
    child_panel_always_open: childPanelAlwaysOpen,
    pin_dragged_nodes: pinDraggedNodes,
    auto_sync: autoSync,
    follow_layout: followLayout,
  }

  // every per-forest field from one /api/state payload. Startup and a
  // forest switch both land here, so neither can restore a different
  // subset — the switch used to restore the position and the map's layout
  // but leave the six booleans on the forest just left.
  function applyState(state) {
    for (const [key, target] of Object.entries(booleanRefs)) {
      target.value = !!state[key]
    }
    treeView.value = !!state.tree_view
    treeEmphasis.value = state.tree_emphasis ?? DEFAULT_EMPHASIS
    mapTexture.value = state.map_texture ?? 'paper'
    pinnedPositions.value = state.pinned_positions ?? {}
    const session = state.state ?? {}
    treeExpanded.value = !!session.tree_expanded
    treeCamera.value = session.camera ?? null
  }

  // one toggle per boolean: ask for the flip, then adopt the server's
  // answer (it is what every other tab is about to see too)
  const toggles = Object.fromEntries(
    Object.entries(booleanRefs).map(([key, target]) => [
      key,
      loud(async () => {
        const { active } = await api.setPreference(key, !target.value)
        target.value = active
        await refresh() // the payloads changed shape: re-render what shows
      }),
    ])
  )

  // tree_view is a preference but not a checkbox: the classic | tree switch
  // and the ← classic and ↗ map paths set it explicitly. No refresh — each
  // caller navigates next, and that navigation re-reads the payloads.
  async function setTreeView(active) {
    const { active: stored } = await api.setPreference('tree_view', active)
    treeView.value = stored
    return stored
  }

  // the focus strength: per forest, committed on slider release. Saves
  // are serialized in gesture order, and `flushTreeEmphasis` waits for
  // them — a forest switch must not let an in-flight save land on the
  // incoming forest. A failed save never blocks a later one or a switch.
  let emphasisSave = Promise.resolve()
  const saveTreeEmphasis = loud(async (amount) => {
    treeEmphasis.value = amount
    const request = emphasisSave
      .catch(() => {})
      .then(() => api.setTreeEmphasis(amount))
    emphasisSave = request
    await request
  })
  async function flushTreeEmphasis() {
    await emphasisSave.catch(() => {})
  }

  // a kept drop on the map: remember this card's spot per forest. The
  // map sends one placement; this merges it into the saved map and the
  // server's cleaned answer is what every tab will see. While
  // pin_dragged_nodes is off, nothing calls this — a drag never touches
  // the saved map.
  const savePinnedPosition = loud(async ({ stem, x, y }) => {
    const next = { ...pinnedPositions.value, [stem]: { x, y } }
    pinnedPositions.value = next
    const { positions } = await api.setPinnedPositions(next)
    pinnedPositions.value = positions ?? next
  })

  // the surface texture: per forest, committed on segment click — the
  // settings switch's answer is the server's, so every tab paints it too
  const setMapTexture = loud(async (texture) => {
    const { texture: saved } = await api.setMapTexture(texture)
    mapTexture.value = saved
  })

  return {
    hideArchived,
    captureTodo,
    verboseMerge,
    childPanelAlwaysOpen,
    pinDraggedNodes,
    pinnedPositions,
    autoSync,
    followLayout,
    treeView,
    treeEmphasis,
    mapTexture,
    treeExpanded,
    treeCamera,
    applyState,
    toggles,
    setTreeView,
    saveTreeEmphasis,
    flushTreeEmphasis,
    savePinnedPosition,
    setMapTexture,
  }
}
