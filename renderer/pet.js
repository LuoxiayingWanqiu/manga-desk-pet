'use strict';

/* ------------------------------------------------------------------ */
/* Desktop pet renderer. Shares the main process ChatEngine/store with */
/* the main window, so both windows always show the same conversation.  */
/* ------------------------------------------------------------------ */

const api = window.petApi;
const MEDIA = '../assets/media/';
const SFX = '../assets/sfx/';

const $ = (selector) => document.querySelector(selector);

const root = $('#pet-root');
const image = $('#pet-image');
const reactionImage = $('#pet-reaction');
const bubble = $('#pet-bubble');
const bubbleText = $('#pet-bubble-text');
const choicesBox = $('#pet-choices');

const state = {
  snapshot: null,
  runtime: { chatMode: 'paper', petVisible: true },
  reply: '',
  expr: '冷淡',
  title: '',
  penguin: 'cold',
  choices: [],
  waiting: false,
  lastImage: ''
};

const typing = {
  active: false,
  full: '',
  shown: '',
  index: 0,
  bobTick: 0,
  timer: null
};

let phase = 0;
let lastFrame = 0;

let pokeCount = 0;
let bgCount = 0;

let reactionSeq = 0;
let reactionShowTimer = null;
let reactionHideTimer = null;

let sfxToken = 0;
let sfxAudio = null;
let sfxTimer = null;

let dragState = null;
let lastDragEnd = 0;

function presetChoices() {
  try {
    return api.lib.presetChoices() || [];
  } catch (error) {
    return ['你好。', '我可以坐在这里吗？', '你在等谁？'];
  }
}

function chapterText(number, title) {
  let text = '第 ' + number + ' 话';
  if (title && String(title).trim()) text += '　' + String(title).trim();
  else if (number === 1) text += '　第一次见面';
  return text;
}

function currentChapter() {
  const snap = state.snapshot;
  const rounds = snap && Array.isArray(snap.rounds) ? snap.rounds : [];
  if (rounds.length === 0) return chapterText(1, '');
  let index = rounds.length - 1;
  // While a new user line is waiting for its reply, keep showing the last
  // completed round; the card should not jump ahead before the reply exists.
  while (index > 0 && !String(rounds[index].reply || '').trim()) index--;
  return chapterText(index + 1, rounds[index].title || '');
}

function characterName() {
  const config = (state.snapshot && state.snapshot.config) || {};
  return String(config.nameChar || '高松灯');
}

function lastAssistant() {
  const messages = (state.snapshot && state.snapshot.messages) || [];
  for (let i = messages.length - 1; i >= 0; i--) {
    const message = messages[i];
    if (message && message.role === 'assistant' && String(message.text || '').trim()) {
      return message;
    }
  }
  return null;
}

function choicesFromSnapshot() {
  const list = state.snapshot && state.snapshot.lastChoices;
  if (Array.isArray(list) && list.length > 0) return list.slice(0, 3);
  return presetChoices();
}

/* ------------------------------------------------------------------ */
/* rendering                                                           */
/* ------------------------------------------------------------------ */

function bubbleDisplayText() {
  if (state.waiting) return '……';
  if (state.runtime.chatMode === 'chibi' && typing.active) return typing.shown;
  return state.reply || '……';
}

function updateHeader() {
  const nameEl = $('#pet-name');
  const chapterEl = $('#pet-chapter');
  const modeBtn = $('#pet-mode');
  if (nameEl) nameEl.textContent = characterName();
  if (chapterEl) chapterEl.textContent = currentChapter();
  if (modeBtn) modeBtn.textContent = state.runtime.chatMode === 'chibi' ? '小人' : '漫画';
  image.alt = characterName();
  root.classList.toggle('chibi', state.runtime.chatMode === 'chibi');
  root.classList.toggle('paper', state.runtime.chatMode !== 'chibi');
}

function imageSource() {
  if (state.runtime.chatMode === 'chibi') {
    const key = state.penguin || 'cold';
    return MEDIA + 'penguin_' + key + '.png';
  }
  return MEDIA + api.lib.emotionImage(state.expr);
}

function updateImage() {
  const src = imageSource();
  if (state.lastImage !== src) {
    state.lastImage = src;
    image.src = src;
  }
}

function updateBubble() {
  const text = bubbleDisplayText();
  bubbleText.textContent = text;
  bubble.classList.toggle('is-waiting', state.waiting);
  bubble.setAttribute('aria-label', text || '空');
}

