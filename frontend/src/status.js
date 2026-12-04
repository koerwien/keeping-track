// the one status cycle: click steps forward, right-click steps back.
// archived is reached only forwards — todo's reverse would wrap to it,
// so todo has no reverse step at all.

// the vocabulary in display order: the node page's status row walks it,
// and it is the same four the backend accepts (forest.STATUS_VOCABULARY)
export const STATUS_ORDER = ['todo', 'doing', 'done', 'archived']

const FORWARD = {
  todo: 'doing',
  doing: 'done',
  done: 'archived',
  archived: 'todo',
}

const BACK = {
  doing: 'todo',
  done: 'doing',
  archived: 'done',
}

export function nextStatus(status) {
  return FORWARD[status] || 'todo'
}

export function previousStatus(status) {
  return BACK[status] || null
}
