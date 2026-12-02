// Regression test: the prose-save race. A pending edit to one node must
// never land on another node's stem, and a stale save must never clobber
// the node the user has since opened (the view must not jump back).
//
// Drives the REAL useProseSave composable with a mocked api (deferred
// promises, controlled resolution order) and a copy of App.vue's
// navigation wiring (setNode / openStem / goHome / followStem / refresh).
// The wiring copy mirrors App.vue — if navigation changes there, mirror
// it here.

import { describe, it, expect, vi, beforeEach } from 'vitest'
import { ref } from 'vue'

// --- the deferred-promise api mock ---

function deferred() {
  let resolve, reject
  const promise = new Promise((res, rej) => {
    resolve = res
    reject = rej
  })
  return { promise, resolve, reject }
}

// nodes in the mock forest: A = Agentic AI Training, K = Keep in mind
const proseA = '- Plan\nMonday: Read Anthropic’s Building Effective Agents\n'
const proseK = '- Zahnarzt bis Jahresende\n- Steuer bis 10. Dez\n'
const STEM_A = 'Fokus_Agentic AI Training'
const STEM_K = 'Keep in mind'

const files = {
  [STEM_A]: { prose: proseA, exists: true, children: [] },
  [STEM_K]: { prose: proseK, exists: true, children: [] },
}

// like the backend: read_node(stem) parses the stem it was given
function parsed(stem) {
  return { stem, prose: files[stem].prose, exists: true, children: [] }
}

let calls = []

const { api } = vi.hoisted(() => ({ api: {} }))

vi.mock('../src/api', () => ({ api }))

// the composable under test — the real code
import { useProseSave } from '../src/composables/useProseSave'

// --- a faithful copy of App.vue's wiring (the harness half) ---

function buildWiring() {
  const view = ref('home')
  const node = ref(null)
  const { dirty, markSaved, onProseInput, flushSave } = useProseSave(node)

  function setNode(data) {
    node.value = data
    markSaved(data.prose)
  }

  // withTransition: in the browser this runs the callback async; the
  // harness runs it immediately — the awaits inside are what matter
  async function openStem(stem) {
    await flushSave()
    let data = await api.node(stem)
    if (!data.exists) {
      await api.resolve(stem)
      data = await api.node(stem)
    }
    setNode(data)
    view.value = 'node'
  }

  async function goHome() {
    await flushSave()
    node.value = null
    view.value = 'home'
  }

  function followStem(stem) {
    if (stem) {
      if (view.value === 'node' && node.value?.stem === stem) return
      openStem(stem) // NOT awaited — the websocket path
    } else if (view.value !== 'home') {
      goHome()
    }
  }

  // the websocket refresh (guarded by dirty + stem)
  async function refresh() {
    if (view.value === 'node' && node.value) {
      const stem = node.value.stem
      const data = await api.node(stem)
      if (node.value?.stem !== stem || dirty.value) return
      setNode(data)
    }
  }

  return { view, node, dirty, onProseInput, flushSave, setNode, openStem, goHome, followStem, refresh }
}

// --- the mock api implementation ---

const flushMicrotasks = () => new Promise((r) => setTimeout(r, 0))

// wrap each api fn so every call's deferred is tracked in order
function trackable(kind) {
  return vi.fn((...args) => {
    const d = deferred()
    d.kind = kind
    d.args = args
    allDeferreds.push(d)
    return d.promise
  })
}

const allDeferreds = []

function settle(kind, makeValue) {
  for (const d of allDeferreds) {
    if (d.kind === kind && !d.done) {
      d.done = true
      d.resolve(makeValue(d.args))
    }
  }
}

beforeEach(() => {
  allDeferreds.length = 0
  files[STEM_A].prose = proseA
  files[STEM_K].prose = proseK
  api.previewDiff = trackable('previewDiff')
  api.saveProse = trackable('saveProse')
  api.node = trackable('node')
  api.resolve = trackable('resolve')
  api.setState = vi.fn(() => Promise.resolve())
})

const saveProseCalls = () => allDeferreds.filter((d) => d.kind === 'saveProse').map((d) => d.args)

// settle every pending deferred, looping until quiescent: each resolution
// lets the next continuation run, which may create new deferreds
const settleAll = async () => {
  for (let round = 0; round < 20; round++) {
    const before = allDeferreds.filter((d) => !d.done).length
    settle('previewDiff', (args) => ({ ...parsed(args[0]), exists: true, deletions: [] }))
    settle('node', (args) => parsed(args[0]))
    settle('saveProse', (args) => parsed(args[0]))
    settle('resolve', (args) => parsed(args[0]))
    await flushMicrotasks()
    const after = allDeferreds.filter((d) => !d.done).length
    if (after === 0) break
  }
}

