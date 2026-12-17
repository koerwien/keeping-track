<script setup>
// One page, two views: home (the roots) or the current node (DESIGN.md §3).
// App is the thin composition layer: state, navigation, and wiring —
// each concern lives in its own composable, each view in its own file.
import { computed, ref, watch, onMounted, onBeforeUnmount, nextTick } from 'vue'
import { api } from './api'
import { loud } from './loud'
import { withTransition } from './viewTransition'
import { useProseSave } from './composables/useProseSave'
import { useDragDrop } from './composables/useDragDrop'
import { useForests } from './composables/useForests'
import { useTreeActions } from './composables/useTreeActions'
import { useHome } from './composables/useHome'
import { useWebsocket } from './composables/useWebsocket'
import { useSync } from './composables/useSync'
import { useKeyboard } from './composables/useKeyboard'
import HomeView from './views/HomeView.vue'
import SettingsView from './views/SettingsView.vue'
import InfoView from './views/InfoView.vue'
import NodePage from './views/NodePage.vue'
import TreeView from './views/TreeView.vue'
import FolderBrowser from './views/FolderBrowser.vue'
import { useForestGraph } from './composables/useForestGraph'
import { usePreferences } from './composables/usePreferences'
import { useTreeMapActions } from './composables/useTreeMapActions'
const view = ref('home') // 'home' | 'node' | 'settings' | 'tree'
// the one position: the classic node page's stem and the map's selected
// card are the same stem — empty means home
const selectedStem = ref(null)
// the tree's box: open or collapsed — a collapse keeps the selection.
// `expanded` is the per-forest session state; it arrives with /api/state
// and is saved when the notes sync and when the tab goes away.
const node = ref(null) // the open node's data: the page's and the box's payload
const capture = ref('') // shared by both capture inputs
const treeViewRef = ref(null) // the always-mounted map: its camera is the live one

// the tree's box payload: the position's data while the box is open
const treeBox = computed(() => (expanded.value ? node.value : null))

// the box is the selected node's box: when the open node's stem moves —
// a rename or re-parent cascade — the selection follows it
watch(node, (data) => {
  if (data && expanded.value) selectedStem.value = data.stem
})

// --- the per-forest view preferences, the home mode, the map's layout ---
const {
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
  treeExpanded: expanded,
  treeCamera,
  recordVisit,
  visitBack,
  visitForward,
  flushVisitHistory,
  liveVisit,
  applyState,
  toggles,
  setTreeView,
  saveTreeEmphasis,
  flushTreeEmphasis,
  savePinnedPosition,
  setMapTexture,
} = usePreferences({ refresh })

// --- the forest's location and the settings page's state ---
const {
  nodesDir,
  forests,
  browse,
  dirSwitched,
  refreshForests,
  openBrowser,
  browseTo,
  browseUp,
  switchToForest,
  removeForest,
} = useForests()

// --- the current node's prose: debounced save, flushed on navigation ---
const { dirty, markSaved, onProseInput, flushSave } = useProseSave(node)

// --- per-forest git sync: explicit push, pull on startup ---
const {
  status: syncStatus,
  busy: syncBusy,
  message: syncMessage,
  remote: syncRemote,
  remoteDirty: syncRemoteDirty,
  authRequired: syncAuthRequired,
  refresh: refreshSync,
  refreshStatus: refreshSyncStatus,
  saveRemote: saveSyncRemote,
  resetRemote: resetSyncRemote,
  syncNow,
  saveCredential: saveSyncCredential,
  resetNotes: resetSyncNotes,
} = useSync({ flushSave, flushViewState: saveViewState })

function setNode(data) {
  node.value = data
  markSaved(data.prose)
}

// The map's session state is the one part of /api/state only the browser
// knows: the open box and the live camera. Flush it at an explicit sync and
// when the tab goes away — the close/shutdown sync follows that pagehide —
// so the next start reopens exactly where this one left off. settings.json
// stays local; the state is not part of the notes' git commit.
async function saveViewState({ keepalive = false } = {}) {
  const camera = treeViewRef.value?.cameraState?.() ?? treeCamera.value
  treeCamera.value = camera
  try {
    await api.setViewState({ tree_expanded: expanded.value, camera }, { keepalive })
  } catch {} // a session-state write is never a sync failure
}

