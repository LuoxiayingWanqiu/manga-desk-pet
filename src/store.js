'use strict';

const fs = require('fs');
const path = require('path');
const {
  PET_PERSONA,
  PET_PENGUIN_PERSONA,
  BOOKMARK_SLOTS,
  PERSONA_SLOTS,
  MESSAGE_CAP,
  MEMORY_CAP,
  createDefaultConfig
} = require('./model');
const { penguinLabelFromKey } = require('./core');

// Mirrors Harmony service/PetStore.ets on top of a single JSON file + api_key.txt.
class PetStore {
  constructor(dir) {
    this.dir = dir;
    this.storeFile = path.join(dir, 'store.json');
    this.keyFile = path.join(dir, 'api_key.txt');
    this.config = createDefaultConfig();
    this.messages = [];
    this.memories = [];
    this.msgTotal = 0;
    this.penguin = 'cold';
    this.bookmarks = [-1, -1, -1, -1, -1];
    this.personas = [PET_PERSONA, PET_PENGUIN_PERSONA, '', '', ''];
    this.personaPaper = 0;
    this.personaChibi = 1;
    this.storyStage = 0;
    this.lastChoices = [];
    this.meInfo = { nickname: '千早爱音', school: '羽丘女子学院', birthday: '9月8日' };
  }

  init() {
    fs.mkdirSync(this.dir, { recursive: true });
    let raw = {};
    try {
      raw = JSON.parse(fs.readFileSync(this.storeFile, 'utf8'));
    } catch (error) {
      raw = {};
    }
    this.config = { ...createDefaultConfig(), ...(raw.config && typeof raw.config === 'object' ? raw.config : {}) };

    // The API key lives in its own file, never in store.json.
    let key = '';
    try { key = fs.readFileSync(this.keyFile, 'utf8'); } catch (error) { key = ''; }
    if (key.length === 0 && typeof this.config.apiKey === 'string' && this.config.apiKey.length > 0) {
      this.saveKey(this.config.apiKey);
      key = this.config.apiKey;
    }
    this.config.apiKey = key;
    this.config.persona = typeof this.config.persona === 'string' ? this.config.persona : PET_PERSONA;
    this.config.nameUser = typeof this.config.nameUser === 'string' && this.config.nameUser ? this.config.nameUser : '你';
    this.config.nameChar = typeof this.config.nameChar === 'string' && this.config.nameChar ? this.config.nameChar : '高松灯';

    const hasPersonas = Array.isArray(raw.personas) && raw.personas.length > 0;
    if (hasPersonas) {
      this.personas = [];
      for (let i = 0; i < PERSONA_SLOTS; i++) {
        this.personas.push(typeof raw.personas[i] === 'string' ? raw.personas[i] : '');
      }
    } else {
      this.personas = [this.config.persona || PET_PERSONA, PET_PENGUIN_PERSONA, '', '', ''];
    }
    this.personaPaper = this.toPersonaIndex(raw.personaPaper !== undefined ? raw.personaPaper : 0);
    this.personaChibi = this.toPersonaIndex(raw.personaChibi !== undefined ? raw.personaChibi : (hasPersonas ? 0 : 1));
    if (!hasPersonas) {
      this.personaPaper = 0;
      this.personaChibi = 1;
    }

    this.messages = this.sanitizeMessages(raw.messages);
    this.memories = this.sanitizeMemories(raw.memories);
    this.msgTotal = Number.isFinite(Number(raw.msgTotal)) ? Number(raw.msgTotal) : 0;
    if (typeof raw.penguin === 'string' && this.isPenguinKey(raw.penguin)) this.penguin = raw.penguin;
    this.bookmarks = [-1, -1, -1, -1, -1];
    if (Array.isArray(raw.bookmarks)) {
      for (let i = 0; i < BOOKMARK_SLOTS; i++) {
        const value = Number(raw.bookmarks[i]);
        this.bookmarks[i] = Number.isInteger(value) && value >= 0 ? value : -1;
      }
    }
    this.storyStage = Number.isInteger(raw.storyStage) && raw.storyStage >= 0 ? raw.storyStage : 0;
    this.lastChoices = [];
    if (Array.isArray(raw.lastChoices)) {
      for (const value of raw.lastChoices.slice(0, 3)) {
        if (typeof value === 'string' && value.length > 0) this.lastChoices.push(value);
      }
    }
    if (raw.meInfo && typeof raw.meInfo === 'object') {
      this.meInfo = {
        nickname: typeof raw.meInfo.nickname === 'string' ? raw.meInfo.nickname : '千早爱音',
        school: typeof raw.meInfo.school === 'string' ? raw.meInfo.school : '羽丘女子学院',
        birthday: typeof raw.meInfo.birthday === 'string' ? raw.meInfo.birthday : '9月8日'
      };
    }
    this._save();
  }

