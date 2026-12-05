import { useEffect, useRef, useState } from 'react'

// In development (npm run dev) the page is on port 5173 but the hub is on 8000.
// After npm run build, the hub serves this page itself, so we use the same host.
export const HUB = import.meta.env.DEV ? 'http://127.0.0.1:8000' : ''
const WS_URL = import.meta.env.DEV
  ? 'ws://127.0.0.1:8000/ws/dashboard'
  : `ws://${window.location.host}/ws/dashboard`

// Keeps a WebSocket open to the hub and returns the latest bundle.
// Reconnects every second if the hub isn't there.
export function useHub() {
  const [bundle, setBundle] = useState(null)
  const [connected, setConnected] = useState(false)
  const retry = useRef(null)

  useEffect(() => {
    let ws
    let stopped = false

    function connect() {
      ws = new WebSocket(WS_URL)
      ws.onopen = () => setConnected(true)
      ws.onmessage = (e) => setBundle(JSON.parse(e.data))
      ws.onclose = () => {
        setConnected(false)
        if (!stopped) retry.current = setTimeout(connect, 1000)
      }
      ws.onerror = () => ws.close()
    }

    connect()
    return () => {
      stopped = true
      clearTimeout(retry.current)
      if (ws) ws.close()
    }
  }, [])

  return { bundle, connected }
}
