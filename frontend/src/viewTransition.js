// Smooth navigation: the browser cross-fades the old and new states
// (View Transition API; instant where unsupported).
import { nextTick } from 'vue'

// A skipped transition is not a failure. A navigation that arrives before
// the running transition has started makes the browser skip it: `ready`
// rejects with an AbortError, while `finished` still fulfils. Anything
// else — an update callback that threw, say — must stay loud, so it
// rejects the promise this returns (callers ignore it, which leaves the
// rejection unhandled and visible).
function unlessAborted(error) {
  if (error?.name !== 'AbortError') throw error
}

export function withTransition(update) {
  if (!document.startViewTransition) {
    update()
    return
  }
  const transition = document.startViewTransition(async () => {
    await update()
    await nextTick() // the DOM must reflect the new state before the snapshot
  })
  // both are settled here: `ready` also rejects when the transition never
  // starts, and `finished` when the update callback failed
  return Promise.all([
    transition.ready.catch(unlessAborted),
    transition.finished.catch(unlessAborted),
  ])
}