describe('prose-save race', () => {
  it('baseline: type on A, flush, then navigate — every save goes to A, view lands on K', async () => {
    const w = buildWiring()
    w.setNode(parsed(STEM_A))
    w.node.value.prose = proseA // v-model typing
    w.onProseInput()
    const flushing = w.flushSave() // the 700ms debounce fires
    await settleAll()
    const nav = w.openStem(STEM_K)
    await settleAll()
    await flushing
    await nav
    await flushMicrotasks()
    for (const [stem] of saveProseCalls()) {
      expect(stem, 'a save must never leave its node').toBe(STEM_A)
    }
    expect(w.node.value?.stem).toBe(STEM_K)
  })

  it('race: navigate mid-previewDiff — saves still go to A', async () => {
    const w = buildWiring()
    w.setNode(parsed(STEM_A))
    w.node.value.prose = proseA
    w.onProseInput()
    const flushing = w.flushSave() // flushSave #1 in flight
    // the other tab announces a navigation to K; this tab follows
    const nav = w.openStem(STEM_K) // openStem awaits ITS flushSave (#2)
    await settleAll() // both previewDiffs, then both saves
    await settleAll()
    await flushing
    await nav
    await flushMicrotasks()
    for (const [stem] of saveProseCalls()) {
      expect(stem, 'a save must never leave its node').toBe(STEM_A)
    }
  })

  it('BUG: setNode(K) lands mid-save — the PUT-return clobber jumps the view back to A', async () => {
    const w = buildWiring()
    w.setNode(parsed(STEM_A))
    w.node.value.prose = proseA
    w.onProseInput()
    const flushing = w.flushSave() // #1: previewDiff in flight
    settle('previewDiff', (args) => ({ ...parsed(args[0]), exists: true, deletions: [] }))
    await flushMicrotasks()
    // #1 is now in saveProse (dirty=false). The user navigates: the
    // navigation's flushSave returns EARLY, setNode(K) runs mid-save
    const nav = w.openStem(STEM_K)
    await flushMicrotasks() // let openStem reach its api.node await
    settle('node', (args) => parsed(args[0]))
    await flushMicrotasks()
    settle('saveProse', (args) => parsed(args[0]))
    await flushMicrotasks()
    await flushing
    await nav
    await flushMicrotasks()
    for (const [stem] of saveProseCalls()) {
      expect(stem, 'a save must never leave its node').toBe(STEM_A)
    }
    // the view must not silently jump back to the saved node
    expect(w.node.value?.stem, 'the view jumped back to the saved node').toBe(STEM_K)
  })

  it('fixed: after a mid-save navigation the view stays on K — typing goes to K', async () => {
    const w = buildWiring()
    w.setNode(parsed(STEM_A))
    w.node.value.prose = proseA
    w.onProseInput()
    const flushing = w.flushSave()
    settle('previewDiff', (args) => ({ ...parsed(args[0]), exists: true, deletions: [] }))
    await flushMicrotasks()
    const nav = w.openStem(STEM_K)
    await flushMicrotasks() // let openStem reach its api.node await
    settle('node', (args) => parsed(args[0]))
    await flushMicrotasks()
    settle('saveProse', (args) => parsed(args[0]))
    await flushMicrotasks()
    // no jump-back: the user is still on K, and their typing — a paste,
    // a stray keystroke, whatever — goes to the node they are viewing
    expect(w.node.value?.stem, 'the view must stay on the node navigated to').toBe(STEM_K)
    w.node.value.prose = proseK + '- noted\n'
    w.onProseInput()
    const secondFlush = w.flushSave()
    settle('previewDiff', (args) => ({ ...parsed(args[0]), exists: true, deletions: [] }))
    await flushMicrotasks()
    settle('saveProse', (args) => parsed(args[0]))
    await flushing
    await nav
    await secondFlush
    await flushMicrotasks()
    // the first save named the node it was captured on; the second named
    // the node the user was actually viewing — never a mixed pair
    const saves = saveProseCalls()
    expect(saves[0][0]).toBe(STEM_A)
    expect(saves[saves.length - 1][0]).toBe(STEM_K)
  })

  it('race: websocket refresh lands mid-flush', async () => {
    const w = buildWiring()
    w.setNode(parsed(STEM_A))
    w.node.value.prose = proseA
    w.onProseInput()
    const flushing = w.flushSave()
    const refreshing = w.refresh() // a "changed" broadcast arrives
    await settleAll()
    await settleAll()
    await flushing
    await refreshing
    await flushMicrotasks()
    for (const [stem] of saveProseCalls()) {
      expect(stem, 'a save must never leave its node').toBe(STEM_A)
    }
  })
})
