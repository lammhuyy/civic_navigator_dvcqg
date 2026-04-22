import { clearOverlay, injectOverlay, type InjectOverlayMessage } from "./overlay"
import { clearRedaction, prepareRedaction } from "./redaction"

type ClearOverlayMessage = { type: "clear_overlay" }
type PrepareScreenshotMessage = { type: "prepare_screenshot" }
type CleanupScreenshotMessage = { type: "cleanup_screenshot" }

chrome.runtime.onMessage.addListener(
  (msg: InjectOverlayMessage | ClearOverlayMessage | PrepareScreenshotMessage | CleanupScreenshotMessage) => {
  if (!msg?.type) return
  if (msg.type === "inject_overlay") injectOverlay(msg)
  if (msg.type === "clear_overlay") clearOverlay()
  if (msg.type === "prepare_screenshot") prepareRedaction()
  if (msg.type === "cleanup_screenshot") clearRedaction()
})

// URL change notifications (no personal data reading).
let lastUrl = location.href
setInterval(() => {
  if (location.href === lastUrl) return
  lastUrl = location.href
  chrome.runtime.sendMessage({ type: "url_update", url: lastUrl })
}, 500)