function saveViewStateOnHide() {
  saveViewState({ keepalive: true }) // no await: the page is leaving
}

function restoreSavedCamera() {
  if (treeCamera.value) treeViewRef.value?.restoreCamera(treeCamera.value)
}

// Opening a forest's recorded place: an app start and a forest switch both
// land here. `tree_view` picks the view, `last_position` the selection, and
// the saved session state reopens the box and the camera exactly as they
// were left. A recorded node that no longer exists is forgotten, not
// reinvented. `announce` is false on an app start: opening a fresh tab must
// not reorganize the others.
async function startForest(state, { announce }) {
  const last = await liveVisit()
  if (treeView.value) {
    await goTree(last) // the validated position lands as the selection
    if (last && expanded.value) {
      try {
        await expandInTree(last) // not a navigation; no reorganization
      } catch {}
    }
    await nextTick()
    restoreSavedCamera()
    return
  }
  if (last) {
    try {
      await openStem(last, announce)
      return
    } catch {}
  }
  await goHome(announce)
}

// --- home data: the roots, the orphans, and their actions ---
const { roots, pinned, orphans, refreshHome, sweep, promoteOrphan } = useHome(nodesDir)

// --- the tree view's data: the whole forest in one light payload ---
const { nodes: forestNodes, refresh: refreshForest } = useForestGraph()

async function openStem(stem, announce = true) {
  await flushSave()
  withTransition(async () => {
    let data = await api.node(stem)
    if (!data.exists) {
      // ghosts materialize on open; orphans are adopted, never overwritten
      await api.resolve(stem)
      data = await api.node(stem)
    }
    setNode(data)
    selectedStem.value = stem
    view.value = 'node'
    recordVisit(stem)
    if (announce) announceStem(stem) // every tab follows the navigation
  })
}

// ⌂ home: the mode last chosen — tree when tree_view is on, else the
// classic roots. Both are home, so the position clears either way.
async function goHome(announce = true) {
  await flushSave()
  withTransition(async () => {
    selectedStem.value = null // home is no position: the map starts clean
    expanded.value = false
    node.value = null
    view.value = treeView.value ? 'tree' : 'home'
    await (treeView.value ? refreshForest() : refreshHome())
    recordVisit(null)
    if (announce) announceStem(null)
  })
}

// opening a classic node page leaves tree mode, syncing tree_view
const openClassicFromTree = loud(async (stem) => {
  await setTreeView(false)
  await openStem(stem)
})

// switching display modes is a view choice, not navigation: no other tab
// is told to follow; `last_position` is the node, `tree_view` the view. A
// restored position lands as the selection before the first build, so a
// focused mode lays out focused from the first paint (the load path). The
// box's is-open flag and payload survive: the map returns exactly as it
// was left, so the round trip is idempotent.
async function goTree(restore = null) {
  await flushSave()
  withTransition(async () => {
    selectedStem.value = restore // null: the map starts clean
    view.value = 'tree'
    await refreshForest()
  })
}

async function goClassic() {
  // the map's selection is the one position truth: a selected node —
  // an expanded box is always selected — reopens as that node in
  // classic, an empty selection is root level, home
  const stem = selectedStem.value
  if (stem) {
    await openStem(stem, false) // already saving; not a re-broadcast
    return
  }
  await flushSave()
  withTransition(async () => {
    node.value = null
    view.value = 'home'
    await refreshHome()
  })
}

// 'h': the classic home screen from any view — the mode goes classic
// regardless of the tree_view preference (syncing it, as every classic
// path does), and the position clears: home is no position
async function goClassicHome() {
  await flushSave()
  await setTreeView(false)
  withTransition(async () => {
    selectedStem.value = null // home is no position: the map starts clean
    expanded.value = false
    node.value = null
    view.value = 'home'
    await refreshHome()
    recordVisit(null)
    announceStem(null)
  })
}

// --- the tree's one expanded node: the classic node's data, in a box ---
const expandInTree = loud(async (stem) => {
  await flushSave()
  selectedStem.value = stem
  let data = await api.node(stem)
  if (!data.exists) {
    await api.resolve(stem) // a ghost materializes on open, as everywhere
    data = await api.node(stem)
  }
  setNode(data)
  expanded.value = true // the box opens with its data in hand
})

const collapseInTree = loud(async () => {
  await flushSave()
  expanded.value = false // the box closes; the selection stays
  node.value = null
})

