const { contextBridge, ipcRenderer } = require('electron')

// Strict IPC allowlist; renderer has zero direct Node.js access.
contextBridge.exposeInMainWorld('lisaDesktop', Object.freeze({
  getAppInfo: () => ipcRenderer.invoke('lisa:get-app-info'),
  toggleCompact: () => ipcRenderer.invoke('lisa:toggle-compact'),
  setAlwaysOnTop: (enabled) => ipcRenderer.invoke('lisa:set-always-on-top', Boolean(enabled)),
  hideToTray: () => ipcRenderer.invoke('lisa:hide-to-tray'),
}))
