const { app, BrowserWindow, ipcMain, dialog } = require('electron');
const { spawn } = require('child_process');
const http = require('http');
const path = require('path');

const isDev = process.env.NODE_ENV === 'development' || !app.isPackaged;
const BACKEND_PORT = 8000;
const HEALTH_URL = `http://127.0.0.1:${BACKEND_PORT}/health`;

let mainWindow;
let backendProcess;

function getBackendExecutableName() {
  return process.platform === 'win32'
    ? 'dataquery-ai-backend.exe'
    : 'dataquery-ai-backend';
}

function waitForBackend(timeoutMs = 20000, intervalMs = 300) {
  const start = Date.now();
  return new Promise((resolve) => {
    const check = () => {
      const req = http.get(HEALTH_URL, (res) => {
        res.resume();
        if (res.statusCode === 200) {
          resolve(true);
          return;
        }
        retry();
      });
      req.on('error', retry);
      req.setTimeout(1000, () => {
        req.destroy();
        retry();
      });
    };

    const retry = () => {
      if (Date.now() - start >= timeoutMs) {
        resolve(false);
        return;
      }
      setTimeout(check, intervalMs);
    };

    check();
  });
}

function startBackend() {
  const backendDir = path.join(__dirname, '../../backend');
  if (isDev) {
    // Prefer uv in development, fallback to python
    const cmd = process.platform === 'win32' ? 'uv.exe' : 'uv';
    backendProcess = spawn(cmd, ['run', 'python', 'main.py'], {
      cwd: backendDir,
      stdio: 'pipe',
    });
    backendProcess.on('error', () => {
      backendProcess = spawn('python', [path.join(backendDir, 'main.py')], {
        cwd: backendDir,
        stdio: 'pipe',
      });
    });
  } else {
    const exePath = path.join(
      process.resourcesPath,
      'backend',
      getBackendExecutableName()
    );
    backendProcess = spawn(exePath, [], {
      cwd: path.join(process.resourcesPath, 'backend'),
      stdio: 'pipe',
    });
  }

  if (backendProcess) {
    backendProcess.stdout?.on('data', (data) => {
      console.log(`[Backend] ${data}`);
    });
    backendProcess.stderr?.on('data', (data) => {
      console.error(`[Backend] ${data}`);
    });
    backendProcess.on('close', (code) => {
      console.log(`Backend process exited with code ${code}`);
    });
  }
}

function stopBackend() {
  if (backendProcess) {
    try {
      backendProcess.kill();
    } catch (_) {}
    backendProcess = null;
  }
}

function createWindow() {
  mainWindow = new BrowserWindow({
    width: 1280,
    height: 840,
    minWidth: 900,
    minHeight: 620,
    backgroundColor: '#070A10',
    webPreferences: {
      nodeIntegration: false,
      contextIsolation: true,
      preload: path.join(__dirname, 'preload.js'),
    },
    titleBarStyle: 'default',
    show: false,
  });

  if (isDev) {
    mainWindow.loadURL('http://localhost:5173');
  } else {
    mainWindow.loadFile(path.join(__dirname, '../dist/index.html'));
  }

  mainWindow.once('ready-to-show', () => {
    mainWindow.show();
  });

  mainWindow.on('closed', () => {
    mainWindow = null;
  });
}

app.whenReady().then(async () => {
  startBackend();
  const ready = await waitForBackend();
  if (!ready) {
    console.warn('Backend health check timed out; opening UI anyway.');
  }
  createWindow();

  app.on('activate', () => {
    if (BrowserWindow.getAllWindows().length === 0) {
      createWindow();
    }
  });
});

app.on('window-all-closed', () => {
  stopBackend();
  if (process.platform !== 'darwin') {
    app.quit();
  }
});

app.on('before-quit', () => {
  stopBackend();
});

ipcMain.handle('show-message-box', async (_, options) => dialog.showMessageBox(mainWindow, options));
ipcMain.handle('show-open-dialog', async (_, options) => dialog.showOpenDialog(mainWindow, options));
ipcMain.handle('show-save-dialog', async (_, options) => dialog.showSaveDialog(mainWindow, options));
ipcMain.handle('get-app-version', () => app.getVersion());
ipcMain.handle('quit-app', () => app.quit());