// the map's selection is the one position truth: a click-select in the
// tree records it on the visit trail, so a reload lands on the same
// focus. This watcher is the one home for the write — a collapse changes
// no stem, so the selection stays recorded across it.
watch(selectedStem, (stem) => {
  if (view.value === 'tree') recordVisit(stem)
})

// the node page's ↗ tree: flush, switch to the map, and open this node in
// place — unless the map already holds it: the box then opens or stays
// collapsed exactly as the user left it, so the round trip is idempotent.
// Orphans are not on the map, so say so rather than open a map that
// cannot point at the node (TREE-VIEW.md §3).
const showOnMap = loud(async (stem) => {
  await flushSave()
  await refreshForest() // the map's truth, and the orphan check below
  if (!forestNodes.value.some((n) => n.stem === stem)) {
    throw new Error(
      'The tree shows the forest its dash lines declare — this node is an orphan, so it is not on the map.'
    )
  }
  await setTreeView(true)
  if (selectedStem.value !== stem) await expandInTree(stem)
  withTransition(async () => {
    view.value = 'tree'
  })
})

// the classic | tree switch — the per-forest preference is the mode. The
// tree leg preserves the tree state: the selection is the position (which
// survived the classic session), and the box's is-open flag rides along,
// so the round trip is idempotent.
const toggleHomeMode = loud(async () => {
  const active = await setTreeView(!treeView.value)
  if (active) await goTree(selectedStem.value)
  else await goClassic()
})

function goUp() {
  if (!node.value) return
  if (node.value.parent) openStem(node.value.parent)
  else goHome()
}

// pinned notes: a separate per-forest jump list, orthogonal to status
const togglePin = loud(async () => {
  if (!node.value) return
  await api.togglePin(node.value.stem)
  setNode(await api.node(node.value.stem))
  await refreshHome()
  if (view.value === 'tree') await refreshForest() // the card's star
})

const unpin = loud(async (item) => {
  await api.togglePin(item.stem) // pinned cards unpin; nothing is deleted
  await refreshHome()
  if (node.value?.stem === item.stem) setNode(await api.node(item.stem))
})

const reorderPinned = loud(async (ordered) => {
  const stems = ordered.map((p) => p.stem)
  pinned.value = ordered // optimistic; reconciled below
  await api.setPinnedOrder(stems)
  await refreshHome()
})

// --- keyboard controls: navigation when nothing is being typed ---
// (the plain arrow keys are the node page's family panel — useFamilyPanel)

// the visit trail's keys: back/forward lands the stop in the current
// view — the map walks to it, classic opens its page, a home stop is ⌂.
// The overlay pages keep their Escape return; the trail keys wait
// underneath.
async function goVisit(direction) {
  if (view.value === 'settings' || view.value === 'info') return
  const stem = direction < 0 ? await visitBack() : await visitForward()
  if (stem === undefined) return
  if (stem === null) {
    await goHome()
    return
  }
  if (view.value === 'tree') {
    treeViewRef.value?.walkTo(stem)
    return
  }
  await openStem(stem)
}

useKeyboard({
  view,
  node,
  up: goUp,
  back: leaveOverlay,
  pin: togglePin,
  toggleMode: toggleHomeMode,
  home: goClassicHome,
  showOnMap,
  visitBack: () => goVisit(-1),
  visitForward: () => goVisit(1),
})

// --- the overlay pages' return path ---
let overlayReturn = 'home' // where the gear or the info icon was opened from

async function goSettings() {
  // pending prose edits first — the settings view is a different page
  if (view.value === 'node' || view.value === 'tree') await flushSave()
  overlayReturn = view.value
  withTransition(async () => {
    view.value = 'settings'
    await refreshForests() // path, list, and each forest's own position
    await refreshSync() // this forest's remote, branch, and pending commits
  })
}

// the info page: what the app is, and the hotkeys — read-only, so only
// pending prose needs saving before it opens
async function goInfo() {
  if (view.value === 'node' || view.value === 'tree') await flushSave()
  overlayReturn = view.value
  withTransition(async () => {
    view.value = 'info'
  })
}

