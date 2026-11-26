<script setup>
// One page, two views: home (the roots) or the current node (DESIGN.md §3).
import { ref, nextTick, onMounted, onBeforeUnmount } from 'vue'
import { api } from './api'

const view = ref('home') // 'home' | 'node' | 'settings'
const node = ref(null) // the current node
const roots = ref([]) // home list
const orphans = ref([]) // unreferenced files (external-edit leftovers)
const capture = ref('')
const dirty = ref(false)
const nodesDir = ref('') // the forest's location (display, settings page)
const forests = ref([]) // every forest ever chosen: {nodes_dir, last_position}
const browse = ref(null) // the folder browser modal: {dir, parent, dirs} | null
const dragging = ref(null) // stem being dragged
const dragOver = ref(null) // stem currently hovered as a drop target
let lastSavedProse = ''
let saveTimer = null
let ws = null

function setNode(data) {
  node.value = data
  lastSavedProse = data.prose
}

async function refreshHome() {
  const home = await api.home()
  roots.value = home.roots
  nodesDir.value = home.nodes_dir
  orphans.value = (await api.orphans()).orphans
}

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

async function openStem(stem) {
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
  })
}

async function goHome() {
  await flushSave()
  withTransition(async () => {
    node.value = null
    view.value = 'home'
    await refreshHome()
    api.setState(null).catch(() => {})
  })
}

function goUp() {
  if (!node.value) return
  if (node.value.parent) openStem(node.value.parent)
  else goHome()
}

async function del() {
  const n = node.value
  if (
    !(await confirmDelete(
      n,
      'Its file, its dash line here, and every subnode file below it are removed.'
    ))
  )
    return
  await api.remove(n.stem)
  if (n.parent) openStem(n.parent)
  else goHome()
}

async function renameNode() {
  const n = node.value
  const name = prompt('New name', n.name)
  if (!name || !name.trim() || name.trim() === n.name) return
  try {
    // the rename cascades through descendant filenames; navigate to the new stem
    const { stem } = await api.rename(n.stem, name.trim())
    await openStem(stem)
  } catch (e) {
    alert(e.message)
  }
}

async function moveToRoot() {
  const n = node.value
  if (!n.parent) return
  try {
    // the move cascades through descendant filenames; stay on the node
    await flushSave()
    const { stem } = await api.move(n.stem, null)
    setNode(await api.node(stem))
  } catch (e) {
    alert(e.message)
  }
}

async function delChild(child) {
  if (!(await confirmDelete(child))) return
  // the scratch edits THIS node's prose — save pending edits first
  await flushSave()
  await api.remove(child.stem)
  setNode(await api.node(node.value.stem))
}

async function delRoot(root) {
  if (!(await confirmDelete(root))) return
  await api.remove(root.stem)
  await refreshHome()
}

// how big the subtree is that a delete would take too
async function subtreeWarning(stem) {
  const { size } = await api.size(stem)
  if (size < 2) return ''
  const rest = size - 1
  return (
    `\n\nIts subtree holds ${rest} more node${rest === 1 ? '' : 's'}` +
    ' — they go too.'
  )
}

// every delete confirms the same way: the target's name, what goes
// with it, and that it cannot be undone
async function confirmDelete(target, detail = '') {
  const extra = await subtreeWarning(target.stem)
  const lead = detail ? `${detail} ` : ''
  return confirm(
    `Delete “${target.name}”?${extra}\n\n${lead}This cannot be undone.`
  )
}

// --- drag & drop: drop a card onto another to re-parent it ---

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
  try {
    // the move scratches THIS node's prose — save pending edits first
    if (view.value === 'node') await flushSave()
    await api.move(stem, target.stem)
    if (view.value === 'node') setNode(await api.node(node.value.stem))
    else await refreshHome()
  } catch (e) {
    alert(e.message)
  }
}

async function setStatus(s) {
  setNode(await api.setStatus(node.value.stem, s))
}

// --- card status chip: click rotates todo → doing → done → todo ---

async function rotateStatus(c) {
  const next = { todo: 'doing', doing: 'done', done: 'todo' }[c.status] || 'todo'
  c.status = next // optimistic — trivial PATCH, and the push reconciles anyway
  try {
    await api.setStatus(c.stem, next)
  } catch (e) {
    alert(e.message)
  }
}

// --- prose save (debounced, then flushed on navigation) ---

function onProseInput() {
  dirty.value = true
  clearTimeout(saveTimer)
  saveTimer = setTimeout(flushSave, 700)
}

