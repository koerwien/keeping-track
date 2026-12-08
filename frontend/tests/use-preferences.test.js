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
