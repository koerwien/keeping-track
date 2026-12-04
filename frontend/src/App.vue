<script setup>
// One page, two views: home (the roots) or the current node (DESIGN.md §3).
// App is the thin composition layer: state, navigation, and wiring —
// each concern lives in its own composable, each view in its own file.
import { ref, nextTick, onMounted, onBeforeUnmount } from 'vue'
import { api } from './api'
import { loud } from './loud'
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
import NodePage from './views/NodePage.vue'
import TreeView from './views/TreeView.vue'
import FolderBrowser from './views/FolderBrowser.vue'
import { useForestGraph } from './composables/useForestGraph'
import { followMovedStem } from './graph/reparent'
import { DEFAULT_EMPHASIS } from './graph/proximity'
import { archiveDoneChildren, deleteArchivedChildren } from './bulkStatus'

const view = ref('home') // 'home' | 'node' | 'settings' | 'tree'
const node = ref(null) // the current node
const capture = ref('') // shared by both capture inputs
// A rename or re-parent cascades the open box's stem. While such a request
// is in flight its old stem is absent from the refreshed map, and the action
// re-points the box itself when it lands — so a broadcast's refresh must
// not read that absence as a deletion and close the box. Counted, so two
// overlapping actions cannot clear the guard too early.
const repointing = ref(0)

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
} = useSync({ flushSave })

function setNode(data) {
  node.value = data
  markSaved(data.prose)
}

// --- home data: the roots, the orphans, and their actions ---
const { roots, pinned, orphans, refreshHome, sweep, promoteOrphan } = useHome(nodesDir)

// --- the tree view's data: the whole forest in one light payload ---
const { nodes: forestNodes, refresh: refreshForest } = useForestGraph()

// smooth navigation: the browser cross-fades the old and new states
// (View Transition API; instant where unsupported)
function withTransition(update) {
  if (document.startViewTransition) {
    document.startViewTransition(async () => {
      await update()
      await nextTick() // the DOM must reflect the new state before the snapshot
    })
  } else {
    update()
  }
}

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
    view.value = 'node'
    api.setState(stem).catch(() => {})
    if (announce) announceStem(stem) // every tab follows the navigation
  })
}

// ⌂ home: the mode last chosen — tree when tree_view is on, else the
// classic roots. Both are home, so the position clears either way.
async function goHome(announce = true) {
  await flushSave()
  withTransition(async () => {
    node.value = null
    view.value = treeView.value ? 'tree' : 'home'
    await (treeView.value ? refreshForest() : refreshHome())
    api.setState(null).catch(() => {})
    if (announce) announceStem(null)
  })
}

// opening a classic node page leaves tree mode, syncing tree_view
async function openClassicFromTree(stem) {
  const { active } = await api.setPreference('tree_view', false)
  treeView.value = active
  await openStem(stem)
}

// switching display modes is a view choice, not navigation: no other tab
// is told to follow; `last_position` is the node, `tree_view` the view
async function goTree() {
  await flushSave()
  withTransition(async () => {
    node.value = null
    view.value = 'tree'
    await refreshForest()
  })
}

