'use strict';

const {
  app,
  BrowserWindow,
  ipcMain,
  Menu,
  Tray,
  nativeImage,
  screen
} = require('electron');
const path = require('path');
const fs = require('fs');

const { PetStore } = require('./src/store');
const { ChatEngine } = require('./src/chat');
const {
  PET_PERSONA,
  PET_PENGUIN_PERSONA,
  STORY_STAGES,
  PET_PROVIDERS
} = require('./src/model');

// Make the userData folder predictable in dev mode (`electron .`).
app.setName('manga-desk-pet');

const gotLock = app.requestSingleInstanceLock();
if (!gotLock) {
  app.quit();
}

let store = null;
let engine = null;
let mainWindow = null;
let petWindow = null;
let tray = null;
let petWindowReady = false;
let moveSaveTimer = null;
let petDragTimer = null;
let petDragOffset = null;
let isQuitting = false;

// Shared runtime state. The pet window only deals with paper/chibi; bookmark
// and me are pages inside the main window.
let chatMode = 'paper';
let petVisible = true;

const ASSET_DIR = path.join(__dirname, 'assets');
const MEDIA_DIR = path.join(ASSET_DIR, 'media');

function uiFilePath() {
  return path.join(app.getPath('userData'), 'ui.json');
}

function loadUiState() {
  try {
    const raw = JSON.parse(fs.readFileSync(uiFilePath(), 'utf8'));
    if (raw && typeof raw === 'object') {
      if (typeof raw.petVisible === 'boolean') petVisible = raw.petVisible;
      return raw;
    }
  } catch (error) {
    // First run.
  }
  return {};
}

let uiState = {};

function saveUiState() {
  if (!petWindow) return;
  try {
    const [x, y] = petWindow.getPosition();
    uiState.petX = x;
    uiState.petY = y;
  } catch (error) {
    // Window gone.
  }
  uiState.petVisible = petVisible;
  try {
    fs.mkdirSync(path.dirname(uiFilePath()), { recursive: true });
    fs.writeFileSync(uiFilePath(), JSON.stringify(uiState, null, 2), 'utf8');
  } catch (error) {
    console.error('[ui] save failed', error);
  }
}

function getRuntime() {
  return { chatMode, petVisible };
}

function getBootstrapPayload() {
  return {
    snapshot: store.snapshot(),
    runtime: getRuntime(),
    providers: PET_PROVIDERS,
    story: STORY_STAGES,
    defaults: {
      persona: PET_PERSONA,
      penguinPersona: PET_PENGUIN_PERSONA
    },
    version: app.getVersion(),
    userData: app.getPath('userData')
  };
}

function forEachWindow(fn) {
  for (const win of [mainWindow, petWindow]) {
    if (win && !win.isDestroyed()) {
      try {
        fn(win);
      } catch (error) {
        // A window may be mid-navigation; ignore.
      }
    }
  }
}

function broadcast(channel, payload) {
  forEachWindow((win) => win.webContents.send(channel, payload));
}

function broadcastState() {
  if (!store) return;
  broadcast('state', { snapshot: store.snapshot(), runtime: getRuntime() });
}

function broadcastRuntime() {
  broadcast('runtime', getRuntime());
  updateTrayMenu();
}

function ensureValidPetPosition() {
  if (!petWindow) return;
  if (Number.isFinite(uiState.petX) && Number.isFinite(uiState.petY)) {
    const [w, h] = petWindow.getSize();
    const bounds = {
      x: Math.round(uiState.petX),
      y: Math.round(uiState.petY),
      width: w,
      height: h
    };
    const visible = screen.getAllDisplays().some((display) => {
      const area = display.workArea;
      return bounds.x + bounds.width > area.x + 40 &&
        bounds.x < area.x + area.width - 40 &&
        bounds.y + bounds.height > area.y + 40 &&
        bounds.y < area.y + area.height - 40;
    });
    if (visible) {
      petWindow.setPosition(bounds.x, bounds.y);
      return;
    }
  }
  // Default: lower right of the primary work area.
  const area = screen.getPrimaryDisplay().workArea;
  const [w, h] = petWindow.getSize();
  petWindow.setPosition(
    Math.round(area.x + area.width - w - 28),
    Math.round(area.y + area.height - h - 24)
  );
}

function createMainWindow() {
  const area = screen.getPrimaryDisplay().workArea;
  const width = 480;
  const height = Math.max(640, Math.min(880, area.height - 80));
  mainWindow = new BrowserWindow({
    width,
    height,
    minWidth: 420,
    minHeight: 640,
    title: '漫画桌宠',
    icon: path.join(MEDIA_DIR, 'app_icon.png'),
    backgroundColor: '#FAF7FA',
    autoHideMenuBar: true,
    show: false,
    webPreferences: {
      preload: path.join(__dirname, 'preload.js'),
      contextIsolation: true,
      nodeIntegration: false,
      spellcheck: false
    }
  });

  mainWindow.setMenuBarVisibility(false);
  mainWindow.loadFile(path.join(__dirname, 'renderer', 'index.html'));

  mainWindow.once('ready-to-show', () => {
    if (!isQuitting) mainWindow.show();
  });

  // Closing the main window hides it to the tray; the desktop pet stays alive.
  mainWindow.on('close', (event) => {
    if (!isQuitting) {
      event.preventDefault();
      mainWindow.hide();
    }
  });

  mainWindow.on('closed', () => {
    mainWindow = null;
  });
}

