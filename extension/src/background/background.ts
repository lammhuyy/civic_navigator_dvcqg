chrome.runtime.onInstalled.addListener(async () => {
  await chrome.sidePanel.setPanelBehavior({ openPanelOnActionClick: true })
})

chrome.tabs.onUpdated.addListener(async (tabId, changeInfo, tab) => {
  if (!tab.url) return
  // Allow using the panel across external sites involved in procedures.
  const enabled = tab.url.startsWith("http")
  await chrome.sidePanel.setOptions({ tabId, path: "panel.html", enabled })
})
