// The tree map's edits. What matters here is what the actions do to the
// open box and to the in-flight guard the websocket refresh reads — the
// file writes themselves are the backend's business.

import { describe, expect, it, vi, beforeEach } from 'vitest'
import { ref } from 'vue'
import { useTreeMapActions } from '../src/composables/useTreeMapActions'
import { api } from '../src/api'
import { archiveDoneChildren, deleteArchivedChildren } from '../src/bulkStatus'

vi.mock('../src/api', () => ({
  api: {
    capture: vi.fn(),
    node: vi.fn(),
    move: vi.fn(),
    rename: vi.fn(),
    remove: vi.fn(),
    resolve: vi.fn(),
  },
}))

vi.mock('../src/bulkStatus', () => ({
  archiveDoneChildren: vi.fn(async () => []),
  deleteArchivedChildren: vi.fn(async () => 0),
}))

function deferred() {
  let resolve, reject
  const promise = new Promise((res, rej) => {
    resolve = res
    reject = rej
  })
  return { promise, resolve, reject }
}

// the actions await flushSave() before they start, so nothing is in flight
// until a tick has passed
const tick = () => new Promise((r) => setTimeout(r, 0))

function setUp(overrides = {}) {
  const node = ref(overrides.node ?? null)
  const deps = {
    node,
    expanded: ref(false),
    selectedStem: ref(null),
    forestNodes: ref(overrides.forestNodes ?? []),
    setNode: vi.fn((data) => {
      node.value = data
    }),
    refreshForest: vi.fn(async () => {}),
    flushSave: vi.fn(async () => {}),
    dirty: ref(overrides.dirty ?? false),
    confirmDelete: vi.fn(async () => overrides.confirm ?? true),
  }
  return { actions: useTreeMapActions(deps), node, deps }
}

beforeEach(() => {
  vi.clearAllMocks()
  // clearAllMocks keeps implementations but not once-queues, so the
  // defaults are restored explicitly for every test
  api.capture.mockImplementation(async () => ({}))
  api.node.mockImplementation(async (stem) => ({ stem, exists: true, prose: '' }))
  api.move.mockImplementation(async () => ({ stem: 'Omega_Beta' }))
  api.rename.mockImplementation(async () => ({ stem: 'Alfa' }))
  api.remove.mockImplementation(async () => null)
  api.resolve.mockImplementation(async () => ({}))
  archiveDoneChildren.mockImplementation(async () => [])
  deleteArchivedChildren.mockImplementation(async () => 0)
  globalThis.alert = vi.fn()
})

describe('useTreeMapActions reparenting a ghost', () => {
  it('a ghost re-parented to the root level materializes before the move', async () => {
    // a root level has no prose to hold the ghost's dash line, so the
    // move endpoint refuses it — the band drop resolves the ghost first
    const { actions } = setUp({
      forestNodes: [
        { stem: 'Omega_ghost', ghost: true },
        { stem: 'Omega', ghost: false },
      ],
    })

    await actions.reparentNode({ stem: 'Omega_ghost', parent: null })

    expect(api.resolve).toHaveBeenCalledWith('Omega_ghost')
    expect(api.move).toHaveBeenCalledWith('Omega_ghost', null)
  })

  it('a real node re-parents without a resolve', async () => {
    const { actions } = setUp({ forestNodes: [{ stem: 'Omega', ghost: false }] })

    await actions.reparentNode({ stem: 'Omega', parent: null })

    expect(api.resolve).not.toHaveBeenCalled()
    expect(api.move).toHaveBeenCalledWith('Omega', null)
  })
})

describe('useTreeMapActions repointing', () => {
  it('stays set while a stem move is in flight, then clears', async () => {
    const pending = deferred()
    api.rename.mockReturnValueOnce(pending.promise)
    const { actions } = setUp({ node: { stem: 'Alpha' } })
    const done = actions.renameTreeNode({ stem: 'Alpha', name: 'Alfa' })
    await tick()
    expect(actions.repointing.value).toBe(1) // the refresh must not close the box now
    pending.resolve({ stem: 'Alfa' })
    await done
    expect(actions.repointing.value).toBe(0)
  })

  it('counts overlapping moves instead of a boolean', async () => {
    const moving = deferred()
    const reparenting = deferred()
    api.rename.mockReturnValueOnce(moving.promise)
    api.move.mockReturnValueOnce(reparenting.promise)
    const { actions } = setUp({ node: { stem: 'Alpha' } })
    const renamed = actions.renameTreeNode({ stem: 'Alpha', name: 'Alfa' })
    const reparented = actions.reparentNode({ stem: 'Omega', parent: null })
    await tick()
    expect(actions.repointing.value).toBe(2)
    moving.resolve({ stem: 'Alfa' })
    await renamed
    expect(actions.repointing.value).toBe(1) // the other move is still running
    reparenting.resolve({ stem: 'Omega_Beta' })
    await reparented
    expect(actions.repointing.value).toBe(0)
  })

  it('clears the guard even when the move fails', async () => {
    api.rename.mockRejectedValueOnce(new Error('clash'))
    const { actions } = setUp({ node: { stem: 'Alpha' } })
    await actions.renameTreeNode({ stem: 'Alpha', name: 'Alfa' })
    expect(actions.repointing.value).toBe(0)
    expect(globalThis.alert).toHaveBeenCalledWith('clash')
  })
})

