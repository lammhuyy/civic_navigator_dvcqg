chrome.runtime.onInstalled.addListener(async () => {
  await chrome.sidePanel.setPanelBehavior({ openPanelOnActionClick: true })
})

chrome.tabs.onUpdated.addListener(async (tabId, changeInfo, tab) => {
  if (!tab.url) return
  const enabled = tab.url.startsWith("https://dichvucong.gov.vn/") || tab.url.startsWith("http://dichvucong.gov.vn/")
  await chrome.sidePanel.setOptions({ tabId, path: "panel.html", enabled })
})
