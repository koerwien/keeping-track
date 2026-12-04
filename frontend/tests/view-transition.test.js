// withTransition drives the browser's View Transition API. The rule worth
// pinning: a transition that a newer navigation supersedes never starts —
// the browser rejects its `ready` with an AbortError (and still fulfils
// `finished`) — and that is not a failure. Everything else must surface.
//
// Measured in Chrome 158: the superseded transition's `ready` rejects and
// `finished` fulfils, so guarding only `finished` fixes nothing.

import { describe, expect, it, vi, beforeEach } from 'vitest'
import { withTransition } from '../src/viewTransition'

const abortError = () =>
  Object.assign(new Error('Transition was skipped. New ViewTransition started'), {
    name: 'AbortError',
  })

// a stand-in for the browser's ViewTransition: the two promises that matter
function fakeTransition({ ready = Promise.resolve(), finished = Promise.resolve() } = {}) {
  return { ready, finished }
}

beforeEach(() => {
  delete globalThis.document
})

describe('withTransition', () => {
  it('runs the update straight away where the API is missing', () => {
    globalThis.document = {}
    const update = vi.fn()
    expect(withTransition(update)).toBeUndefined()
    expect(update).toHaveBeenCalledTimes(1)
  })

  it('runs the update inside the transition, after the snapshot hook', async () => {
    let callback
    globalThis.document = {
      startViewTransition(cb) {
        callback = cb
        return fakeTransition()
      },
    }
    const update = vi.fn(async () => {})
    const done = withTransition(update)
    expect(update).not.toHaveBeenCalled() // the browser calls the callback
    await callback()
    expect(update).toHaveBeenCalledTimes(1)
    await expect(done).resolves.toEqual([undefined, undefined])
  })

  it('treats a superseded transition as done, not as a failure', async () => {
    // the real shape: ready rejects with AbortError, finished fulfils
    globalThis.document = {
      startViewTransition: () => fakeTransition({ ready: Promise.reject(abortError()) }),
    }
    await expect(withTransition(async () => {})).resolves.toEqual([undefined, undefined])
  })

  it('is quiet when both promises abort (an explicit skip)', async () => {
    globalThis.document = {
      startViewTransition: () =>
        fakeTransition({ ready: Promise.reject(abortError()), finished: Promise.reject(abortError()) }),
    }
    await expect(withTransition(async () => {})).resolves.toEqual([undefined, undefined])
  })

  it('reports an update callback that threw', async () => {
    globalThis.document = {
      startViewTransition: () => fakeTransition({ finished: Promise.reject(new Error('boom')) }),
    }
    await expect(withTransition(async () => {})).rejects.toThrow('boom')
  })

  it('reports an unexpected failure while the transition starts', async () => {
    globalThis.document = {
      startViewTransition: () => fakeTransition({ ready: Promise.reject(new Error('ready broke')) }),
    }
    await expect(withTransition(async () => {})).rejects.toThrow('ready broke')
  })
})