function createPetWindow() {
  if (petWindow && !petWindow.isDestroyed()) return;

  petWindow = new BrowserWindow({
    width: 360,
    height: 520,
    useContentSize: true,
    frame: false,
    transparent: true,
    backgroundColor: '#00000000',
    resizable: false,
    maximizable: false,
    minimizable: false,
    fullscreenable: false,
    skipTaskbar: true,
    show: false,
    alwaysOnTop: true,
    hasShadow: false,
    acceptFirstMouse: true,
    title: '漫画桌宠',
    webPreferences: {
      preload: path.join(__dirname, 'preload.js'),
      contextIsolation: true,
      nodeIntegration: false,
      spellcheck: false
    }
  });

  petWindow.setAlwaysOnTop(true, 'floating');
  petWindow.setMenuBarVisibility(false);
  petWindow.setVisibleOnAllWorkspaces(true, { visibleOnFullScreen: false });
  petWindowReady = false;

  petWindow.loadFile(path.join(__dirname, 'renderer', 'pet.html'));

  petWindow.webContents.once('did-finish-load', () => {
    petWindowReady = true;
    ensureValidPetPosition();
    if (petVisible && !isQuitting) {
      petWindow.showInactive();
    }
  });

  let moveTimer = null;
  petWindow.on('move', () => {
    if (moveTimer) clearTimeout(moveTimer);
    moveTimer = setTimeout(() => {
      saveUiState();
    }, 350);
  });

  // The pet's own × and the tray both hide it; a real close only happens on quit.
  petWindow.on('close', (event) => {
    if (!isQuitting) {
      event.preventDefault();
      hidePet();
    }
  });

  petWindow.on('closed', () => {
    petWindow = null;
    petWindowReady = false;
  });

  petWindow.webContents.on('context-menu', () => {
    showPetMenu();
  });

  petWindow.on('blur', () => {
    stopPetDrag();
  });
}

function startPetDrag() {
  if (!petWindow || petWindow.isDestroyed()) return;
  const cursor = screen.getCursorScreenPoint();
  const [x, y] = petWindow.getPosition();
  petDragOffset = { x: cursor.x - x, y: cursor.y - y };
  if (petDragTimer) clearInterval(petDragTimer);
  petDragTimer = setInterval(() => {
    if (!petWindow || petWindow.isDestroyed() || !petDragOffset) {
      stopPetDrag();
      return;
    }
    const point = screen.getCursorScreenPoint();
    petWindow.setPosition(point.x - petDragOffset.x, point.y - petDragOffset.y);
  }, 16);
}

function stopPetDrag() {
  if (petDragTimer) {
    clearInterval(petDragTimer);
    petDragTimer = null;
  }
  if (petDragOffset) {
    petDragOffset = null;
    saveUiState();
  }
}

function showPet() {
  petVisible = true;
  if (!petWindow) createPetWindow();
  if (petWindow && petWindowReady) {
    petWindow.showInactive();
  }
  saveUiState();
  broadcastRuntime();
}

function hidePet() {
  stopPetDrag();
  petVisible = false;
  if (petWindow && !petWindow.isDestroyed()) {
    saveUiState();
    petWindow.hide();
  }
  broadcastRuntime();
}

function setPetVisible(visible) {
  if (visible) showPet();
  else hidePet();
  return getRuntime();
}

function showMain() {
  if (!mainWindow) createMainWindow();
  if (mainWindow) {
    if (mainWindow.isMinimized()) mainWindow.restore();
    mainWindow.show();
    mainWindow.focus();
  }
}

function setChatMode(mode) {
  if (mode !== 'paper' && mode !== 'chibi') return;
  if (chatMode === mode) return;
  chatMode = mode;
  broadcastRuntime();
}

function showPetMenu() {
  if (!petWindow || petWindow.isDestroyed()) return;
  const menu = Menu.buildFromTemplate([
    {
      label: '打开主界面',
      click: () => showMain()
    },
    {
      label: chatMode === 'chibi' ? '换成漫画形象' : '换成小人形象',
      click: () => setChatMode(chatMode === 'chibi' ? 'paper' : 'chibi')
    },
    { type: 'separator' },
    {
      label: '隐藏桌宠',
      click: () => hidePet()
    },
    {
      label: '退出',
      click: () => quitApp()
    }
  ]);
  menu.popup({ window: petWindow });
}

function updateTrayMenu() {
  if (!tray) return;
  tray.setContextMenu(Menu.buildFromTemplate([
    {
      label: '显示主界面',
      click: () => showMain()
    },
    {
      label: petVisible ? '隐藏桌宠' : '显示桌宠',
      click: () => setPetVisible(!petVisible)
    },
    {
      label: chatMode === 'chibi' ? '桌宠：换成漫画形象' : '桌宠：换成小人形象',
      click: () => setChatMode(chatMode === 'chibi' ? 'paper' : 'chibi')
    },
    { type: 'separator' },
    {
      label: '退出',
      click: () => quitApp()
    }
  ]));
  tray.setToolTip('漫画桌宠');
}