async function flushSave() {
  clearTimeout(saveTimer)
  if (!dirty.value || !node.value || !node.value.exists) return
  // ask the server what this save would do: renames cascade silently,
  // deletions need the same confirm as the delete button
  const plan = await api.previewDiff(node.value.stem, node.value.prose)
  if (plan.deletions.length) {
    // the removed nodes' stems are known from the last server read
    const byName = new Map(node.value.children.map((c) => [c.name, c.stem]))
    const sizes = await Promise.all(
      plan.deletions.map((n) =>
        byName.has(n) ? api.size(byName.get(n)).then((r) => r.size) : 1
      )
    )
    const total = sizes.reduce((a, b) => a + b, 0)
    const withSubtrees =
      total > plan.deletions.length
        ? ` Together with their subtrees that is ${total} nodes.`
        : ''
    const msg =
      `You removed the subnode line(s): ${plan.deletions.join(', ')}.` +
      withSubtrees + '\n\n' +
      'Those nodes and their whole subtrees will be deleted permanently. Proceed?'
    if (!confirm(msg)) {
      node.value.prose = lastSavedProse // put the lines back
      dirty.value = false
      return
    }
  }
  dirty.value = false
  // the PUT returns the parsed node — the ghost appears instantly,
  // without waiting for the websocket push
  const data = await api.saveProse(node.value.stem, node.value.prose)
  lastSavedProse = data.prose
  if (!dirty.value) node.value = data
}

// --- capture: two-part act, ⏎ = todo, ⇧⏎ = plain note ---

async function submitCapture() {
  const name = capture.value.trim()
  if (!name) return
  try {
    await api.capture(view.value === 'node' ? node.value.stem : null, name)
    capture.value = ''
    if (view.value === 'node') setNode(await api.node(node.value.stem))
    else await refreshHome()
  } catch (e) {
    alert(e.message)
  }
}

// --- nodes directory: real filesystem navigation (settings page) ---

let settingsReturn = 'home' // where the gear was opened from
let dirSwitched = false // a forest switch invalidates the return position

async function openBrowser() {
  // the backend decides where the walk starts: the current forest
  browse.value = await api.browse()
}

async function browseTo(dir) {
  browse.value = await api.browse(dir)
}

async function browseUp() {
  if (browse.value.parent) browse.value = await api.browse(browse.value.parent)
}

async function switchToForest(dir) {
  if (dir !== nodesDir.value) {
    try {
      const res = await api.setNodesDir(dir)
      dirSwitched = true // back now restores the NEW forest's own position
      nodesDir.value = res.dir
      await refreshForests()
    } catch (e) {
      alert(e.message)
      await refreshForests()
      return
    }
  }
  await leaveSettings() // choosing a path takes you there
}

async function removeForest(dir) {
  // forgets the list entry only — the files on disk stay untouched
  try {
    await api.removeForest(dir)
    await refreshForests()
  } catch (e) {
    alert(e.message)
  }
}

async function chooseHere() {
  const dir = browse.value.dir
  browse.value = null
  await switchToForest(dir)
}

async function refreshForests() {
  const state = await api.state()
  forests.value = state.forests
  nodesDir.value = state.nodes_dir
}

async function goSettings() {
  // pending prose edits first — the settings view is a different page
  if (view.value === 'node') await flushSave()
  settingsReturn = view.value
  withTransition(async () => {
    view.value = 'settings'
    // path, list, and each forest's own position, in one request
    const state = await api.state()
    nodesDir.value = state.nodes_dir
    forests.value = state.forests
  })
}

async function leaveSettings() {
  let stem = null
  if (dirSwitched) {
    // the switch made the return position meaningless — the new
    // forest's own last position takes over, exactly like an app start
    dirSwitched = false
    stem = (await api.state()).last_position
  } else if (settingsReturn === 'node' && node.value) {
    stem = node.value.stem
  }
  settingsReturn = 'home'
  if (stem) {
    await openStem(stem) // owns its transition, freshens the node
  } else {
    await goHome()
  }
}

// --- websocket push: external edits re-render the view ---

function connectWs() {
  ws = new WebSocket(`ws://${location.host}/api/ws`)
  ws.onmessage = () => refresh()
  ws.onclose = () => setTimeout(connectWs, 1500)
}

async function refresh() {
  if (view.value === 'node' && node.value) {
    const data = await api.node(node.value.stem)
    if (!dirty.value) setNode(data) // don't clobber unsaved edits
  } else if (view.value === 'home') {
    await refreshHome()
  }
}

async function sweep() {
  if (!orphans.value.length) return
  const msg =
    `Sweep ${orphans.value.length} orphan file(s)?\n\n` +
    orphans.value.join('\n') +
    '\n\nOrphans are files nothing in the tree reaches — usually ' +
    'leftovers from edits made outside the app. This cannot be undone.'
  if (!confirm(msg)) return
  await api.sweep()
  await refreshHome()
}

