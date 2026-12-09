// Thin client over the backend API. All stems are prebuilt server-side —
// the frontend never reimplements the underscore-escape logic.

async function request(url, options) {
  const res = await fetch(url, options)
  if (!res.ok) {
    let detail = res.statusText
    try {
      detail = (await res.json()).detail || detail
    } catch {}
    throw new Error(detail)
  }
  return res.status === 204 ? null : res.json()
}

const json = (method, body) => ({
  method,
  headers: { 'Content-Type': 'application/json' },
  body: JSON.stringify(body),
})

const enc = encodeURIComponent

export const api = {
  home: () => request('/api/home'),
  forest: () => request('/api/forest'),
  node: (stem) => request(`/api/node/${enc(stem)}`),
  pinned: () => request('/api/pinned'),
  togglePin: (stem) => request(`/api/node/${enc(stem)}/pin`, { method: 'POST' }),
  setPinnedOrder: (order) => request('/api/pinned/order', json('POST', { order })),
  resolve: (stem, status = null) =>
    request(`/api/node/${enc(stem)}/resolve`, json('POST', { status })),
  saveProse: (stem, prose) => request(`/api/node/${enc(stem)}`, json('PUT', { prose })),
  setStatus: (stem, status) => request(`/api/node/${enc(stem)}`, json('PATCH', { status })),
  archiveDone: (stem) => request(`/api/node/${enc(stem)}/archive-done`, { method: 'POST' }),
  deleteArchived: (stem) => request(`/api/node/${enc(stem)}/delete-archived`, { method: 'POST' }),
  archived: (stem) => request(`/api/node/${enc(stem)}/archived`),
  setPreference: (key, active) => request(`/api/preferences/${key}`, json('PUT', { active })),
  capture: (parent, name, status) => request('/api/capture', json('POST', { parent, name, status })),
  setNodesDir: (dir) => request('/api/nodes-dir', json('POST', { dir })),
  removeForest: (dir) => request('/api/nodes-dir', json('DELETE', { dir })),
  openDir: (dir) => request('/api/open-dir', json('POST', { dir })),
  browse: (dir) => request(`/api/browse${dir ? `?dir=${enc(dir)}` : ''}`),
  move: (stem, parent) => request(`/api/node/${enc(stem)}/move`, json('POST', { parent })),
  merge: (stem) => request(`/api/node/${enc(stem)}/merge`, { method: 'POST' }),
  remove: (stem) => request(`/api/node/${enc(stem)}`, { method: 'DELETE' }),
  size: (stem) => request(`/api/node/${enc(stem)}/size`),
  orphans: () => request('/api/orphans'),
  sweep: () => request('/api/orphans/sweep', { method: 'POST' }),
  promoteOrphan: (name) => request('/api/orphans/promote', json('POST', { name })),
  rename: (stem, name) =>
    request(`/api/node/${enc(stem)}/rename`, json('POST', { name })),
  previewDiff: (stem, prose) =>
    request(`/api/node/${enc(stem)}/preview-diff`, json('POST', { prose })),
  state: () => request('/api/state'),
  setVisitHistory: (visit_history) =>
    request('/api/state', json('PUT', { visit_history })),
  setTreeEmphasis: (amount) =>
    request('/api/tree-emphasis', json('PUT', { amount })),
  setMapTexture: (texture) => request('/api/map-texture', json('PUT', { texture })),
  setViewState: (state, options = {}) =>
    request('/api/view-state', { ...json('PUT', state), ...options }),
  setPinnedPositions: (positions) =>
    request('/api/pinned-positions', json('PUT', { positions })),
  syncStatus: () => request('/api/sync/status'),
  setSyncRemote: (remote) => request('/api/sync/remote', json('POST', { remote })),
  syncNow: () => request('/api/sync', { method: 'POST' }),
  resetNotes: () => request('/api/sync/reset', { method: 'POST' }),
  saveCredential: (username, password) =>
    request('/api/sync/credential', json('POST', { username, password })),
}