describe('useTreeMapActions and the open box', () => {
  it('re-points the open box to the renamed stem', async () => {
    const { actions, node } = setUp({ node: { stem: 'Alpha' } })
    await actions.renameTreeNode({ stem: 'Alpha', name: 'Alfa' })
    expect(node.value.stem).toBe('Alfa')
  })

  it('follows a descendant even when a further node is open', async () => {
    const { actions, node } = setUp({ node: { stem: 'Alpha_Kid' } })
    await actions.renameTreeNode({ stem: 'Alpha', name: 'Alfa' })
    expect(node.value.stem).toBe('Alfa_Kid')
  })

  it('never clobbers pending prose in the open box', async () => {
    const { actions, node } = setUp({ node: { stem: 'Alpha', prose: 'edited' }, dirty: true })
    await actions.renameTreeNode({ stem: 'Alpha', name: 'Alfa' })
    expect(node.value.prose).toBe('edited') // not re-read from the server
  })

  it('leaves an unrelated open box alone across a rename', async () => {
    const { actions, node } = setUp({ node: { stem: 'Omega' } })
    await actions.renameTreeNode({ stem: 'Alpha', name: 'Alfa' })
    expect(node.value.stem).toBe('Omega')
  })

  it('closes the box when its own node is deleted', async () => {
    const { actions, node } = setUp({ node: { stem: 'Alpha' } })
    await actions.delTreeNode({ stem: 'Alpha', name: 'Alpha' })
    expect(node.value).toBeNull()
  })

  it('keeps an unrelated open box across a delete', async () => {
    const { actions, node } = setUp({ node: { stem: 'Omega' } })
    await actions.delTreeNode({ stem: 'Alpha', name: 'Alpha' })
    expect(node.value.stem).toBe('Omega')
  })

  it('does nothing when the delete is declined', async () => {
    const { actions, deps } = setUp({ node: { stem: 'Alpha' }, confirm: false })
    await actions.delTreeNode({ stem: 'Alpha', name: 'Alpha' })
    expect(api.remove).not.toHaveBeenCalled()
    expect(deps.flushSave).not.toHaveBeenCalled()
  })
})

describe('useTreeMapActions bulk actions', () => {
  it('refreshes only when a done child was archived', async () => {
    const { actions, deps } = setUp()
    await actions.archiveDoneInTree('Alpha')
    expect(deps.refreshForest).not.toHaveBeenCalled()
    archiveDoneChildren.mockResolvedValueOnce([{ stem: 'Alpha_Kid' }])
    await actions.archiveDoneInTree('Alpha')
    expect(deps.refreshForest).toHaveBeenCalledTimes(1)
  })

  it('flushes pending prose before deleting archived children', async () => {
    const { actions, deps } = setUp()
    await actions.deleteArchivedInTree('Alpha')
    expect(deps.flushSave).toHaveBeenCalled()
    expect(deps.refreshForest).not.toHaveBeenCalled()
    deleteArchivedChildren.mockResolvedValueOnce(2)
    await actions.deleteArchivedInTree('Alpha')
    expect(deps.refreshForest).toHaveBeenCalledTimes(1)
  })
})

describe('useTreeMapActions adding nodes', () => {
  it('re-reads the open box when the child was added to it', async () => {
    const { actions, deps } = setUp({ node: { stem: 'Alpha' } })
    await actions.addChild({ parent: 'Alpha', name: ' Kid ' })
    expect(api.capture).toHaveBeenCalledWith('Alpha', 'Kid', null)
    expect(deps.setNode).toHaveBeenCalled()
  })

  it('leaves the open box alone when the child went elsewhere', async () => {
    const { actions, deps } = setUp({ node: { stem: 'Omega' } })
    await actions.addChild({ parent: 'Alpha', name: 'Kid' })
    expect(deps.setNode).not.toHaveBeenCalled()
  })

  it('ignores a blank name without writing', async () => {
    const { actions } = setUp()
    await actions.addChild({ parent: 'Alpha', name: '   ' })
    await actions.addRoot('  ')
    expect(api.capture).not.toHaveBeenCalled()
  })

  it('runs onDone once the child has landed', async () => {
    // the view's plus key returns a card it expanded to where it was —
    // the callback must wait for the capture, not fire optimistically
    const order = []
    api.capture.mockImplementation(async () => {
      order.push('capture')
      return {}
    })
    const { actions } = setUp({ node: { stem: 'Alpha' } })
    await actions.addChild({ parent: 'Alpha', name: 'Kid', onDone: () => order.push('onDone') })
    expect(order).toEqual(['capture', 'onDone'])
  })

  it('skips onDone when a blank name writes nothing', async () => {
    const onDone = vi.fn()
    const { actions } = setUp({ node: { stem: 'Alpha' } })
    await actions.addChild({ parent: 'Alpha', name: '  ', onDone })
    expect(onDone).not.toHaveBeenCalled()
  })
})