function renderChoices() {
  choicesBox.textContent = '';
  if (state.waiting) return;
  const list = Array.isArray(state.choices) ? state.choices : [];
  for (const raw of list) {
    const text = String(raw || '').trim();
    if (!text) continue;
    const button = document.createElement('button');
    button.type = 'button';
    button.className = 'pet-choice';
    button.dataset.text = text;
    button.textContent = text;
    button.title = text;
    choicesBox.appendChild(button);
  }
}

function render() {
  if (!state.snapshot) return;
  updateHeader();
  updateImage();
  updateBubble();
  renderChoices();
  applyCharacterTransform();
}

/* ------------------------------------------------------------------ */
/* typing                                                              */
/* ------------------------------------------------------------------ */

function stopTyping() {
  if (typing.timer) {
    clearInterval(typing.timer);
    typing.timer = null;
  }
  typing.active = false;
  typing.bobTick = 0;
}

function startTyping(text) {
  stopTyping();
  const full = String(text || '');
  if (!full) return;
  typing.active = true;
  typing.full = full;
  typing.shown = '';
  typing.index = 0;
  typing.bobTick = 0;
  typing.timer = setInterval(() => {
    if (!typing.active) return;
    typing.index += 1;
    typing.shown = typing.full.substring(0, typing.index);
    typing.bobTick = typing.bobTick === 1 ? 0 : 1;
    updateBubble();
    applyCharacterTransform();
    if (typing.index >= typing.full.length) {
      stopTyping();
      updateBubble();
      applyCharacterTransform();
    }
  }, 90);
}

/* ------------------------------------------------------------------ */
/* reactions and sound                                                 */
/* ------------------------------------------------------------------ */

function reactionFile(name) {
  if (name === 'cry') return 'reaction_cry.gif';
  if (name === 'fly') return 'reaction_flykick.gif';
  if (name === 'wiggle') return 'reaction_wiggle.gif';
  if (name === 'back5') return 'reaction_back5.gif';
  if (name === 'chou') return 'reaction_chou.gif';
  return 'reaction_kick.gif';
}

function stopSfx() {
  sfxToken += 1;
  if (sfxTimer) {
    clearTimeout(sfxTimer);
    sfxTimer = null;
  }
  if (sfxAudio) {
    try {
      sfxAudio.pause();
      sfxAudio.currentTime = 0;
    } catch (error) {
      // ignore
    }
    sfxAudio = null;
  }
}

function startSfx(file) {
  if (sfxAudio) {
    try {
      sfxAudio.pause();
      sfxAudio.currentTime = 0;
    } catch (error) {
      // ignore
    }
  }
  try {
    const audio = new Audio(SFX + file);
    sfxAudio = audio;
    const promise = audio.play();
    if (promise && typeof promise.catch === 'function') promise.catch(() => {});
  } catch (error) {
    // Audio is best-effort; the pet must keep working.
  }
}

function playSfx(name) {
  stopSfx();
  const token = sfxToken;
  if (name === 'cry') {
    startSfx('cry.wav');
  } else if (name === 'wiggle') {
    startSfx('bgm.wav');
  } else if (name === 'kick') {
    startSfx('hit2.wav');
  } else if (name === 'fly') {
    startSfx('windup.m4a');
    sfxTimer = setTimeout(() => {
      if (token !== sfxToken) return;
      startSfx('hit.wav');
    }, 2520);
  }
}

function hideReaction() {
  reactionImage.style.display = 'none';
  reactionImage.removeAttribute('src');
}

function clearReaction(stopSound) {
  reactionSeq += 1;
  if (reactionShowTimer) clearTimeout(reactionShowTimer);
  if (reactionHideTimer) clearTimeout(reactionHideTimer);
  reactionShowTimer = null;
  reactionHideTimer = null;
  hideReaction();
  if (stopSound) stopSfx();
}

function playReaction(name, duration, withSound) {
  if (state.runtime.chatMode !== 'chibi') return;
  clearReaction(true);
  const seq = reactionSeq;
  if (withSound) playSfx(name);
  // The source clears the GIF first, then starts it 30ms later. This makes
  // repeated taps replay the animation instead of pausing at the last frame.
  reactionImage.style.display = 'none';
  reactionShowTimer = setTimeout(() => {
    if (seq !== reactionSeq) return;
    reactionImage.src = MEDIA + reactionFile(name);
    reactionImage.style.display = 'block';
  }, 30);
  reactionHideTimer = setTimeout(() => {
    if (seq !== reactionSeq) return;
    hideReaction();
    if (withSound) stopSfx();
  }, duration);
}

