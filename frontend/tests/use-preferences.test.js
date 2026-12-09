// The per-forest preferences. The contract that matters is hydration being
// complete: an app start and a forest switch both land in `applyState`, and
// a field missing from it silently keeps the previous forest's value.

import { describe, expect, it, vi, beforeEach } from 'vitest'
import { usePreferences } from '../src/composables/usePreferences'
import { DEFAULT_EMPHASIS } from '../src/graph/proximity'
import { api } from '../src/api'

vi.mock('../src/api', () => ({
  api: {
    setPreference: vi.fn(async (key, active) => ({ active })),
    setTreeEmphasis: vi.fn(async (amount) => ({ amount })),
    setPinnedPositions: vi.fn(async (positions) => ({ positions })),
    node: vi.fn(),
    setVisitHistory: vi.fn(async () => ({})),
  },
}))

// the preferences table under test: every per-forest field the server sends
const FULL_STATE = {
  hide_archived: false,
  capture_todo: true,
  verbose_merge: true,
  child_panel_always_open: true,
  pin_dragged_nodes: true,
  auto_sync: false,
  follow_layout: false,
  tree_view: true,
  tree_emphasis: 0.75,
  pinned_positions: { root: { x: 1, y: 2 } },
  state: { tree_expanded: true, camera: { x: 100, y: 50, k: 1.25 } },
}

function setUp() {
  const refresh = vi.fn(async () => {})
  return { prefs: usePreferences({ refresh }), refresh }
}

beforeEach(() => {
  vi.clearAllMocks()
  globalThis.alert = vi.fn()
})

describe('usePreferences hydration', () => {
  it('restores every per-forest field from one /api/state payload', () => {
    const { prefs } = setUp()
    prefs.applyState(FULL_STATE)
    expect(prefs.hideArchived.value).toBe(false)
    expect(prefs.captureTodo.value).toBe(true)
    expect(prefs.verboseMerge.value).toBe(true)
    expect(prefs.childPanelAlwaysOpen.value).toBe(true)
    expect(prefs.pinDraggedNodes.value).toBe(true)
    expect(prefs.autoSync.value).toBe(false)
    expect(prefs.followLayout.value).toBe(false)
    expect(prefs.treeView.value).toBe(true)
    expect(prefs.treeEmphasis.value).toBe(0.75)
    expect(prefs.pinnedPositions.value).toEqual({ root: { x: 1, y: 2 } })
    expect(prefs.treeExpanded.value).toBe(true)
    expect(prefs.treeCamera.value).toEqual({ x: 100, y: 50, k: 1.25 })
  })

  it('falls back for a forest that has never saved the map layout', () => {
    const { prefs } = setUp()
    prefs.applyState({})
    expect(prefs.hideArchived.value).toBe(false)
    expect(prefs.autoSync.value).toBe(false)
    expect(prefs.followLayout.value).toBe(false)
    expect(prefs.treeView.value).toBe(false)
    expect(prefs.treeEmphasis.value).toBe(DEFAULT_EMPHASIS)
    expect(prefs.pinnedPositions.value).toEqual({})
    expect(prefs.treeExpanded.value).toBe(false)
    expect(prefs.treeCamera.value).toBe(null)
  })

  it('replaces the whole set, not a subset (the forest-switch shape)', () => {
    const { prefs } = setUp()
    prefs.applyState(FULL_STATE)
    prefs.applyState({ hide_archived: true, auto_sync: true })
    // the fields the payload left out are cleared, never carried over
    expect(prefs.hideArchived.value).toBe(true)
    expect(prefs.autoSync.value).toBe(true)
    expect(prefs.captureTodo.value).toBe(false)
    expect(prefs.treeView.value).toBe(false)
    expect(prefs.treeExpanded.value).toBe(false)
    expect(prefs.treeCamera.value).toBe(null)
    expect(prefs.pinnedPositions.value).toEqual({})
  })
})

