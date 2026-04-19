import { clearOverlay, injectOverlay, type InjectOverlayMessage } from "./overlay"

type ClearOverlayMessage = { type: "clear_overlay" }

chrome.runtime.onMessage.addListener((msg: InjectOverlayMessage | ClearOverlayMessage) => {
  if (!msg?.type) return
  if (msg.type === "inject_overlay") injectOverlay(msg)
  if (msg.type === "clear_overlay") clearOverlay()
})

// URL change notifications (no personal data reading).
let lastUrl = location.href
setInterval(() => {
  if (location.href === lastUrl) return
  lastUrl = location.href
  chrome.runtime.sendMessage({ type: "url_update", url: lastUrl })
}, 500)
