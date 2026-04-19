import { useCallback, useEffect, useMemo, useRef, useState } from "react"
import { ChatFeed, type ChatMessage } from "./ChatFeed"
import { HandoffScreen } from "./HandoffScreen"
import { ProgressBar } from "./ProgressBar"
import { StatusBar } from "./StatusBar"
import { useWebSocket } from "./useWebSocket"

type ActionTier = "inform" | "confirm" | "handoff"

function wsUrl(sessionId: string) {
  return `ws://127.0.0.1:8000/ws/${sessionId}`
}

async function getActiveTabIdAndUrl(): Promise<{ tabId: number; url: string }> {
  const [tab] = await chrome.tabs.query({ active: true, currentWindow: true })
  return { tabId: tab?.id ?? 0, url: tab?.url ?? "" }
}

async function getViewportFromTab(tabId: number): Promise<{ width: number; height: number; url: string }> {
  const [{ result }] = await chrome.scripting.executeScript({
    target: { tabId },
    func: () => ({ width: window.innerWidth, height: window.innerHeight, url: window.location.href })
  })
  return result as any
}

function stripDataUrlPrefix(dataUrl: string): string {
  const idx = dataUrl.indexOf("base64,")
  if (idx === -1) return dataUrl
  return dataUrl.slice(idx + "base64,".length)
}

async function maybeResizePngDataUrl(dataUrl: string): Promise<string> {
  // If payload would exceed ~3MB, resize to max 1280px width.
  const b64 = stripDataUrlPrefix(dataUrl)
  if (b64.length <= 4_000_000) return dataUrl

  const img = await new Promise<HTMLImageElement>((resolve, reject) => {
    const i = new Image()
    i.onload = () => resolve(i)
    i.onerror = reject
    i.src = dataUrl
  })

  const maxW = 1280
  const scale = img.width > maxW ? maxW / img.width : 1
  const w = Math.round(img.width * scale)
  const h = Math.round(img.height * scale)
  const canvas = document.createElement("canvas")
  canvas.width = w
  canvas.height = h
  const ctx = canvas.getContext("2d")
  if (!ctx) return dataUrl
  ctx.drawImage(img, 0, 0, w, h)
  return canvas.toDataURL("image/png")
}