describe('usePreferences toggles', () => {
  it('offers one toggle per boolean, keyed by the server preference name', () => {
    const { prefs } = setUp()
    expect(Object.keys(prefs.toggles).sort()).toEqual([
      'auto_sync',
      'capture_todo',
      'child_panel_always_open',
      'follow_layout',
      'hide_archived',
      'pin_dragged_nodes',
      'verbose_merge',
    ])
  })

  it('asks for the flip, adopts the server answer, and re-renders', async () => {
    const { prefs, refresh } = setUp()
    await prefs.toggles.capture_todo()
    expect(api.setPreference).toHaveBeenCalledWith('capture_todo', true)
    expect(prefs.captureTodo.value).toBe(true)
    expect(refresh).toHaveBeenCalledTimes(1)
  })

  it('trusts the stored value even when it disagrees with the flip', async () => {
    const { prefs } = setUp()
    // e.g. the server clamps the request: the answer is what every tab sees
    api.setPreference.mockResolvedValueOnce({ active: false })
    await prefs.toggles.capture_todo()
    expect(prefs.captureTodo.value).toBe(false)
  })

  it('reports a failed toggle through the one loud path', async () => {
    const { prefs } = setUp()
    api.setPreference.mockRejectedValueOnce(new Error('unknown preference'))
    await expect(prefs.toggles.verbose_merge()).resolves.toBeUndefined()
    expect(globalThis.alert).toHaveBeenCalledWith('unknown preference')
  })
})

describe('usePreferences tree_view and the map layout', () => {
  it('sets tree_view explicitly and returns what the server stored', async () => {
    const { prefs, refresh } = setUp()
    await expect(prefs.setTreeView(true)).resolves.toBe(true)
    expect(api.setPreference).toHaveBeenCalledWith('tree_view', true)
    expect(prefs.treeView.value).toBe(true)
    // the caller navigates next; that navigation re-reads the payloads
    expect(refresh).not.toHaveBeenCalled()
  })

  it('saves the focus strength locally and on the server', async () => {
    const { prefs } = setUp()
    await prefs.saveTreeEmphasis(1)
    expect(prefs.treeEmphasis.value).toBe(1)
    expect(api.setTreeEmphasis).toHaveBeenCalledWith(1)
  })

  it('a pending slider save lands on the forest being left before a switch', async () => {
    const { prefs } = setUp()
    let currentForest = 'A'
    const saved = { A: 0.25, B: 0.5 }
    let release
    const gate = new Promise((resolve) => { release = resolve })
    api.setTreeEmphasis.mockImplementation(async (amount) => {
      await gate
      saved[currentForest] = amount
      return { amount }
    })

    const saving = prefs.saveTreeEmphasis(0.75)
    // the forest switch runs `flushTreeEmphasis()` before `switchToForest`
    const switching = (async () => {
      await prefs.flushTreeEmphasis()
      currentForest = 'B'
    })()
    release()
    await Promise.all([saving, switching])

    expect(saved).toEqual({ A: 0.75, B: 0.5 })
  })

  it('saves in gesture order; a failed save does not block the rest', async () => {
    const { prefs } = setUp()
    let release
    const gate = new Promise((resolve) => { release = resolve })
    api.setTreeEmphasis
      .mockImplementationOnce(async () => { await gate; return { amount: 0.25 } })
      .mockRejectedValueOnce(new Error('nope'))
      .mockResolvedValueOnce({ amount: 1 })

    const first = prefs.saveTreeEmphasis(0.25)
    const failed = prefs.saveTreeEmphasis(0.5)
    const last = prefs.saveTreeEmphasis(1)
    release()
    await Promise.all([first, failed, last]) // `loud` reports, never rejects
    await prefs.flushTreeEmphasis() // rejects inside are swallowed here

    const amounts = api.setTreeEmphasis.mock.calls.map(([amount]) => amount)
    expect(amounts).toEqual([0.25, 0.5, 1])
    expect(globalThis.alert).toHaveBeenCalledWith('nope')
  })

  it('adds one kept placement to the saved map and adopts the server answer', async () => {
    const { prefs } = setUp()
    prefs.applyState({ pinned_positions: { a: { x: 1, y: 2 } } })
    await prefs.savePinnedPosition({ stem: 'b', x: 3, y: 4 })
    const sent = { a: { x: 1, y: 2 }, b: { x: 3, y: 4 } }
    expect(api.setPinnedPositions).toHaveBeenCalledWith(sent)
    expect(prefs.pinnedPositions.value).toEqual(sent)
  })

  it('overwrites an existing placement for the same stem', async () => {
    const { prefs } = setUp()
    prefs.applyState({ pinned_positions: { a: { x: 1, y: 2 } } })
    await prefs.savePinnedPosition({ stem: 'a', x: 9, y: 8 })
    expect(api.setPinnedPositions).toHaveBeenCalledWith({ a: { x: 9, y: 8 } })
    expect(prefs.pinnedPositions.value).toEqual({ a: { x: 9, y: 8 } })
  })

  it('reports a failed placement save through the one loud path', async () => {
    const { prefs } = setUp()
    api.setPinnedPositions.mockRejectedValueOnce(new Error('nope'))
    await prefs.savePinnedPosition({ stem: 'a', x: 1, y: 2 }) // loud swallows
    expect(globalThis.alert).toHaveBeenCalledWith('nope')
  })
})