/* ------------------------------------------------------------------ */
/* animation                                                           */
/* ------------------------------------------------------------------ */

function applyCharacterTransform() {
  if (!image) return;
  if (state.runtime.chatMode === 'chibi') {
    const bob = 2.4 * Math.sin(phase) + (typing.active && typing.bobTick === 1 ? -7 : 0);
    const sx = 1 + 0.006 * Math.sin(phase);
    const sy = 1 + 0.012 * Math.sin(phase);
    image.style.transform = `translateY(${bob.toFixed(2)}px) scale(${sx.toFixed(4)}, ${sy.toFixed(4)})`;
  } else {
    const bob = 1.6 * Math.sin(phase);
    const sx = 1 + 0.004 * Math.sin(phase);
    const sy = 1 + 0.009 * Math.sin(phase);
    image.style.transform = `translateY(${bob.toFixed(2)}px) scale(${sx.toFixed(4)}, ${sy.toFixed(4)})`;
  }
}

function animationFrame(now) {
  if (!lastFrame) lastFrame = now;
  const delta = Math.min(48, now - lastFrame);
  lastFrame = now;
  // Match the 120ms tick of the Harmony page: 0.055 rad per tick.
  phase += (delta / 120) * 0.055;
  applyCharacterTransform();
  requestAnimationFrame(animationFrame);
}

/* ------------------------------------------------------------------ */
/* interactions                                                        */
/* ------------------------------------------------------------------ */

function beginWaiting() {
  state.waiting = true;
  stopTyping();
  clearReaction(true);
  state.choices = [];
  render();
}

function sendChoice(text) {
  if (state.waiting) return;
  const value = String(text || '').trim();
  if (!value) return;
  beginWaiting();
  api.sendChat(value, state.runtime.chatMode).catch(() => {
    state.waiting = false;
    render();
  });
}

function openChat() {
  api.focusChat();
}

function toggleMode() {
  const next = state.runtime.chatMode === 'chibi' ? 'paper' : 'chibi';
  api.setChatMode(next).then((runtime) => {
    if (runtime) applyRuntime(runtime);
  }).catch(() => {});
}

function handleCharacterClick() {
  if (state.runtime.chatMode === 'chibi') {
    pokeCount += 1;
    if (pokeCount === 4) {
      playReaction('cry', 8300, true);
      return;
    }
    if (pokeCount === 5) {
      pokeCount = 0;
      playReaction('fly', 3330, true);
      return;
    }
    playReaction('kick', 2300, true);
  } else {
    openChat();
  }
}

function handleBackgroundClick() {
  bgCount += 1;
  if (bgCount >= 5) {
    bgCount = 0;
    playReaction('back5', 7300, true);
    return;
  }
  if (bgCount === 3) playReaction('wiggle', 5700, true);
}

function handleClick(event) {
  if (Date.now() - lastDragEnd < 250) return;
  const target = event.target;
  if (!(target instanceof Element)) return;

  if (target.closest('#pet-main')) {
    api.openMain();
    return;
  }
  if (target.closest('#pet-hide')) {
    api.setPetVisible(false);
    return;
  }
  if (target.closest('#pet-mode')) {
    toggleMode();
    return;
  }
  if (target.closest('.pet-choice')) {
    const button = target.closest('.pet-choice');
    sendChoice(button.dataset.text || button.textContent || '');
    return;
  }
  if (target.closest('#pet-bubble')) {
    openChat();
    return;
  }
  if (target.closest('#pet-character')) {
    handleCharacterClick();
    return;
  }
  if (target.closest('#pet-header')) {
    api.openMain();
    return;
  }
  if (state.runtime.chatMode === 'chibi') handleBackgroundClick();
}

function handlePointerDown(event) {
  if (event.button !== 0) return;
  const target = event.target;
  if (target instanceof Element && target.closest('button')) return;
  dragState = {
    startX: event.clientX,
    startY: event.clientY,
    moved: false
  };
}

function handlePointerMove(event) {
  if (!dragState) return;
  if (!dragState.moved &&
      Math.hypot(event.clientX - dragState.startX, event.clientY - dragState.startY) >= 4) {
    dragState.moved = true;
    api.dragStart();
  }
}