// back from info: nothing refreshed while reading, so the view the page
// was opened from freshens on the way back — the tree's whole branch is
// refresh()'s, the node freshens through openStem, home through goHome
async function leaveInfo() {
  const back = overlayReturn
  overlayReturn = 'home'
  if (back === 'tree') {
    withTransition(async () => {
      view.value = 'tree'
      await refresh()
    })
  } else if (back === 'node' && selectedStem.value) {
    await openStem(selectedStem.value, false) // freshens; not a re-broadcast
  } else {
    await goHome(false) // a return is not a navigation
  }
}

// the overlay pages share one way out: Escape returns to where the gear
// or the info icon opened them from
function leaveOverlay() {
  if (view.value === 'info') leaveInfo()
  else leaveSettings()
}

async function leaveSettings() {
  resetSyncRemote() // leaving cancels an in-progress remote edit
  const switched = dirSwitched.value
  if (switched) {
    // a switch makes the return target meaningless — the new forest opens
    // exactly like an app start: its own tree_view, position, box, camera
    dirSwitched.value = false
    const state = await api.state()
    applyState(state) // every per-forest field, not just the position
    overlayReturn = 'home'
    await startForest(state, { announce: true })
    return
  }
  let stem = null
  let returnToTree = false
  if (overlayReturn === 'node' && selectedStem.value) {
    stem = selectedStem.value
  } else if (overlayReturn === 'tree' && selectedStem.value) {
    // the map's selection is the position: it survives settings, box
    // open or collapsed
    returnToTree = true
    stem = selectedStem.value
  }
  overlayReturn = 'home'
  if (returnToTree && stem) {
    await withTransition(async () => {
      view.value = 'tree'
      await refreshForest()
      if (expanded.value) await expandInTree(stem) // a collapsed selection just returns
    })
  } else if (stem) {
    await openStem(stem) // owns its transition, freshens the node
  } else {
    await goHome()
  }
}

// switching a forest takes you there: the settings page closes. The
// outgoing forest's session state is saved first — after the switch the
// current entry is the new one.
async function switchAndLeave(dir) {
  await flushTreeEmphasis() // a slider save must land on the forest being left
  await flushVisitHistory() // a visit save must land on the forest being left
  await saveViewState()
  if (await switchToForest(dir)) await leaveSettings()
}
const switchForest = loud(switchAndLeave)

const chooseHere = loud(async () => {
  const dir = browse.value.dir
  browse.value = null
  await switchAndLeave(dir)
})

// reveal a forest's folder in the OS file manager
const openDir = loud(async (dir) => {
  await api.openDir(dir)
})

// --- edits to the tree: delete, rename, move, status ---
const { del, renameNode, moveToRoot, mergeIntoParent, delChild, delRoot, setStatus, rotateStatus, rotateStatusBack, archiveDone, deleteArchived, confirmDelete } =
  useTreeActions({ node, setNode, refreshHome, flushSave, openStem, goHome })

// --- edits to the tree map: add, rename, re-parent, delete, the header ---
const {
  repointing,
  addChild,
  addRoot,
  archiveDoneInTree,
  deleteArchivedInTree,
  reparentNode,
  renameTreeNode,
  delTreeNode,
} = useTreeMapActions({
  node,
  expanded,
  selectedStem,
  forestNodes,
  setNode,
  refreshForest,
  flushSave,
  dirty,
  confirmDelete,
})

// the unwritten chip — classic cards and the map's ghosts alike: the
// ghost's file is written as a todo in place. Nothing navigates or opens;
// the parent's prose already names the child, so only its card changes
const makeTodo = loud(async (ghost) => {
  await flushSave() // a fresh payload must never clobber pending prose
  const child = await api.resolve(ghost.stem, 'todo')
  if (view.value === 'tree') await refreshForest() // the map's own truth
  if (view.value === 'node' && node.value?.stem === child.parent) {
    setNode(await api.node(child.parent)) // the classic card turns real
  }
})

// --- drag & drop: drop a card onto another to re-parent it ---
const { dragging, dragOver, onDragStart, onDragEnd, onDrop: rawOnDrop } =
  useDragDrop({ view, node, setNode, refreshHome, flushSave })
const onDrop = loud(rawOnDrop)

// --- capture: two-part act, ⏎ = unwritten child, ⇧⏎ = todo ---
const submitCapture = loud(async (status) => {
  const name = capture.value.trim()
  if (!name) return
  await api.capture(view.value === 'node' ? node.value.stem : null, name, status)
  capture.value = ''
  if (view.value === 'node') setNode(await api.node(node.value.stem))
  else await refreshHome()
})

