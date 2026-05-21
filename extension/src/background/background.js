"use strict";
// Ensure the panel opens when the user clicks the extension action.
// Chrome Side Panel API requires explicit behavior configuration.
chrome.runtime.onInstalled.addListener(async () => {
    try {
        // Available in newer Chrome versions.
        if (chrome.sidePanel?.setPanelBehavior) {
            await chrome.sidePanel.setPanelBehavior({ openPanelOnActionClick: true });
        }
    }
    catch {
        // ignore
    }
});
chrome.action.onClicked.addListener(async (tab) => {
    try {
        const tabId = tab.id;
        if (typeof tabId === "number" && chrome.sidePanel?.setOptions) {
            await chrome.sidePanel.setOptions({ tabId, path: "panel.html", enabled: true });
        }
        if (chrome.sidePanel?.open && typeof tab.windowId === "number") {
            // Prefer explicit open so it works even if setPanelBehavior isn't supported.
            await chrome.sidePanel.open({ windowId: tab.windowId });
        }
    }
    catch {
        // ignore
    }
});
chrome.runtime.onMessage.addListener((msg, _sender, sendResponse) => {
    if (msg?.type !== "capture_screenshot")
        return;
    chrome.tabs.captureVisibleTab(
    // null is allowed at runtime, but the type expects a windowId.
    chrome.windows.WINDOW_ID_CURRENT, {
        format: "png",
    }, (dataUrl) => {
        if (!dataUrl) {
            sendResponse({ ok: false });
            return;
        }
        const comma = dataUrl.indexOf(",");
        const b64 = comma === -1 ? "" : dataUrl.slice(comma + 1);
        // Width/height are not directly available; caller can ignore.
        sendResponse({ ok: true, data: b64, width: 0, height: 0 });
    });
    return true;
});
