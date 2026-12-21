const {
  app,
  BrowserWindow,
  Menu,
  Tray,
  globalShortcut,
  ipcMain,
  nativeImage,
  session,
} = require('electron')
const { spawn } = require('node:child_process')
const http = require('node:http')
const path = require('node:path')

const DEV_URL = process.env.LISA_RENDERER_URL || 'http://127.0.0.1:5173'
const BACKEND_HOST = '127.0.0.1'
const BACKEND_PORT = Number(process.env.LISA_PORT || 8000)
const ALLOWED_ORIGINS = new Set([
  'http://127.0.0.1:5173',
  'http://localhost:5173',
])

let mainWindow = null
let tray = null
let backendProc = null
let isQuitting = false
let compactMode = false

function isTrustedOrigin(rawUrl) {
  try {
    const url = new URL(rawUrl)
    if (url.protocol === 'file:') return true
    return ALLOWED_ORIGINS.has(url.origin)
  } catch {
    return false
  }
}

function checkBackendHealth() {
  return new Promise((resolve) => {
    const req = http.get(
      { host: BACKEND_HOST, port: BACKEND_PORT, path: '/health', timeout: 800 },
      (res) => {
        res.resume()
        resolve(res.statusCode === 200)
      },
    )
    req.on('error', () => resolve(false))
    req.on('timeout', () => {
      req.destroy()
      resolve(false)
    })
  })
}

async function ensureBackend() {
  if (await checkBackendHealth()) return
  const repoRoot = path.resolve(__dirname, '..')
  const serverDir = app.isPackaged
    ? path.join(process.resourcesPath, 'server')
    : path.join(repoRoot, 'server')
  const venvPython = path.join(repoRoot, '.venv', 'Scripts', 'python.exe')
  const pythonCmd = app.isPackaged ? 'python' : venvPython

  backendProc = spawn(pythonCmd, ['main.py'], {
    cwd: serverDir,
    stdio: 'ignore',
    windowsHide: true,
    shell: false,
  })
  backendProc.on('error', () => {
    backendProc = null
  })
}

function stopBackend() {
  if (backendProc && !backendProc.killed) {
    backendProc.kill()
    backendProc = null
  }
}

function createWindow() {
  mainWindow = new BrowserWindow({
    width: 1120,
    height: 760,
    minWidth: 420,
    minHeight: 520,
    title: 'Lisa',
    backgroundColor: '#06080c',
    autoHideMenuBar: true,
    webPreferences: {
      preload: path.join(__dirname, 'preload.cjs'),
      contextIsolation: true,
      nodeIntegration: false,
      sandbox: true,
      webSecurity: true,
      allowRunningInsecureContent: false,
    },
  })

  // Block untrusted navigations and popups.
  mainWindow.webContents.setWindowOpenHandler(() => ({ action: 'deny' }))
  mainWindow.webContents.on('will-navigate', (event, targetUrl) => {
    if (!isTrustedOrigin(targetUrl)) {
      event.preventDefault()
    }
  })

  if (app.isPackaged) {
    mainWindow.loadFile(path.join(process.resourcesPath, 'web', 'index.html'))
  } else {
    mainWindow.loadURL(DEV_URL)
  }

  mainWindow.on('close', (event) => {
    if (!isQuitting) {
      event.preventDefault()
      mainWindow.hide()
    }
  })
}

function toggleCompactMode() {
  if (!mainWindow) return compactMode
  compactMode = !compactMode
  if (compactMode) {
    mainWindow.setSize(420, 620, true)
    mainWindow.setAlwaysOnTop(true, 'floating')
  } else {
    mainWindow.setAlwaysOnTop(false)
    mainWindow.setSize(1120, 760, true)
  }
  return compactMode
}

function toggleVisibility() {
  if (!mainWindow) return
  if (mainWindow.isVisible() && mainWindow.isFocused()) {
    mainWindow.hide()
  } else {
    mainWindow.show()
    mainWindow.focus()
  }
}

function createTray() {
  const icon = nativeImage.createEmpty()
  tray = new Tray(icon)
  tray.setToolTip('Lisa — AI Companion')
  const menu = Menu.buildFromTemplate([
    { label: 'Show / Hide Lisa', click: toggleVisibility },
    { label: 'Toggle Compact Floating Mode', click: toggleCompactMode },
    {
      label: 'Always on Top',
      type: 'checkbox',
      checked: false,
      click: (item) => {
        if (mainWindow) mainWindow.setAlwaysOnTop(item.checked, 'floating')
      },
    },
    { type: 'separator' },
    {
      label: 'Quit Lisa',
      click: () => {
        isQuitting = true
        app.quit()
      },
    },
  ])
  tray.setContextMenu(menu)
  tray.on('click', toggleVisibility)
}

function registerIpcHandlers() {
  ipcMain.handle('lisa:get-app-info', () => ({
    name: 'Lisa',
    version: app.getVersion(),
    platform: process.platform,
    packaged: app.isPackaged,
    compactMode,
  }))

  ipcMain.handle('lisa:toggle-compact', () => toggleCompactMode())

  ipcMain.handle('lisa:set-always-on-top', (_event, enabled) => {
    const value = Boolean(enabled)
    if (mainWindow) mainWindow.setAlwaysOnTop(value, 'floating')
    return value
  })

  ipcMain.handle('lisa:hide-to-tray', () => {
    if (mainWindow) mainWindow.hide()
    return true
  })
}

app.whenReady().then(async () => {
  // Explicit permission allowlist: allow mic/camera only for trusted origins.
  session.defaultSession.setPermissionRequestHandler((webContents, permission, callback) => {
    const originUrl = webContents?.getURL() || ''
    const allowed =
      isTrustedOrigin(originUrl) && (permission === 'media' || permission === 'audioCapture')
    callback(allowed)
  })

  await ensureBackend()
  registerIpcHandlers()
  createWindow()
  createTray()

  globalShortcut.register('CommandOrControl+Shift+L', toggleVisibility)
  globalShortcut.register('CommandOrControl+Shift+M', toggleCompactMode)

  app.on('activate', () => {
    if (BrowserWindow.getAllWindows().length === 0) createWindow()
    else if (mainWindow) mainWindow.show()
  })
})

app.on('before-quit', () => {
  isQuitting = true
  globalShortcut.unregisterAll()
  stopBackend()
})

app.on('window-all-closed', () => {
  if (process.platform !== 'darwin' && isQuitting) {
    app.quit()
  }
})