// the classic + hotkey: a popup names the new child of the selected card
// (the prompt says which node gains it), then the sanctioned capture
// write — the view it came from refreshes (home or the node page)
const addChildPrompted = loud(async ({ stem, name }) => {
  const child = prompt(`New child for “${name}”`)
  if (!child || !child.trim()) return
  await flushSave() // the refresh below never clobbers unsaved prose
  await api.capture(stem, child.trim(), null)
  if (view.value === 'node') setNode(await api.node(node.value.stem))
  else await refreshHome()
})

// --- websocket push: external edits re-render the view ---
async function refresh() {
  if (view.value === 'node' && node.value) {
    const stem = node.value.stem
    const data = await api.node(stem)
    // the merge, delete, and rename broadcasts all target the node
    // being LEFT: the user may have navigated meanwhile, so a stale
    // response must never clobber the newer node — and unsaved edits
    // are never clobbered either
    if (node.value?.stem !== stem || dirty.value) return
    setNode(data)
  } else if (view.value === 'home') {
    await refreshHome()
  } else if (view.value === 'tree') {
    await refreshForest()
    // the selection is the position the classic side reads back, so a
    // node that left the payload (deleted elsewhere) cannot stay
    // selected — a rename or re-parent re-points first (repointing)
    if (
      selectedStem.value &&
      repointing.value === 0 &&
      !forestNodes.value.some((n) => n.stem === selectedStem.value)
    ) {
      selectedStem.value = null
    }
    if (!node.value) return
    const stem = node.value.stem
    if (!forestNodes.value.some((n) => n.stem === stem)) {
      // the box's stem is moving under it (a rename or re-parent is in
      // flight) — that action re-points the box when it lands
      if (repointing.value > 0) return
      expanded.value = false // deleted elsewhere: the box closes
      node.value = null
      return
    }
    const data = await api.node(stem)
    // the same guard as the node page: never clobber unsaved prose
    if (node.value?.stem !== stem || dirty.value) return
    setNode(data)
  } else if (view.value === 'settings') {
    await refreshSync() // the sync button tracks the dirty notes
  }
}
// following: every tab lands where the last navigation opened — the
// tab's own echo is absorbed by the guard, and a mid-edit tab flushes
// its prose first (openStem/goHome own the flush). The tree is a survey,
// not a position: it live-updates its data and never follows.
async function followStem(stem) {
  if (view.value === 'tree') return
  if (!stem) {
    if (view.value !== 'home') goHome()
    return
  }
  if (view.value === 'node' && node.value?.stem === stem) return
  const data = await api.node(stem)
  if (data.exists) await openStem(stem)
}
const { connectWs, closeWs, announceStem } = useWebsocket(
  refresh,
  followStem,
  refreshSyncStatus,
)

onMounted(async () => {
  connectWs()
  window.addEventListener('pagehide', saveViewStateOnHide)
  const state = await api.state()
  applyState(state)
  await startForest(state, { announce: false })
})

onBeforeUnmount(() => {
  window.removeEventListener('pagehide', saveViewStateOnHide)
  flushSave()
  closeWs()
})
</script>

