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

async function getCaptureMetaFromTab(
  tabId: number,
): Promise<{ devicePixelRatio: number; viewportWidth: number; viewportHeight: number; url: string }> {
  const [{ result }] = await chrome.scripting.executeScript({
    target: { tabId },
    func: () => ({ devicePixelRatio: window.devicePixelRatio, viewportWidth: window.innerWidth, viewportHeight: window.innerHeight, url: window.location.href })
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
  const sendJsonRef = useRef<(data: any) => void>(() => {})

  const onWsMessage = useCallback(async (msg: any) => {
    if (!msg?.type) return

    if (msg.type === "system_status") {
      setStatusText(msg.text)
      return
    }

    if (msg.type === "connected") {
      setStatusText("Sẵn sàng hỗ trợ")
      return
    }

    if (msg.type === "step_update") {
      setProgress({ current: msg.current_step, total: msg.total_steps, label: msg.step_label, tier: msg.action_tier })
      return
    }

    if (msg.type === "agent_token") {
      const token = String(msg.token ?? "")
      const incomingId = typeof msg.message_id === "string" && msg.message_id ? msg.message_id : null
      setMessages((prev) => {
        const id = incomingId ?? activeAgentMsgIdRef.current
        if (!id) {
          const newId = crypto.randomUUID()
          activeAgentMsgIdRef.current = newId
          return [...prev, { id: newId, role: "agent", text: token }]
        }

        activeAgentMsgIdRef.current = id
        const exists = prev.some((m) => m.id === id)
        if (!exists) return [...prev, { id, role: "agent", text: token }]
        return prev.map((m) => (m.id === id ? { ...m, text: m.text + token } : m))
      })
      return
    }

    if (msg.type === "agent_message_end") {
      if (msg.message_id && activeAgentMsgIdRef.current === msg.message_id) activeAgentMsgIdRef.current = null
      if (!msg.message_id) activeAgentMsgIdRef.current = null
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

    if (msg.type === "procedure_complete") {
      setProgress(null)
      setMessages((prev) => [
        ...prev,
        {
          id: crypto.randomUUID(),
          role: "system",
          text: `✓ Hoàn thành: ${msg.procedure_name_vi}\n${msg.summary}`
        }
      ])
      return
    }

    if (msg.type === "inject_overlay" || msg.type === "clear_overlay") {
      const { tabId } = await getActiveTabIdAndUrl()
      if (tabId) chrome.tabs.sendMessage(tabId, msg)
      return
    }

    if (msg.type === "request_screenshot") {
      // Privacy constraint P2: do not capture while in login handoff.
      if (loginHandoff || dataHandoff.active) return

      const { tabId, url } = await getActiveTabIdAndUrl()
      if (!tabId) return

      // Apply temporary redaction overlays before capturing.
      let viewport: { width: number; height: number; url: string } | null = null
      let captureMeta: { devicePixelRatio: number; viewportWidth: number; viewportHeight: number; url: string } | null = null
      try {
        try {
          chrome.tabs.sendMessage(tabId, { type: "prepare_screenshot" })
        } catch {
          // ignore
        }

        try {
          viewport = await getViewportFromTab(tabId)
        } catch {
          viewport = null
        }

        try {
          captureMeta = await getCaptureMetaFromTab(tabId)
        } catch {
          captureMeta = null
        }

        await new Promise((r) => setTimeout(r, 50))

        const dataUrl = await chrome.tabs.captureVisibleTab(undefined, { format: "png" })
        const resized = await maybeResizePngDataUrl(dataUrl)

        const imgDims = await new Promise<{ w: number; h: number }>((resolve, reject) => {
          const img = new Image()
          img.onload = () => resolve({ w: img.naturalWidth || img.width, h: img.naturalHeight || img.height })
          img.onerror = reject
          img.src = resized
        })
        sendJsonRef.current({
          type: "screenshot",
          data: stripDataUrlPrefix(resized),
          width: viewport?.width ?? 0,
          height: viewport?.height ?? 0,
          image_width: imgDims.w,
          image_height: imgDims.h,
          device_pixel_ratio: captureMeta?.devicePixelRatio,
          url: viewport?.url ?? url,
          timestamp: Date.now()
        })
      } catch {
        // Never stall the agent if capture fails (permissions, navigation, etc.).
        setStatusText("Không chụp được màn hình (chế độ dự phòng)")
        sendJsonRef.current({ type: "screenshot", data: "", width: 0, height: 0, image_width: null, image_height: null, device_pixel_ratio: null, url, timestamp: Date.now() })
      } finally {
        try {
          chrome.tabs.sendMessage(tabId, { type: "cleanup_screenshot" })
        } catch {
          // ignore
        }
      }
      return
    }
  }, [loginHandoff, dataHandoff.active])

  const { status: wsStatus, sendJson } = useWebSocket({
    url: wsUrl(sessionId),
    onMessage: onWsMessage,
    onOpen: async () => {
      const { url } = await getActiveTabIdAndUrl()
      sendJsonRef.current({ type: "session_init", session_id: sessionId, current_url: url })
    }
  })

  // Avoid TDZ issues: message handlers call through this ref.
  sendJsonRef.current = sendJson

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
    // Defensive: avoid appending any future agent tokens to a prior message.
    activeAgentMsgIdRef.current = null
    sendJsonRef.current({ type: "user_message", text })
  }

  const onDone = () => {
    sendJsonRef.current({ type: "user_done" })
  }

  const onCantFind = () => {
    sendJsonRef.current({ type: "user_cant_find" })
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
        {progress && !loginHandoff && !dataHandoff.active ? (
          <div className="mt-2 flex gap-2">
            <button
              className="flex-1 rounded-md border border-emerald-600 px-4 py-2 text-sm font-semibold text-emerald-700"
              onClick={onDone}
            >
              Tiếp tục
            </button>
            <button
              className="flex-1 rounded-md border border-slate-300 px-4 py-2 text-sm font-semibold text-slate-700"
              onClick={onCantFind}
            >
              Không thấy
            </button>
          </div>
        ) : null}
      </div>

      {loginHandoff ? <HandoffScreen variant="login" onDone={onDone} /> : null}
      {dataHandoff.active ? <HandoffScreen variant="data" fieldDescription={dataHandoff.field} onDone={onDone} /> : null}
    </div>
  )
}
