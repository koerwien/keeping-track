// websocket push: external edits re-render the view, and navigation
// announcements are followed — every tab lands on the node the last
// navigation opened. reconnects 1.5s after a drop (e.g. a server restart)
export function useWebsocket(refresh, follow) {
  let ws = null

  function connectWs() {
    ws = new WebSocket(`ws://${location.host}/api/ws`)
    ws.onmessage = (event) => {
      let message = null
      try {
        message = JSON.parse(event.data)
      } catch {
        return
      }
      if (message.type === 'navigated') follow(message.stem)
      else refresh()
    }
    ws.onclose = () => setTimeout(connectWs, 1500)
  }

  // announce a navigation: the backend relays it to every tab, this one
  // included — its own echo is absorbed by the follow guard
  function announceStem(stem) {
    if (ws && ws.readyState === WebSocket.OPEN) {
      ws.send(JSON.stringify({ type: 'navigated', stem }))
    }
  }

  function closeWs() {
    if (ws) ws.close()
  }

  return { connectWs, closeWs, announceStem }
}