function handlePointerUp() {
  if (!dragState) return;
  if (dragState.moved) {
    api.dragEnd();
    lastDragEnd = Date.now();
  }
  dragState = null;
}

/* ------------------------------------------------------------------ */
/* main-process events                                                 */
/* ------------------------------------------------------------------ */

function hydrateFromSnapshot() {
  const last = lastAssistant();
  if (last) {
    state.reply = String(last.text || '');
    state.expr = api.lib.resolveEmotion(state.reply, last.emotion);
    state.title = String(last.title || '');
  } else {
    // This is what the Harmony desktop card shows before the first message.
    state.reply = '点我，跟你说说话。';
    state.expr = '冷淡';
    state.title = '';
  }
  state.penguin = (state.snapshot && state.snapshot.penguin) || 'cold';
  state.choices = choicesFromSnapshot();
  state.waiting = false;
  stopTyping();
  clearReaction(true);
  render();
}

function handleState(payload) {
  if (!payload) return;
  if (payload.snapshot) state.snapshot = payload.snapshot;
  if (payload.runtime) applyRuntime(payload.runtime);
  render();
}

function applyRuntime(runtime) {
  if (!runtime) return;
  const oldMode = state.runtime.chatMode;
  state.runtime = { ...state.runtime, ...runtime };
  if (oldMode !== state.runtime.chatMode) {
    stopTyping();
    clearReaction(true);
    pokeCount = 0;
    bgCount = 0;
  }
  render();
}

function handleReply(event) {
  if (!event) return;
  if (event.snapshot) state.snapshot = event.snapshot;
  stopTyping();
  clearReaction(true);
  state.waiting = false;
  state.reply = String(event.reply || '');
  state.expr = event.label || '冷淡';
  state.title = String(event.title || '');
  state.penguin = event.penguin || (state.snapshot && state.snapshot.penguin) || 'cold';
  // Local and failed replies carry no options (null / undefined). Match the
  // main window and clear the previous round's options in that case.
  state.choices = Array.isArray(event.options) ? event.options.slice(0, 3) : [];

  if (state.runtime.chatMode === 'chibi' && !event.local && !event.error && state.reply) {
    startTyping(state.reply);
  } else {
    stopTyping();
  }
  if (event.reaction && state.runtime.chatMode === 'chibi') {
    playReaction(event.reaction, 5700, false);
  }
  render();
}

function applyCleared() {
  stopTyping();
  clearReaction(true);
  state.waiting = false;
  state.reply = '都忘了。我们重新开始。';
  state.expr = '冷淡';
  state.title = '';
  state.penguin = (state.snapshot && state.snapshot.penguin) || 'cold';
  state.choices = presetChoices();
  pokeCount = 0;
  bgCount = 0;
  render();
}

function handleChatEvent(event) {
  if (!event) return;
  if (event.type === 'user') {
    beginWaiting();
    return;
  }
  if (event.type === 'user-saved') return;
  if (event.type === 'reply') {
    handleReply(event);
    return;
  }
  if (event.type === 'cleared') applyCleared();
}

/* ------------------------------------------------------------------ */
/* startup                                                             */
/* ------------------------------------------------------------------ */

async function init() {
  root.addEventListener('click', handleClick);
  root.addEventListener('keydown', (event) => {
    if (event.key !== 'Enter' && event.key !== ' ') return;
    if (event.target === bubble) {
      event.preventDefault();
      openChat();
    }
  });
  root.addEventListener('pointerdown', handlePointerDown);
  window.addEventListener('pointermove', handlePointerMove);
  window.addEventListener('pointerup', handlePointerUp);
  window.addEventListener('pointercancel', handlePointerUp);
  window.addEventListener('blur', () => {
    if (dragState && dragState.moved) {
      api.dragEnd();
      lastDragEnd = Date.now();
    }
    dragState = null;
  });

  try {
    const payload = await api.bootstrap();
    state.snapshot = payload.snapshot;
    state.runtime = payload.runtime || state.runtime;
    hydrateFromSnapshot();
  } catch (error) {
    state.snapshot = state.snapshot || { config: {}, messages: [], rounds: [] };
    render();
  }

  api.onState(handleState);
  api.onRuntime(applyRuntime);
  api.onChatEvent(handleChatEvent);

  requestAnimationFrame(animationFrame);
}

init();