  sanitizeMessages(list) {
    if (!Array.isArray(list)) return [];
    const out = [];
    for (const item of list.slice(-MESSAGE_CAP)) {
      if (!item || typeof item !== 'object') continue;
      out.push({
        role: item.role === 'user' ? 'user' : 'assistant',
        text: typeof item.text === 'string' ? item.text : '',
        emotion: typeof item.emotion === 'string' ? item.emotion : '',
        ts: Number.isFinite(Number(item.ts)) ? Number(item.ts) : Date.now(),
        inner: typeof item.inner === 'string' ? item.inner : '',
        title: typeof item.title === 'string' ? item.title : '',
        raw: typeof item.raw === 'string' ? item.raw : ''
      });
    }
    return out;
  }

  sanitizeMemories(list) {
    if (!Array.isArray(list)) return [];
    return list.slice(0, MEMORY_CAP).map((item) => ({
      text: typeof item.text === 'string' ? item.text : '',
      tags: typeof item.tags === 'string' ? item.tags : '',
      ts: Number.isFinite(Number(item.ts)) ? Number(item.ts) : Date.now()
    })).filter((item) => item.text.length > 0);
  }

  isPenguinKey(key) {
    return ['happy', 'like', 'cute', 'shout', 'cold', 'sad'].includes(key);
  }

  toPersonaIndex(value) {
    const n = typeof value === 'number' ? value : parseInt(value, 10);
    if (!Number.isFinite(n) || n < 0 || n >= PERSONA_SLOTS) return 0;
    return Math.floor(n);
  }

  saveKey(key) {
    try {
      if (key && key.trim().length > 0) fs.writeFileSync(this.keyFile, key.trim(), 'utf8');
      else if (fs.existsSync(this.keyFile)) fs.unlinkSync(this.keyFile);
    } catch (error) {
      console.error('[store] failed to save key', error);
    }
  }

  _save() {
    const cfg = { ...this.config, apiKey: '' };
    const payload = {
      config: cfg,
      messages: this.messages,
      memories: this.memories,
      msgTotal: this.msgTotal,
      penguin: this.penguin,
      bookmarks: this.bookmarks,
      storyStage: this.storyStage,
      personas: this.personas,
      personaPaper: this.personaPaper,
      personaChibi: this.personaChibi,
      lastChoices: this.lastChoices,
      meInfo: this.meInfo
    };
    fs.mkdirSync(this.dir, { recursive: true });
    const tmp = this.storeFile + '.tmp';
    fs.writeFileSync(tmp, JSON.stringify(payload, null, 2), 'utf8');
    fs.renameSync(tmp, this.storeFile);
  }

