<script setup>
// One page, two views: home (the roots) or the current node (DESIGN.md §3).
import { ref, onMounted, onBeforeUnmount } from 'vue'
import { api } from './api'

const view = ref('home') // 'home' | 'node'
const node = ref(null) // the current node
const roots = ref([]) // home list
const capture = ref('')
const dirty = ref(false)
let saveTimer = null
let ws = null

async function refreshHome() {
  roots.value = (await api.home()).roots
}

async function openStem(stem) {
  await flushSave()
  let data = await api.node(stem)
  if (!data.exists) {
    // ghosts materialize on open; orphans are adopted, never overwritten
    await api.resolve(stem)
    data = await api.node(stem)
  }
  node.value = data
  view.value = 'node'
  api.setState(stem).catch(() => {})
}

async function goHome() {
  await flushSave()
  node.value = null
  view.value = 'home'
  await refreshHome()
  api.setState(null).catch(() => {})
}

function goUp() {
  if (!node.value) return
  if (node.value.parent) openStem(node.value.parent)
  else goHome()
}

async function del() {
  const n = node.value
  const msg =
    `Delete “${n.name}”?\n\n` +
    'Its file is removed and its dash line is scratched from the parent. ' +
    'Its own children survive on disk, hidden. This cannot be undone.'
  if (!confirm(msg)) return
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

async function delChild(child) {
  if (!confirm(`Delete “${child.name}”? This cannot be undone.`)) return
  // the scratch edits THIS node's prose — save pending edits first
  await flushSave()
  await api.remove(child.stem)
  node.value = await api.node(node.value.stem)
}

async function setStatus(s) {
  node.value = await api.setStatus(node.value.stem, s)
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
  dirty.value = false
  // the PUT returns the parsed node — the ghost appears instantly,
  // without waiting for the websocket push
  const data = await api.saveProse(node.value.stem, node.value.prose)
  if (!dirty.value) node.value = data
}

// --- capture: two-part act, ⏎ = todo, ⇧⏎ = plain note ---

async function submitCapture(status) {
  const name = capture.value.trim()
  if (!name) return
  try {
    await api.capture(view.value === 'node' ? node.value.stem : null, name, status)
    capture.value = ''
    if (view.value === 'node') node.value = await api.node(node.value.stem)
    else await refreshHome()
  } catch (e) {
    alert(e.message)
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
    if (!dirty.value) node.value = data // don't clobber unsaved edits
  } else if (view.value === 'home') {
    await refreshHome()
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
      </header>
      <ul class="list">
        <li v-for="(r, i) in roots" :key="r.stem">
          <button class="link" @click="openStem(r.stem)">▸ {{ r.name }}</button>
          <span v-if="r.status" class="chip" :class="r.status">{{ r.status }}</span>
          <span v-else class="chip">note</span>
        </li>
      </ul>
      <p v-if="!roots.length" class="empty">
        The forest is empty. Capture a root below — ⏎ makes it a task, ⇧⏎ a note.
      </p>
      <div class="capture">
        <input
          v-model="capture"
          placeholder="+ new root …"
          @keydown.enter.exact.prevent="submitCapture('todo')"
          @keydown.shift.enter.prevent="submitCapture(null)"
        />
        <span class="hint">⏎ todo · ⇧⏎ note</span>
      </div>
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
          <button class="btn" title="rename — cascades through descendant filenames" @click="renameNode">✎ rename</button>
          <button class="btn danger" title="the clean two-file delete" @click="del">✕ del</button>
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
        <ul class="list">
          <li v-for="(c, i) in node.children" :key="i">
            <button class="link" :class="{ ghost: !c.exists }" @click="openStem(c.stem)">
              ▸ {{ c.name }}
            </button>
            <span v-if="!c.exists" class="chip unwritten">unwritten</span>
            <span v-else-if="c.status" class="chip" :class="c.status">{{ c.status }}</span>
            <button
              class="row-del"
              title="delete this subnode — its file is removed, its dash line scratched here"
              @click="delChild(c)"
            >
              ✕
            </button>
          </li>
        </ul>
      </section>

      <div class="capture">
        <input
          v-model="capture"
          placeholder="+ capture …"
          @keydown.enter.exact.prevent="submitCapture('todo')"
          @keydown.shift.enter.prevent="submitCapture(null)"
        />
        <span class="hint">⏎ todo · ⇧⏎ note</span>
      </div>
    </div>
  </div>
</template>
