// websocket push: external edits re-render the view. holds the
// connection and reconnects 1.5s after a drop (e.g. a server restart)
export function useWebsocket(refresh) {
  let ws = null

  function connectWs() {
    ws = new WebSocket(`ws://${location.host}/api/ws`)
    ws.onmessage = () => refresh()
    ws.onclose = () => setTimeout(connectWs, 1500)
  }

  function closeWs() {
    if (ws) ws.close()
  }

  return { connectWs, closeWs }
}