async function goClassic() {
  // a node expanded in tree reopens as that node in classic, not home
  const stem = node.value?.stem ?? null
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

// --- the tree's one expanded node: the classic node's data, in a box ---
const expandInTree = loud(async (stem) => {
  await flushSave()
  let data = await api.node(stem)
  if (!data.exists) {
    await api.resolve(stem) // a ghost materializes on open, as everywhere
    data = await api.node(stem)
  }
  setNode(data)
  api.setState(stem).catch(() => {}) // last_position applies in tree too
})

const collapseInTree = loud(async () => {
  await flushSave()
  node.value = null
  api.setState(null).catch(() => {}) // no node remembered
})

// the node page's ↗ tree: flush, switch to the map, and open this node in
// place. Orphans are not on the map, so say so rather than open a map
// that cannot point at the node (TREE-VIEW.md §3).
const showOnMap = loud(async (stem) => {
  await flushSave()
  await refreshForest() // the map's truth, and the orphan check below
  if (!forestNodes.value.some((n) => n.stem === stem)) {
    throw new Error(
      'The tree shows the forest its dash lines declare — this node is an orphan, so it is not on the map.'
    )
  }
  const { active } = await api.setPreference('tree_view', true)
  treeView.value = active
  if (node.value?.stem !== stem) await expandInTree(stem)
  else api.setState(stem).catch(() => {}) // keep last_position for refresh
  withTransition(async () => {
    view.value = 'tree'
  })
})

// the classic | tree switch — the per-forest preference is the mode
const toggleHomeMode = loud(async () => {
  const { active } = await api.setPreference('tree_view', !treeView.value)
  treeView.value = active
  if (active) await goTree()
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
// (the arrow keys are NodePage's — see the panel keys there)
useKeyboard({
  view,
  node,
  up: goUp,
  back: leaveSettings,
  pin: togglePin,
})

// --- the settings page's return path ---
let settingsReturn = 'home' // where the gear was opened from

async function goSettings() {
  // pending prose edits first — the settings view is a different page
  if (view.value === 'node' || view.value === 'tree') await flushSave()
  settingsReturn = view.value
  withTransition(async () => {
    view.value = 'settings'
    await refreshForests() // path, list, and each forest's own position
    await refreshSync() // this forest's remote, branch, and pending commits
  })
}

async function leaveSettings() {
  resetSyncRemote() // leaving cancels an in-progress remote edit
  let stem = null
  let returnToTree = false
  if (dirSwitched.value) {
    // the switch made the return position meaningless — the new
    // forest's own last position takes over, exactly like an app start
    dirSwitched.value = false
    const switched = await api.state()
    stem = switched.last_position
    treeRootPositions.value = switched.tree_root_positions ?? {}
    treeEmphasis.value = switched.tree_emphasis ?? DEFAULT_EMPHASIS
    treeView.value = !!switched.tree_view
  } else if (settingsReturn === 'node' && node.value) {
    stem = node.value.stem
  } else if (settingsReturn === 'tree' && node.value?.stem) {
    // a node open in tree stays open across settings
    returnToTree = true
    stem = node.value.stem
  }
  settingsReturn = 'home'
  if (returnToTree && stem) {
    withTransition(async () => {
      view.value = 'tree'
      await refreshForest()
      await expandInTree(stem)
    })
  } else if (stem) {
    await openStem(stem) // owns its transition, freshens the node
  } else {
    await goHome()
  }
}

// switching a forest takes you there: the settings page closes
async function switchAndLeave(dir) {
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

// --- edits to the tree map: add a child, delete like a classic card ---
const addChild = loud(async ({ parent, name }) => {
  const title = name.trim()
  if (!title) return
  await flushSave() // pending prose first; capture appends to the parent
  await api.capture(parent, title, null) // existing sanctioned write
  await refreshForest()
  if (node.value?.stem === parent) setNode(await api.node(parent))
})

const addRoot = loud(async (name) => {
  const title = name.trim()
  if (!title) return
  await flushSave()
  await api.capture(null, title, null) // existing root capture
  await refreshForest()
})

// the map's header carries the classic status row's two bulk actions,
// aimed at the selected node. Same shared operations, same wording; the
// delete rewrites dash lines, so pending prose is flushed first — the
// broadcast then re-reads the map (and any open box) on its own.
const archiveDoneInTree = loud(async (stem) => {
  if ((await archiveDoneChildren(stem)).length) await refreshForest()
})

const deleteArchivedInTree = loud(async (stem) => {
  await flushSave()
  if (await deleteArchivedChildren(stem)) await refreshForest()
})

// Ctrl/⌘-drag on the map: the moved subtree cascades to a new lineage.
// Refresh the forest first, then let an open box follow to its new stem
// (or reload in place) so its prose never lags the dash-line rewrite.
const reparentNode = loud(async ({ stem, parent }) => {
  await flushSave()
  const expandedBefore = node.value?.stem ?? null
  repointing.value += 1
  try {
    const { stem: newStem } = await api.move(stem, parent)
    const expandedAfter = followMovedStem(expandedBefore, stem, newStem)
    await refreshForest()
    if (!expandedAfter) return
    const data = await api.node(expandedAfter)
    if (data.exists) setNode(data)
    else {
      node.value = null
      api.setState(null).catch(() => {})
    }
  } finally {
    repointing.value -= 1
  }
})

// the expanded node's title, edited in place: a rename cascades stems, so
// the map refreshes and the open box follows to the new stem
const renameTreeNode = loud(async ({ stem, name }) => {
  const title = name.trim()
  if (!title) return
  await flushSave() // pending prose first; the rename rewrites the parent's line
  repointing.value += 1
  try {
    const { stem: newStem } = await api.rename(stem, title)
    // the box follows the lineage swap — a descendant's box included
    const boxAfter = followMovedStem(node.value?.stem ?? null, stem, newStem)
    await refreshForest()
    if (!boxAfter || dirty.value) return
    setNode(await api.node(boxAfter))
    api.setState(boxAfter).catch(() => {})
  } finally {
    repointing.value -= 1
  }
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

const delTreeNode = loud(async (target) => {
  if (!(await confirmDelete(target))) return // one home for delete confirms
  const expanded = node.value?.stem ?? null
  const restoreStem = expanded && expanded !== target.stem ? expanded : null
  await flushSave() // pending prose first
  await api.remove(target.stem)
  await refreshForest()
  if (expanded === target.stem) node.value = null
  if (restoreStem) {
    try {
      setNode(await api.node(restoreStem))
      api.setState(restoreStem).catch(() => {})
    } catch {}
  } else {
    api.setState(null).catch(() => {})
  }
})

// --- drag & drop: drop a card onto another to re-parent it ---

// tree map layout: persist only root x/y in this forest's settings.json
const treeRootPositions = ref({})
const saveRootPositions = loud(async (positions) => {
  treeRootPositions.value = positions
  await api.setTreeRootPositions(positions)
})
// the tree map's focus strength: per forest, committed on slider release
const treeEmphasis = ref(DEFAULT_EMPHASIS)
const saveTreeEmphasis = loud(async (amount) => {
  treeEmphasis.value = amount
  await api.setTreeEmphasis(amount)
})
const { dragging, dragOver, onDragStart, onDragEnd, onDrop: rawOnDrop } =
  useDragDrop({ view, node, setNode, refreshHome, flushSave })
const onDrop = loud(rawOnDrop)

// --- capture: two-part act, ⏎ = unwritten child, ⇧⏎ = todo ---
const hideArchived = ref(false) // the current forest's view preference
const captureTodo = ref(false) // the current forest's capture preference
const verboseMerge = ref(false) // the current forest's merge preference
const childPanelAlwaysOpen = ref(false) // the current forest's panel preference
const pinDraggedNodes = ref(false) // the current forest's drag-placement preference
const autoSync = ref(true) // the current forest's auto-sync preference
const treeView = ref(false) // the home mode: classic cards or the tree map

// --- settings: the per-forest toggles, one factory ---
function preferenceToggle(key, current) {
  return loud(async () => {
    const { active } = await api.setPreference(key, !current.value)
    current.value = active
    // the payloads changed shape: whatever is showing re-renders (the
    // views re-fetch on navigation anyway)
    await refresh()
  })
}
const toggleHideArchived = preferenceToggle('hide_archived', hideArchived)
const toggleCaptureTodo = preferenceToggle('capture_todo', captureTodo)
const toggleVerboseMerge = preferenceToggle('verbose_merge', verboseMerge)
const toggleChildPanelAlwaysOpen = preferenceToggle('child_panel_always_open', childPanelAlwaysOpen)
const togglePinDraggedNodes = preferenceToggle('pin_dragged_nodes', pinDraggedNodes)
const toggleAutoSync = preferenceToggle('auto_sync', autoSync)

const submitCapture = loud(async (status) => {
  const name = capture.value.trim()
  if (!name) return
  await api.capture(view.value === 'node' ? node.value.stem : null, name, status)
  capture.value = ''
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
    if (!node.value) return
    const stem = node.value.stem
    if (!forestNodes.value.some((n) => n.stem === stem)) {
      // the box's stem is moving under it (a rename or re-parent is in
      // flight) — that action re-points the box when it lands
      if (repointing.value > 0) return
      node.value = null // deleted elsewhere: the box closes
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
function followStem(stem) {
  if (view.value === 'tree') return
  if (stem) {
    if (view.value === 'node' && node.value?.stem === stem) return
    openStem(stem)
  } else if (view.value !== 'home') {
    goHome()
  }
}
const { connectWs, closeWs, announceStem } = useWebsocket(
  refresh,
  followStem,
  refreshSyncStatus,
)

onMounted(async () => {
  connectWs()
  const state = await api.state()
  hideArchived.value = !!state.hide_archived
  captureTodo.value = !!state.capture_todo
  verboseMerge.value = !!state.verbose_merge
  childPanelAlwaysOpen.value = !!state.child_panel_always_open
  pinDraggedNodes.value = !!state.pin_dragged_nodes
  autoSync.value = !!state.auto_sync
  treeView.value = !!state.tree_view
  treeRootPositions.value = state.tree_root_positions ?? {}
  treeEmphasis.value = state.tree_emphasis ?? DEFAULT_EMPHASIS
  // last_position picks the node, tree_view picks the view: a recorded
  // node reopens classic on one side and expanded-in-tree on the other
  const last = state.last_position
  if (treeView.value) {
    await goTree()
    if (last) {
      try {
        await expandInTree(last) // not a navigation; no reorganization
      } catch {}
    }
    return
  }
  if (last) {
    try {
      await openStem(last, false) // not a navigation —
      return // opening a fresh tab must not reorganize the others
    } catch {}
  }
  await goHome(false)
})

onBeforeUnmount(() => {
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
      @go-settings="goSettings"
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
      @toggle-hide-archived="toggleHideArchived"
      @toggle-capture-todo="toggleCaptureTodo"
      @toggle-verbose-merge="toggleVerboseMerge"
      @toggle-child-panel-always-open="toggleChildPanelAlwaysOpen"
      @toggle-pin-dragged-nodes="togglePinDraggedNodes"
      @toggle-auto-sync="toggleAutoSync"
      @update:sync-remote="syncRemote = $event"
      @save-sync-remote="saveSyncRemote"
      @reset-sync-remote="resetSyncRemote"
      @sync-now="syncNow"
      @save-sync-credential="saveSyncCredential"
      @reset-notes="resetSyncNotes"
      @remove-forest="removeForest"
      @open-dir="openDir"
    />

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
    />

    <TreeView
      v-show="view === 'tree'"
      :nodes="forestNodes"
      :expanded="node"
      :visible="view === 'tree'"
      :pin-dragged-nodes="pinDraggedNodes"
      @rotate="rotateStatus"
      @rotate-back="rotateStatusBack"
      @expand="expandInTree"
      @collapse="collapseInTree"
      @open-page="openClassicFromTree"
      @prose-input="onProseInput"
      @prose-blur="flushSave"
      @toggle-mode="toggleHomeMode"
      @go-settings="goSettings"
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
      @root-positions="saveRootPositions"
      :root-positions="treeRootPositions"
      @emphasis="saveTreeEmphasis"
      :emphasis="treeEmphasis"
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