function createTray() {
  let icon = nativeImage.createFromPath(path.join(MEDIA_DIR, 'startIcon.png'));
  if (icon.isEmpty()) icon = nativeImage.createFromPath(path.join(MEDIA_DIR, 'app_icon.png'));
  if (icon.isEmpty()) icon = nativeImage.createEmpty();
  tray = new Tray(icon.resize({ width: 16, height: 16 }));
  tray.on('click', () => showMain());
  updateTrayMenu();
}

function quitApp() {
  stopPetDrag();
  isQuitting = true;
  saveUiState();
  app.quit();
}

function registerIpc() {
  ipcMain.handle('app:bootstrap', () => getBootstrapPayload());

  ipcMain.handle('chat:send', (_event, { text, mode }) => {
    const useMode = mode === 'chibi' || mode === 'paper' ? mode : chatMode;
    return engine.send(text, useMode);
  });

  ipcMain.handle('runtime:set-mode', (_event, mode) => {
    setChatMode(mode);
    return getRuntime();
  });

  ipcMain.handle('pet:set-visible', (_event, visible) => setPetVisible(Boolean(visible)));

  ipcMain.handle('pet:open-main', () => {
    showMain();
    return true;
  });

  ipcMain.handle('pet:focus-chat', () => {
    showMain();
    if (mainWindow) {
      if (mainWindow.webContents.isLoading()) {
        mainWindow.webContents.once('did-finish-load', () => {
          setTimeout(() => mainWindow.webContents.send('main:edit-chat'), 120);
        });
      } else {
        mainWindow.webContents.send('main:edit-chat');
      }
    }
    return true;
  });

  ipcMain.handle('pet:context-menu', () => {
    showPetMenu();
    return true;
  });

  ipcMain.on('pet:drag-start', () => startPetDrag());
  ipcMain.on('pet:drag-end', () => stopPetDrag());

  ipcMain.handle('ui:capture', (event) => {
    const win = BrowserWindow.fromWebContents(event.sender);
    if (!win || win.isDestroyed()) return '';
    return win.webContents.capturePage()
      .then((image) => image.toDataURL())
      .catch(() => '');
  });

  ipcMain.handle('store:update-config', (_event, cfg) => {
    if (!cfg || typeof cfg !== 'object') return store.snapshot();
    store.updateConfig(cfg);
    broadcastState();
    return store.snapshot();
  });

  ipcMain.handle('store:set-me', (_event, me) => {
    if (!me || typeof me !== 'object') return store.snapshot();
    store.setMeInfo(
      typeof me.nickname === 'string' ? me.nickname : '',
      typeof me.school === 'string' ? me.school : '',
      typeof me.birthday === 'string' ? me.birthday : ''
    );
    broadcastState();
    return store.snapshot();
  });

  ipcMain.handle('store:set-personas', (_event, payload) => {
    if (!payload || !Array.isArray(payload.list)) return store.snapshot();
    store.setPersonas(payload.list, Number(payload.paper) || 0, Number(payload.chibi) || 0);
    broadcastState();
    return store.snapshot();
  });

  ipcMain.handle('store:set-bookmark', (_event, payload) => {
    if (!payload) return store.snapshot();
    store.setBookmark(Number(payload.slot) || 0, Number(payload.index));
    broadcastState();
    return store.snapshot();
  });

  ipcMain.handle('store:clear-all', () => {
    store.clear();
    engine.invalidatePending();
    broadcastState();
    broadcast('chat:event', { type: 'cleared' });
    return store.snapshot();
  });

  ipcMain.handle('app:panic', () => {
    isQuitting = true;
    saveUiState();
    forEachWindow((win) => win.hide());
    setTimeout(() => app.quit(), 400);
    return true;
  });
}

app.on('second-instance', () => {
  showMain();
});

app.whenReady().then(() => {
  app.setAppUserModelId('com.mangadeskpet.desktop');

  store = new PetStore(path.join(app.getPath('userData'), 'data'));
  store.init();
  uiState = loadUiState();

  engine = new ChatEngine(store, (type, payload) => {
    if (type === 'user') {
      broadcast('chat:event', { type: 'user', ...payload });
    } else if (type === 'user-saved') {
      broadcastState();
      broadcast('chat:event', { type: 'user-saved', ...payload });
    } else if (type === 'reply') {
      // The snapshot travels with the reply so the paper page can flip from
      // the old screenshot to the new content in one step.
      broadcast('chat:event', { type: 'reply', ...payload, snapshot: store.snapshot() });
    }
  });

  registerIpc();
  Menu.setApplicationMenu(null);

  createMainWindow();
  createTray();
  if (petVisible) createPetWindow();
});

app.on('before-quit', () => {
  isQuitting = true;
  saveUiState();
});

app.on('window-all-closed', () => {
  // Tray-resident app: keep running until the user chooses 退出.
});

app.on('activate', () => {
  showMain();
});