<template>
  <div class="app">
    <HomeView
      v-if="view === 'home'"
      v-model:capture="capture"
      :roots="roots"
      :pinned="pinned"
      :orphans="orphans"
      :dragging="dragging"
      :drag-over="dragOver"
      @open="openStem"
      @del-root="delRoot"
      @rotate="rotateStatus"
      @rotate-back="rotateStatusBack"
      @dragstart="onDragStart"
      @dragend="onDragEnd"
      @dragover="dragOver = $event"
      @drop="onDrop"
      @sweep="sweep"
      @promote-orphan="promoteOrphan"
      @unpin="unpin"
      @reorder-pinned="reorderPinned"
      @submit-capture="submitCapture"
      @add-child-to="addChildPrompted"
      @go-settings="goSettings"
      @go-info="goInfo"
      @toggle-mode="toggleHomeMode"
    />

    <SettingsView
      v-else-if="view === 'settings'"
      :nodes-dir="nodesDir"
      :forests="forests"
      :hide-archived="hideArchived"
      :capture-todo="captureTodo"
      :verbose-merge="verboseMerge"
      :child-panel-always-open="childPanelAlwaysOpen"
      :pin-dragged-nodes="pinDraggedNodes"
      :follow-layout="followLayout"
      :map-texture="mapTexture"
      :sync-status="syncStatus"
      :sync-busy="syncBusy"
      :sync-message="syncMessage"
      :sync-remote="syncRemote"
      :sync-remote-dirty="syncRemoteDirty"
      :sync-auth-required="syncAuthRequired"
      :auto-sync="autoSync"
      @leave="leaveSettings"
      @browse="openBrowser"
      @switch-forest="switchForest"
      @toggle-hide-archived="toggles.hide_archived"
      @toggle-capture-todo="toggles.capture_todo"
      @toggle-verbose-merge="toggles.verbose_merge"
      @toggle-child-panel-always-open="toggles.child_panel_always_open"
      @toggle-pin-dragged-nodes="toggles.pin_dragged_nodes"
      @toggle-follow-layout="toggles.follow_layout"
      @set-map-texture="setMapTexture"
      @toggle-auto-sync="toggles.auto_sync"
      @update:sync-remote="syncRemote = $event"
      @save-sync-remote="saveSyncRemote"
      @reset-sync-remote="resetSyncRemote"
      @sync-now="syncNow"
      @save-sync-credential="saveSyncCredential"
      @reset-notes="resetSyncNotes"
      @remove-forest="removeForest"
      @open-dir="openDir"
    />

    <InfoView v-else-if="view === 'info'" @leave="leaveInfo" />

    <NodePage
      v-else-if="view === 'node' && node"
      v-model:capture="capture"
      :node="node"
      :capture-todo="captureTodo"
      :hide-archived="hideArchived"
      :child-panel-always-open="childPanelAlwaysOpen"
      :dragging="dragging"
      :drag-over="dragOver"
      @home="goHome"
      @up="goUp"
      @open="openStem"
      @tree="showOnMap(node.stem)"
      @move-to-root="moveToRoot"
      @merge="mergeIntoParent"
      @rename="renameNode"
      @del="del"
      @go-settings="goSettings"
      @go-info="goInfo"
      @set-status="setStatus"
      @toggle-pin="togglePin"
      @archive-done="archiveDone"
      @delete-archived="deleteArchived"
      @prose-input="onProseInput"
      @prose-blur="flushSave"
      @del-child="delChild"
      @rotate="rotateStatus"
      @rotate-back="rotateStatusBack"
      @make-todo="makeTodo"
      @dragstart="onDragStart"
      @dragend="onDragEnd"
      @dragover="dragOver = $event"
      @drop="onDrop"
      @submit-capture="submitCapture"
      @add-child-to="addChildPrompted"
    />

    <TreeView
      ref="treeViewRef"
      v-show="view === 'tree'"
      v-model:selected="selectedStem"
      :nodes="forestNodes"
      :expanded="treeBox"
      :visible="view === 'tree'"
      :pin-dragged-nodes="pinDraggedNodes"
      :pinned-positions="pinnedPositions"
      :follow-layout="followLayout"
      @rotate="rotateStatus"
      @rotate-back="rotateStatusBack"
      @expand="expandInTree"
      @collapse="collapseInTree"
      @pin-position="savePinnedPosition"
      @open-page="openClassicFromTree"
      @prose-input="onProseInput"
      @prose-blur="flushSave"
      @toggle-mode="toggleHomeMode"
      @go-settings="goSettings"
      @go-info="goInfo"
      @add-child="addChild"
      @add-root="addRoot"
      @rename="renameTreeNode"
      @reparent="reparentNode"
      @toggle-pin="togglePin"
      @set-status="setStatus"
      @make-todo="makeTodo"
      @del="delTreeNode"
      @archive-done="archiveDoneInTree"
      @delete-archived="deleteArchivedInTree"
      @toggle-hide-archived="toggles.hide_archived"
      :hide-archived="hideArchived"
      @emphasis="saveTreeEmphasis"
      :emphasis="treeEmphasis"
      :map-texture="mapTexture"
    />

    <FolderBrowser
      v-if="browse"
      :browse="browse"
      @close="browse = null"
      @up="browseUp"
      @to="browseTo"
      @choose="chooseHere"
    />
  </div>
</template>
