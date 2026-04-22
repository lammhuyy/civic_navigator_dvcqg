export type InjectOverlayMessage = {
  type: "inject_overlay"
  selector?: string
  bbox?: { x: number; y: number; width: number; height: number }
  label: string
}

const OVERLAY_ID = "civic-nav-overlay-container"
const STYLE_ID = "civic-nav-overlay-style"

function ensureStyle() {
  if (document.getElementById(STYLE_ID)) return
  const style = document.createElement("style")
  style.id = STYLE_ID
  style.textContent = `
#${OVERLAY_ID} {
  position: fixed;
  top: 0;
  left: 0;
  width: 100%;
  height: 100%;
  pointer-events: none;
  z-index: 2147483647;
}

.civic-nav-highlight {
  position: absolute;
  border: 2px solid #4ade80;
  border-radius: 4px;
  pointer-events: none;
  animation: civic-nav-pulse 1.5s ease-in-out infinite;
}

.civic-nav-highlight-label {
  position: absolute;
  top: -32px;
  left: 0;
  background: rgba(0, 0, 0, 0.75);
  color: #4ade80;
  font-size: 13px;
  font-family: system-ui, sans-serif;
  padding: 4px 10px;
  border-radius: 4px;
  white-space: nowrap;
  pointer-events: none;
}

@keyframes civic-nav-pulse {
  0%, 100% { box-shadow: 0 0 0 0 rgba(74, 222, 128, 0.4); }
  50% { box-shadow: 0 0 0 6px rgba(74, 222, 128, 0); }
}
`
  document.documentElement.appendChild(style)
}

export function clearOverlay(): void {
  document.getElementById(OVERLAY_ID)?.remove()
}

export function injectOverlay(msg: InjectOverlayMessage): void {
  clearOverlay()
  ensureStyle()

  let rect: DOMRect | null = null

  if (msg.selector) {
    const el = document.querySelector(msg.selector)
    if (el) rect = el.getBoundingClientRect()
  }

  if (!rect && msg.bbox) {
    rect = {
      // Vision bbox is in screenshot (viewport) coordinates.
      x: msg.bbox.x,
      y: msg.bbox.y,
      width: msg.bbox.width,
      height: msg.bbox.height
    } as DOMRect
  }

  if (!rect) return

  const container = document.createElement("div")
  container.id = OVERLAY_ID

  const highlight = document.createElement("div")
  highlight.className = "civic-nav-highlight"
  highlight.style.left = `${rect.x}px`
  highlight.style.top = `${rect.y}px`
  highlight.style.width = `${rect.width}px`
  highlight.style.height = `${rect.height}px`

  const label = document.createElement("div")
  label.className = "civic-nav-highlight-label"
  label.textContent = msg.label

  highlight.appendChild(label)
  container.appendChild(highlight)
  document.body.appendChild(container)
}
