// A saved position is reopened only while its note still exists. The rule
// matters because opening a missing stem materializes it — a dead position
// would otherwise recreate an empty file, an orphan, on every load.

import { describe, expect, it, vi, beforeEach } from 'vitest'
import { livePosition } from '../src/position'
import { api } from '../src/api'

vi.mock('../src/api', () => ({
  api: { node: vi.fn(), setState: vi.fn() },
}))

beforeEach(() => {
  vi.clearAllMocks()
  api.setState.mockImplementation(async () => ({}))
})

describe('livePosition', () => {
  it('passes a position whose note still exists straight through', async () => {
    api.node.mockResolvedValueOnce({ stem: 'Alpha', exists: true })
    expect(await livePosition('Alpha')).toBe('Alpha')
    expect(api.node).toHaveBeenCalledWith('Alpha')
    expect(api.setState).not.toHaveBeenCalled()
  })

  it('forgets a position whose note is gone instead of reopening it', async () => {
    api.node.mockResolvedValueOnce({ stem: 'Alpha_ghost', exists: false })
    expect(await livePosition('Alpha_ghost')).toBeNull()
    expect(api.setState).toHaveBeenCalledWith(null)
  })

  it('asks nothing when there is no saved position', async () => {
    expect(await livePosition(null)).toBeNull()
    expect(await livePosition('')).toBeNull()
    expect(api.node).not.toHaveBeenCalled()
    expect(api.setState).not.toHaveBeenCalled()
  })
})
