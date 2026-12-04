// A saved position is a memory, not a command: it is only worth reopening
// while its note still exists. Opening a missing stem materializes it (the
// ghost rule), and a saved position can outlive a note that was deleted or
// renamed elsewhere — so reopening one blindly would reinvent an empty file
// no dash line declares, an orphan, on every load. A dead position is
// forgotten here; the caller decides where to go instead.
import { api } from './api'

export async function livePosition(stem) {
  if (!stem) return null
  const data = await api.node(stem)
  if (data.exists) return stem
  api.setState(null).catch(() => {})
  return null
}