async function promoteOrphan(name) {
  // escape the underscores — the raw text becomes one root name,
  // the file's content untouched
  try {
    await api.promoteOrphan(name)
    await refreshHome()
  } catch (e) {
    alert(e.message)
  }
}

onMounted(async () => {
  connectWs()
  const state = await api.state()
  if (state.last_position) {
    try {
      await openStem(state.last_position)
      return
    } catch {}
  }
  await goHome()
})

onBeforeUnmount(() => {
  flushSave()
  if (ws) ws.close()
})
</script>

<template>
  <div class="app">
    <!-- home: a view, not a file -->
    <div v-if="view === 'home'">
      <header class="top">
        <span class="brand">keeping-track</span>
        <button
          class="btn gear"
          title="settings — the nodes folder lives here"
          @click="goSettings"
        >
          ⚙
        </button>
      </header>
      <ul class="cards">
        <li
          v-for="r in roots"
          :key="r.stem"
          draggable="true"
          :class="{ dragging: dragging === r.stem, 'drop-target': dragOver === r.stem }"
          @dragstart="onDragStart($event, r.stem)"
          @dragend="onDragEnd"
          @dragover.prevent="dragOver = r.stem"
          @drop="onDrop($event, r)"
          @click="openStem(r.stem)"
        >
          <button
            class="row-del"
            title="delete this root — its whole subtree is removed"
            @click.stop="delRoot(r)"
          >
            ✕
          </button>
          <div class="card-name">{{ r.name }}</div>
          <div v-if="r.hint" class="card-hint">{{ r.hint }}</div>
          <div class="card-foot">
            <span
              v-if="r.n_children"
              class="kids"
              :title="`${r.n_children} direct child${r.n_children === 1 ? '' : 'ren'}`"
            >
              <span
                v-for="(s, i) in r.statuses.slice(0, 5)"
                :key="i"
                class="dot"
                :class="s || 'plain'"
              ></span>
              <span v-if="r.n_children > 5" class="kids-n">{{ r.n_children }}</span>
            </span>
            <span
              v-if="r.status"
              class="chip"
              :class="r.status"
              title="click to rotate the status"
              @click.stop="rotateStatus(r)"
            >{{ r.status }}</span>
          </div>
        </li>
      </ul>
      <p v-if="!roots.length" class="empty">
        The forest is empty. Capture a root below.
      </p>
      <button
        v-if="orphans.length"
        class="btn sweep"
        title="delete files nothing in the tree reaches"
        @click="sweep"
      >
        🧹 sweep {{ orphans.length }} orphan{{ orphans.length === 1 ? '' : 's' }}
      </button>
      <ul v-if="orphans.length" class="orphan-list">
        <li v-for="o in orphans" :key="o">
          <button
            class="orphan-add"
            title="make this a root — its underscores are escaped (doubled)"
            @click="promoteOrphan(o)"
          >
            +
          </button>
          <code>{{ o }}</code>
        </li>
      </ul>
      <div class="capture">
        <input
          v-model="capture"
          placeholder="+ new root …"
          @keydown.enter.exact.prevent="submitCapture()"
        />
        <span class="hint">⏎ add a root</span>
      </div>
    </div>

    <!-- the settings page: the forest's location -->
    <div v-else-if="view === 'settings'">
      <header class="top">
        <div class="actions">
          <button class="btn" title="back to the forest" @click="leaveSettings">← back</button>
        </div>
        <span class="brand">settings</span>
      </header>
      <h2 class="settings-title">nodes folder</h2>
      <div class="nodes-dir">
        <span class="path-text" :title="nodesDir">{{ nodesDir }}</span>
        <button class="btn" title="walk the filesystem and choose a folder" @click="openBrowser">
          choose
        </button>
      </div>
      <ul v-if="forests.length" class="forest-list">
        <li v-for="f in forests" :key="f.nodes_dir">
          <div class="forest-row" :class="{ current: f.nodes_dir === nodesDir }">
            <button
              class="forest-go"
              :title="f.last_position ? `resume at ${f.last_position}` : 'no position saved'"
              @click="switchToForest(f.nodes_dir)"
            >
              <span class="forest-path">{{ f.nodes_dir }}</span>
              <span v-if="f.last_position" class="forest-pos">{{ f.last_position }}</span>
              <span v-else-if="f.nodes_dir === nodesDir" class="forest-pos">in use</span>
            </button>
            <button
              class="row-del"
              title="forget this folder — your files stay untouched"
              @click="removeForest(f.nodes_dir)"
            >
              ✕
            </button>
          </div>
        </li>
      </ul>
      <p class="settings-hint">
        Every folder you have ever chosen, each remembering its own last
        position — pick one to switch. <b>choose</b> walks the real
        filesystem for anything new.
      </p>
    </div>

    <!-- the node page -->
    <div v-else-if="node">
      <header class="top">
        <div class="actions">
          <button class="btn" title="jump to the home view" @click="goHome">⌂ home</button>
          <button class="btn" title="go to the parent" @click="goUp">↑ up</button>
        </div>
        <nav class="crumbs">
          <template v-for="(c, i) in node.crumbs" :key="c.stem">
            <span v-if="i" class="sep">/</span>
            <button class="link" @click="openStem(c.stem)">{{ c.name }}</button>
          </template>
        </nav>
        <div class="actions">
          <button
            v-if="node.parent"
            class="btn"
            title="move this node to the root level — its subtree follows"
            @click="moveToRoot"
          >
            ⤒ root
          </button>
          <button class="btn" title="rename — cascades through descendant filenames" @click="renameNode">✎ rename</button>
          <button class="btn danger" title="the clean two-file delete" @click="del">✕ del</button>
          <button class="btn gear" title="settings — the nodes folder lives here" @click="goSettings">⚙</button>
        </div>
      </header>

      <div class="status-row">
        <span class="label">status:</span>
        <div class="segmented">
          <button
            v-for="s in ['todo', 'doing', 'done']"
            :key="s"
            class="seg"
            :class="[s, { active: node.status === s }]"
            @click="setStatus(s)"
          >
            {{ s }}
          </button>
          <button
            class="seg unset"
            :class="{ active: !node.status }"
            title="remove the status line — the file becomes a plain note"
            @click="setStatus(null)"
          >
            —
          </button>
        </div>
      </div>

      <textarea
        class="prose"
        v-model="node.prose"
        @input="onProseInput"
        @blur="flushSave"
        placeholder="Free prose. Lines starting with “- ” declare subnodes."
      ></textarea>

      <section v-if="node.children.length" class="subnodes">
        <h2>subnodes</h2>
        <ul class="cards">
          <li
            v-for="(c, i) in node.children"
            :key="i"
            :draggable="c.exists"
            :class="{ 'is-ghost': !c.exists, dragging: dragging === c.stem, 'drop-target': dragOver === c.stem }"
            @dragstart="onDragStart($event, c.stem)"
            @dragend="onDragEnd"
            @dragover.prevent="c.exists && (dragOver = c.stem)"
            @drop="onDrop($event, c)"
            @click="openStem(c.stem)"
          >
            <button
              class="row-del"
              title="delete this subnode — its whole subtree is removed"
              @click.stop="delChild(c)"
            >
              ✕
            </button>
            <div class="card-name" :class="{ ghost: !c.exists }">{{ c.name }}</div>
            <div v-if="c.hint" class="card-hint">{{ c.hint }}</div>
            <div class="card-foot">
              <span
                v-if="c.n_children"
                class="kids"
                :title="`${c.n_children} direct child${c.n_children === 1 ? '' : 'ren'}`"
              >
                <span
                  v-for="(s, i) in c.statuses.slice(0, 5)"
                  :key="i"
                  class="dot"
                  :class="s || 'plain'"
                ></span>
                <span v-if="c.n_children > 5" class="kids-n">{{ c.n_children }}</span>
              </span>
              <span v-if="!c.exists" class="chip unwritten">unwritten</span>
              <span
                v-else-if="c.status"
                class="chip"
                :class="c.status"
                title="click to rotate the status"
                @click.stop="rotateStatus(c)"
              >{{ c.status }}</span>
            </div>
          </li>
        </ul>
      </section>

      <div class="capture">
        <input
          v-model="capture"
          placeholder="+ capture …"
          @keydown.enter.exact.prevent="submitCapture()"
        />
        <span class="hint">⏎ add a child</span>
      </div>
    </div>

    <!-- the folder browser: a backend-driven walk of the real filesystem -->
    <div v-if="browse" class="modal-veil" @click.self="browse = null">
      <div class="browser">
        <header class="browser-top">
          <button
            class="btn"
            title="up one level"
            :disabled="!browse.parent"
            @click="browseUp"
          >
            ↑ up
          </button>
          <span class="browser-path" :title="browse.dir">{{ browse.dir }}</span>
        </header>
        <ul class="browser-list">
          <li v-for="d in browse.dirs" :key="d">
            <button class="browser-row" :title="d" @click="browseTo(browse.dir + '/' + d)">
              {{ d }}/
            </button>
          </li>
          <li v-if="!browse.dirs.length" class="browser-empty">no subfolders here</li>
        </ul>
        <footer class="browser-foot">
          <button class="btn" @click="browse = null">cancel</button>
          <button class="btn" title="make this folder the nodes folder" @click="chooseHere">
            choose this folder
          </button>
        </footer>
      </div>
    </div>
  </div>
</template>
