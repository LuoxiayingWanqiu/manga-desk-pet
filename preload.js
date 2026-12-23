'use strict';

const { contextBridge, ipcRenderer } = require('electron');
const core = require('./src/core');
const { presetChoices } = require('./src/chat');

function subscribe(channel, callback) {
  const listener = (_event, payload) => callback(payload);
  ipcRenderer.on(channel, listener);
  return () => ipcRenderer.removeListener(channel, listener);
}

contextBridge.exposeInMainWorld('petApi', {
  bootstrap: () => ipcRenderer.invoke('app:bootstrap'),
  sendChat: (text, mode) => ipcRenderer.invoke('chat:send', { text, mode }),
  setChatMode: (mode) => ipcRenderer.invoke('runtime:set-mode', mode),
  setPetVisible: (visible) => ipcRenderer.invoke('pet:set-visible', Boolean(visible)),
  openMain: () => ipcRenderer.invoke('pet:open-main'),
  focusChat: () => ipcRenderer.invoke('pet:focus-chat'),
  petContextMenu: () => ipcRenderer.invoke('pet:context-menu'),
  capturePage: () => ipcRenderer.invoke('ui:capture'),
  dragStart: () => ipcRenderer.send('pet:drag-start'),
  dragEnd: () => ipcRenderer.send('pet:drag-end'),
  updateConfig: (cfg) => ipcRenderer.invoke('store:update-config', cfg),
  setMe: (me) => ipcRenderer.invoke('store:set-me', me),
  setPersonas: (list, paper, chibi) =>
    ipcRenderer.invoke('store:set-personas', { list, paper, chibi }),
  setBookmark: (slot, index) => ipcRenderer.invoke('store:set-bookmark', { slot, index }),
  clearAll: () => ipcRenderer.invoke('store:clear-all'),
  panicExit: () => ipcRenderer.invoke('app:panic'),
  onState: (callback) => subscribe('state', callback),
  onRuntime: (callback) => subscribe('runtime', callback),
  onChatEvent: (callback) => subscribe('chat:event', callback),
  onEditChat: (callback) => subscribe('main:edit-chat', callback),
  lib: {
    emotionImage: core.emotionImage,
    resolveEmotion: core.resolveEmotion,
    guessEmotion: core.guessEmotion,
    innerThought: core.innerThought,
    innerKeyOf: core.innerKeyOf,
    emotionLabels: core.EMOTION_LABELS.slice(),
    penguinLabels: core.PENGUIN_LABELS.slice(),
    presetChoices: () => presetChoices()
  }
});