export function Panel() {
  const [statusText, setStatusText] = useState("Đang kết nối...")
  const [messages, setMessages] = useState<ChatMessage[]>([])
  const [draft, setDraft] = useState("")
  const [progress, setProgress] = useState<{ current: number; total: number; label: string; tier: ActionTier } | null>(null)
  const [loginHandoff, setLoginHandoff] = useState(false)
  const [dataHandoff, setDataHandoff] = useState<{ active: boolean; field?: string }>({ active: false })

  const sessionId = useMemo(() => {
    const key = "civic_nav_session_id"
    const existing = localStorage.getItem(key)
    if (existing) return existing
    const sid = crypto.randomUUID()
    localStorage.setItem(key, sid)
    return sid
  }, [])

  const activeAgentMsgIdRef = useRef<string | null>(null)

  const onWsMessage = useCallback(async (msg: any) => {
    if (!msg?.type) return

    if (msg.type === "system_status") {
      setStatusText(msg.text)
      return
    }

    if (msg.type === "step_update") {
      setProgress({ current: msg.current_step, total: msg.total_steps, label: msg.step_label, tier: msg.action_tier })
      return
    }

    if (msg.type === "agent_token") {
      const token = String(msg.token ?? "")
      setMessages((prev) => {
        const id = activeAgentMsgIdRef.current
        if (!id) {
          const newId = crypto.randomUUID()
          activeAgentMsgIdRef.current = newId
          return [...prev, { id: newId, role: "agent", text: token }]
        }
        return prev.map((m) => (m.id === id ? { ...m, text: m.text + token } : m))
      })
      return
    }

    if (msg.type === "agent_message_end") {
      activeAgentMsgIdRef.current = null
      return
    }

    if (msg.type === "login_handoff_start") {
      setLoginHandoff(true)
      return
    }
    if (msg.type === "login_handoff_end") {
      setLoginHandoff(false)
      return
    }
    if (msg.type === "handoff_start") {
      setDataHandoff({ active: true, field: msg.field_description })
      return
    }
    if (msg.type === "handoff_end") {
      setDataHandoff({ active: false })
      return
    }

    if (msg.type === "inject_overlay" || msg.type === "clear_overlay") {
      const { tabId } = await getActiveTabIdAndUrl()
      if (tabId) chrome.tabs.sendMessage(tabId, msg)
      return
    }

    if (msg.type === "request_screenshot") {
      // Privacy constraint P2: do not capture while in login handoff.
      if (loginHandoff) return

      const { tabId } = await getActiveTabIdAndUrl()
      if (!tabId) return

      const viewport = await getViewportFromTab(tabId)
      const dataUrl = await chrome.tabs.captureVisibleTab(undefined, { format: "png" })
      const resized = await maybeResizePngDataUrl(dataUrl)
      const payload = {
        type: "screenshot",
        data: stripDataUrlPrefix(resized),
        width: viewport.width,
        height: viewport.height,
        url: viewport.url,
        timestamp: Date.now()
      }
      sendJson(payload)
      return
    }
  }, [loginHandoff])

  const { status: wsStatus, sendJson } = useWebSocket({
    url: wsUrl(sessionId),
    onMessage: onWsMessage,
    onOpen: async () => {
      const { url } = await getActiveTabIdAndUrl()
      sendJson({ type: "session_init", session_id: sessionId, current_url: url })
    }
  })

  useEffect(() => {
    const handler = (msg: any) => {
      if (msg?.type === "url_update") {
        // Optional for future: backend could consume current_url updates.
      }
    }
    chrome.runtime.onMessage.addListener(handler)
    return () => chrome.runtime.onMessage.removeListener(handler)
  }, [])

  const canSend = !loginHandoff && !dataHandoff.active

  const sendUserMessage = () => {
    const text = draft.trim()
    if (!text) return
    setMessages((prev) => [...prev, { id: crypto.randomUUID(), role: "user", text }])
    setDraft("")
    sendJson({ type: "user_message", text })
  }

  const onDone = () => {
    sendJson({ type: "user_done" })
  }

  return (
    <div className="relative flex h-full flex-col bg-white">
      <StatusBar text={wsStatus === "connected" ? statusText : "Mất kết nối"} />
      {progress ? (
        <ProgressBar currentStep={progress.current} totalSteps={progress.total} label={progress.label} actionTier={progress.tier} />
      ) : null}
      <ChatFeed messages={messages} />
      <div className="border-t border-slate-200 p-3">
        <div className="flex gap-2">
          <input
            className="flex-1 rounded-md border border-slate-300 px-3 py-2 text-sm outline-none focus:border-emerald-500"
            placeholder="Nhập tin nhắn..."
            value={draft}
            disabled={!canSend}
            onChange={(e) => setDraft(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === "Enter") sendUserMessage()
            }}
          />
          <button
            className="rounded-md bg-emerald-600 px-4 py-2 text-sm font-semibold text-white disabled:bg-slate-300"
            disabled={!canSend}
            onClick={sendUserMessage}
          >
            Gửi
          </button>
        </div>
        {progress?.tier === "confirm" && !loginHandoff && !dataHandoff.active ? (
          <button
            className="mt-2 w-full rounded-md border border-emerald-600 px-4 py-2 text-sm font-semibold text-emerald-700"
            onClick={onDone}
          >
            Xong rồi
          </button>
        ) : null}
      </div>

      {loginHandoff ? <HandoffScreen variant="login" onDone={onDone} /> : null}
      {dataHandoff.active ? <HandoffScreen variant="data" fieldDescription={dataHandoff.field} onDone={onDone} /> : null}
    </div>
  )
}