describe('usePreferences visit trail', () => {
  it('records a visit and saves it on the server', async () => {
    const { prefs } = setUp()
    prefs.recordVisit('Alpha')
    await prefs.flushVisitHistory()
    expect(api.setVisitHistory).toHaveBeenCalledWith({
      stems: ['Alpha'],
      cursor: 0,
    })
    expect(prefs.visitHistory.value).toEqual({ stems: ['Alpha'], cursor: 0 })
  })

  it('the same stop twice in a row is no visit: no record, no save', async () => {
    const { prefs } = setUp()
    prefs.recordVisit('Alpha')
    await prefs.flushVisitHistory()
    vi.mocked(api.setVisitHistory).mockClear()
    prefs.recordVisit('Alpha') // deduped
    await prefs.flushVisitHistory()
    expect(api.setVisitHistory).not.toHaveBeenCalled()
  })

  it('hydrates the trail from one /api/state payload', () => {
    const { prefs } = setUp()
    prefs.applyState({ visit_history: { stems: ['Alpha', 'Beta'], cursor: 1 } })
    expect(prefs.visitHistory.value).toEqual({ stems: ['Alpha', 'Beta'], cursor: 1 })
  })

  it('a live current stop passes straight through', async () => {
    const { prefs } = setUp()
    prefs.applyState({ visit_history: { stems: ['Alpha'], cursor: 0 } })
    api.node.mockResolvedValueOnce({ exists: true })
    expect(await prefs.liveVisit()).toBe('Alpha')
  })

  it('a dead current stop is pruned, not reopened', async () => {
    const { prefs } = setUp()
    prefs.applyState({ visit_history: { stems: ['Alpha_ghost'], cursor: 0 } })
    api.node.mockResolvedValueOnce({ exists: false })
    expect(await prefs.liveVisit()).toBeNull()
    // the dead stop is gone from the trail, and the prune is saved
    expect(prefs.visitHistory.value).toEqual({ stems: [], cursor: 0 })
    await prefs.flushVisitHistory()
    expect(api.setVisitHistory).toHaveBeenCalledWith({ stems: [], cursor: 0 })
  })

  it('a home stop answers home without asking the server', async () => {
    const { prefs } = setUp()
    prefs.applyState({ visit_history: { stems: ['Alpha', null], cursor: 1 } })
    expect(await prefs.liveVisit()).toBeNull()
    expect(api.node).not.toHaveBeenCalled()
  })

  it('back skips a dead stop and lands on the live one before it', async () => {
    const { prefs } = setUp()
    prefs.applyState({
      visit_history: { stems: ['Alpha', 'Beta_ghost', 'Gamma'], cursor: 2 },
    })
    api.node.mockImplementation(async (stem) => ({ stem, exists: !stem.includes('_ghost') }))
    expect(await prefs.visitBack()).toBe('Alpha')
    // the dead stop is pruned out of the trail
    expect(prefs.visitHistory.value).toEqual({ stems: ['Alpha', 'Gamma'], cursor: 0 })
  })

  it('back answers nothing when there is nowhere to step', async () => {
    const { prefs } = setUp()
    prefs.applyState({ visit_history: { stems: ['Alpha'], cursor: 0 } })
    expect(await prefs.visitBack()).toBeUndefined()
  })

  it('back from a home stop lands on the node before it', async () => {
    const { prefs } = setUp()
    prefs.applyState({ visit_history: { stems: ['Alpha', null], cursor: 1 } })
    api.node.mockResolvedValueOnce({ exists: true })
    expect(await prefs.visitBack()).toBe('Alpha')
  })

  it('back onto a home stop answers home without asking the server', async () => {
    const { prefs } = setUp()
    prefs.applyState({ visit_history: { stems: ['Alpha', null, 'Beta'], cursor: 2 } })
    expect(await prefs.visitBack()).toBeNull()
    expect(api.node).not.toHaveBeenCalled()
  })
})