  getConfig() { return { ...this.config }; }
  updateConfig(cfg) {
    this.config = { ...this.config, ...cfg };
    this.saveKey(this.config.apiKey);
    this._save();
  }
  getMessages() { return this.messages.slice(); }
  getMemories() { return this.memories.slice(); }
  getMemoryCount() { return this.memories.length; }
  getMsgTotal() { return this.msgTotal; }
  getPenguin() { return this.penguin; }
  getStoryStage() { return this.storyStage; }
  setStoryStage(stage) {
    if (!Number.isInteger(stage) || stage < 0 || stage === this.storyStage) return;
    this.storyStage = stage;
    this._save();
  }
  setPenguin(key) {
    if (!this.isPenguinKey(key) || key === this.penguin) return;
    this.penguin = key;
    this._save();
  }
  getBookmarks() { return this.bookmarks.slice(); }
  setBookmark(slot, roundIndex) {
    if (slot < 0 || slot >= BOOKMARK_SLOTS || roundIndex < 0 || this.bookmarks[slot] === roundIndex) return;
    this.bookmarks[slot] = roundIndex;
    this._save();
  }
  getLastChoices() { return this.lastChoices.slice(); }
  setLastChoices(list) {
    const next = [];
    for (let i = 0; i < list.length && i < 3; i++) {
      if (typeof list[i] === 'string' && list[i].length > 0) next.push(list[i]);
    }
    this.lastChoices = next;
    this._save();
  }
  getPersonas() { return this.personas.slice(); }
  getPersonaPaper() { return this.personaPaper; }
  getPersonaChibi() { return this.personaChibi; }
  personaFor(mode) {
    const index = mode === 'chibi' ? this.personaChibi : this.personaPaper;
    const text = this.personas[index];
    if (typeof text === 'string' && text.trim().length > 0) return text.trim();
    return mode === 'chibi' ? PET_PENGUIN_PERSONA : PET_PERSONA;
  }
  setPersonas(list, paper, chibi) {
    for (let i = 0; i < PERSONA_SLOTS; i++) {
      this.personas[i] = typeof list[i] === 'string' ? list[i] : '';
    }
    this.personaPaper = this.toPersonaIndex(paper);
    this.personaChibi = this.toPersonaIndex(chibi);
    this._save();
  }
  getMeInfo() { return { ...this.meInfo }; }
  setMeInfo(nickname, school, birthday) {
    this.meInfo = { nickname, school, birthday };
    this._save();
  }
  addMessage(role, text, emotion, inner = '', raw = '', title = '') {
    this.messages.push({ role, text, emotion, ts: Date.now(), inner, title, raw });
    if (this.messages.length > MESSAGE_CAP) this.messages.shift();
    this.msgTotal += 1;
    this._save();
  }
  addMemory(text, tags) {
    const value = String(text || '').trim();
    if (value.length === 0) return;
    if (this.memories.some((item) => item.text === value)) return;
    this.memories.unshift({ text: value, tags, ts: Date.now() });
    if (this.memories.length > MEMORY_CAP) this.memories.pop();
    this._save();
  }
  latestMemory() { return this.memories.length > 0 ? this.memories[0].text : ''; }
  memoryDigest(limit) {
    return this.memories.slice(0, Math.min(limit, this.memories.length)).map((item) => item.text).join('；');
  }

  getRounds() {
    const out = [];
    let userText = '';
    let userTs = 0;
    for (const item of this.messages) {
      if (item.role === 'user') {
        userText = item.text;
        userTs = item.ts;
      } else {
        out.push({
          yourText: userText,
          reply: item.text,
          emotion: item.emotion,
          inner: typeof item.inner === 'string' ? item.inner : '',
          title: typeof item.title === 'string' ? item.title : '',
          ts: item.ts
        });
        userText = '';
        userTs = 0;
      }
    }
    if (userText.length > 0) {
      out.push({ yourText: userText, reply: '', emotion: '', inner: '', title: '', ts: userTs });
    }
    return out;
  }

  recentTurns(limit) {
    const out = [];
    const start = Math.max(0, this.messages.length - limit);
    let lastAssistant = -1;
    for (let i = start; i < this.messages.length; i++) {
      if (this.messages[i].role === 'assistant') lastAssistant = i;
    }
    for (let i = start; i < this.messages.length; i++) {
      const item = this.messages[i];
      let content = typeof item.raw === 'string' && item.raw.length > 0 ? item.raw : item.text;
      if (item.role === 'assistant') {
        const title = typeof item.title === 'string' ? item.title : '';
        if (content.indexOf('【标题') < 0 && title.length > 0) content = '【标题：' + title + '】\n' + content;
        if (content.indexOf('【表情') < 0 && item.emotion.length > 0) content += '\n【表情：' + item.emotion + '】';
        const inner = typeof item.inner === 'string' ? item.inner : '';
        if (content.indexOf('【内心') < 0 && inner.length > 0) content += '\n【内心：' + inner + '】';
        if (i === lastAssistant && content.indexOf('【企鹅') < 0) {
          content += '\n【企鹅：' + penguinLabelFromKey(this.penguin) + '】';
        }
      }
      out.push({ role: item.role, content });
    }
    return out;
  }

  clear() {
    this.messages = [];
    this.memories = [];
    this.msgTotal = 0;
    this.penguin = 'cold';
    this.bookmarks = [-1, -1, -1, -1, -1];
    this.storyStage = 0;
    this.lastChoices = [];
    this._save();
  }

  snapshot() {
    const rounds = this.getRounds();
    return {
      config: this.getConfig(),
      messages: this.getMessages(),
      memories: this.getMemories(),
      msgTotal: this.getMsgTotal(),
      memTotal: this.getMemoryCount(),
      penguin: this.getPenguin(),
      storyStage: this.getStoryStage(),
      bookmarks: this.getBookmarks(),
      personas: this.getPersonas(),
      personaPaper: this.getPersonaPaper(),
      personaChibi: this.getPersonaChibi(),
      meInfo: this.getMeInfo(),
      lastChoices: this.getLastChoices(),
      rounds
    };
  }
}

module.exports = { PetStore };
