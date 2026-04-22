import { useCallback, useEffect, useRef, useState } from "react"

type WsStatus = "disconnected" | "connecting" | "connected"

export function useWebSocket(opts: {
  url: string
  onMessage: (msg: any) => void
  onOpen?: () => void
}): {
  status: WsStatus
  sendJson: (data: any) => void
} {
  const { url, onMessage, onOpen } = opts
  const wsRef = useRef<WebSocket | null>(null)
  const [status, setStatus] = useState<WsStatus>("disconnected")
  const onMessageRef = useRef(onMessage)
  const onOpenRef = useRef(onOpen)
  onMessageRef.current = onMessage
  onOpenRef.current = onOpen

  useEffect(() => {
    let cancelled = false
    let retry = 0
    let retryTimer: number | null = null

    const connect = () => {
      if (cancelled) return
      setStatus("connecting")
      const ws = new WebSocket(url)
      wsRef.current = ws

      ws.onopen = () => {
        retry = 0
        setStatus("connected")
        onOpenRef.current?.()
      }

      ws.onmessage = (ev) => {
        try {
          const ret = onMessageRef.current(JSON.parse(ev.data))
          // onMessage is allowed to be async; avoid unhandled rejections.
          if (ret && typeof (ret as any).then === "function") (ret as Promise<any>).catch(() => {})
        } catch {
          // ignore
        }
      }

      ws.onclose = () => {
        wsRef.current = null
        setStatus("disconnected")
        const delay = Math.min(2000, 250 * Math.pow(2, retry++))
        retryTimer = window.setTimeout(connect, delay)
      }

      ws.onerror = () => {
        // let close handler reconnect
      }
    }

    connect()

    return () => {
      cancelled = true
      if (retryTimer) window.clearTimeout(retryTimer)
      wsRef.current?.close()
      wsRef.current = null
    }
  }, [url])

  const sendJson = useCallback((data: any) => {
    const ws = wsRef.current
    if (!ws || ws.readyState !== WebSocket.OPEN) return
    ws.send(JSON.stringify(data))
  }, [])

  return { status, sendJson }
}
