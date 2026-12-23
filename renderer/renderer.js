'use strict';

/*
 * Main-window renderer.  It mirrors the HarmonyOS pages closely: the paper
 * manga page, the chibi page, bookmarks, the profile page and the same
 * panels.  State lives in the main process (PetStore + ChatEngine); this file
 * keeps only the transient presentation state (reply, typing, history page,
 * open panel, draft input).
 */

const api = window.petApi;
const L = api.lib;

const MEDIA = '../assets/media/';
const SFX = '../assets/sfx/';
const BGM = '../assets/bgm/';

const BOOKMARK_IMAGES = [
  'bookmark_card.jpg',
  'bookmark_card2.jpeg',
  'bookmark_card3.jpeg',
  'bookmark_card4.jpg',
  'bookmark_card5.jpeg'
];
const PENGUIN_IMAGES = {
  happy: 'penguin_happy.png',
  like: 'penguin_like.png',
  cute: 'penguin_cute.png',
  shout: 'penguin_shout.png',
  sad: 'penguin_sad.png',
  cold: 'penguin_cold.png'
};
const REACTION_IMAGES = {
  cry: 'reaction_cry.gif',
  fly: 'reaction_flykick.gif',
  wiggle: 'reaction_wiggle.gif',
  back5: 'reaction_back5.gif',
  chou: 'reaction_chou.gif',
  kick: 'reaction_kick.gif'
};

let snapshot = null;
let runtime = { chatMode: 'paper', petVisible: true };
let providers = [];
let story = [];
let defaults = { persona: '', penguinPersona: '' };

let page = 'paper';
let overlay = null; // { type, ... }
let confirmDialog = null; // { title, message, okText, onOk }
let settingsState = null;
let personaState = null;
let bookmarkExpanded = false;
let replaceIndex = -1;
let swipeStart = null;

let editing = false;
let draft = '';
let historyOffset = 0;
let meDraft = { nickname: '', school: '', birthday: '' };

const ui = {
  yourText: '',
  reply: '',
  replyTag: '',
  replyTitle: '',
  inner: '',
  expr: '冷淡',
  choices: [],
  typing: false,
  // True when a message was sent from another window (the desktop pet)
  // while this window could not update its "you" cell immediately.
  pendingOtherUser: false
};

let typing = {
  active: false,
  full: '',
  shown: '',
  index: 0,
  timer: null,
  bobTick: 0
};

let splashOn = true;
let splashReady = false;
let splashTimer = null;

let phase = 0;
let heroTimer = null;
let flipping = false;
let flipTimer = null;

let bgmOn = false;
let bgmMode = '';
let bgmAudio = null;

let sfxCurrent = null;
let sfxTimers = [];
let reaction = '';
let reactionSeq = 0;
let reactionTimers = [];

let pokeCount = 0;
let bgCount = 0;
let tapGuard = 0;
let panicLastTap = 0;
let toastTimer = null;

const $ = (selector, root = document) => root.querySelector(selector);
const $$ = (selector, root = document) => Array.from(root.querySelectorAll(selector));
const sleep = (ms) => new Promise((resolve) => setTimeout(resolve, ms));

function esc(value) {
  return String(value == null ? '' : value)
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')
    .replace(/'/g, '&#39;');
}

function truncate(text, length) {
  const value = String(text == null ? '' : text);
  return value.length > length ? value.substring(0, length) : value;
}

function presetChoices() {
  return ['你好。', '我可以坐在这里吗？', '你在等谁？'];
}

function storyStages() {
  return Array.isArray(story) && story.length > 0 ? story : [];
}

function currentStage() {
  const stages = storyStages();
  if (stages.length === 0) return { location: '羽丘 · 花坛', title: '' };
  const index = Math.max(0, Math.min(Number(snapshot ? snapshot.storyStage : 0) || 0, stages.length - 1));
  return stages[index];
}

function currentChapter() {
  if (!snapshot) return '第 1 话　第一次见面';
  const total = (snapshot.rounds || []).length;
  if (total <= 0) return '第 1 话　第一次见面';
  const title = ui.replyTitle || '';
  if (title) return '第 ' + total + ' 话　' + title;
  if (total === 1) return '第 1 话　第一次见面';
  return '第 ' + total + ' 话';
}

function viewRound() {
  if (!snapshot) return undefined;
  if (historyOffset <= 0) return undefined;
  const list = snapshot.rounds || [];
  const index = list.length - 1 - historyOffset;
  if (index < 0 || index >= list.length) return undefined;
  return list[index];
}

function historyActive() {
  return page === 'paper' && historyOffset > 0 && !!viewRound();
}

function displayYour() {
  const round = page === 'paper' ? viewRound() : undefined;
  return round ? round.yourText : ui.yourText;
}

function displayReply() {
  const round = page === 'paper' ? viewRound() : undefined;
  return round ? round.reply : ui.reply;
}

function displayTag() {
  const round = page === 'paper' ? viewRound() : undefined;
  return round ? '' : ui.replyTag;
}

function displayEmotion() {
  const round = page === 'paper' ? viewRound() : undefined;
  if (round) return round.emotion && round.emotion.length > 0 ? round.emotion : '冷淡';
  return ui.expr || '冷淡';
}

function displayInner() {
  const round = page === 'paper' ? viewRound() : undefined;
  if (round) {
    if (round.inner && round.inner.length > 0) return round.inner;
    return L.innerThought(L.innerKeyOf(round.emotion || '冷淡'));
  }
  if (ui.inner && ui.inner.length > 0) return ui.inner;
  return L.innerThought(L.innerKeyOf(ui.expr || '冷淡'));
}

function displayArticle() {
  const round = page === 'paper' ? viewRound() : undefined;
  if (round) {
    let title = round.title || '';
    const number = (snapshot.rounds || []).length - historyOffset;
    if (!title && number === 1) title = '第一次见面';
    return title.length > 0 ? '第 ' + number + ' 话　' + title : '第 ' + number + ' 话';
  }
  return currentChapter();
}

function bookmarkChapters() {
  const rounds = (snapshot && snapshot.rounds) || [];
  const slots = (snapshot && snapshot.bookmarks) || [];
  const out = [];
  for (let i = 0; i < 5; i++) {
    const index = Number(slots[i]);
    if (!Number.isFinite(index) || index < 0 || index >= rounds.length) {
      out.push('');
      continue;
    }
    const number = index + 1;
    let title = rounds[index].title || '';
    if (!title && number === 1) title = '第一次见面';
    out.push(title.length > 0 ? '第 ' + number + ' 话\n' + title : '第 ' + number + ' 话');
  }
  return out;
}

function penguinImage() {
  const key = (snapshot && snapshot.penguin) || 'cold';
  return PENGUIN_IMAGES[key] || PENGUIN_IMAGES.cold;
}

function emotionImageFor(label) {
  return L.emotionImage(label) || 'cold.png';
}

/* ------------------------------------------------------------------ */
/* boot + state                                                        */
/* ------------------------------------------------------------------ */

function greet() {
  const msgs = (snapshot && snapshot.messages) || [];
  let aiIndex = -1;
  for (let i = msgs.length - 1; i >= 0; i--) {
    if (msgs[i].role === 'assistant' && String(msgs[i].text || '').trim().length > 0) {
      aiIndex = i;
      break;
    }
  }
  if (aiIndex >= 0) {
    const ai = msgs[aiIndex];
    let youText = '';
    for (let i = aiIndex - 1; i >= 0; i--) {
      if (msgs[i].role === 'user') {
        youText = msgs[i].text;
        break;
      }
    }
    ui.yourText = youText;
    ui.reply = ai.text;
    ui.replyTag = '';
    ui.expr = L.resolveEmotion(ai.text, ai.emotion);
    ui.replyTitle = typeof ai.title === 'string' ? ai.title : '';
    ui.inner = typeof ai.inner === 'string' && ai.inner.length > 0
      ? ai.inner
      : L.innerThought(L.innerKeyOf(ui.expr));
    ui.choices = Array.isArray(snapshot.lastChoices) ? snapshot.lastChoices.slice() : [];
    ui.typing = false;
    return;
  }
  if ((snapshot && snapshot.msgTotal) === 0) {
    ui.yourText = '';
    ui.reply = '第一次见。最上面那一格是我给你留的位置，点一下就能说话。';
    ui.replyTag = '';
    ui.replyTitle = '';
    ui.inner = '';
    ui.expr = '冷淡';
    ui.choices = presetChoices();
    ui.typing = false;
    return;
  }
  const memories = (snapshot && snapshot.memories) || [];
  const memory = memories.length > 0 ? String(memories[0].text || '') : '';
  ui.yourText = '';
  ui.reply = memory.length > 0 ? '你回来啦。上次你提过：' + memory.substring(0, 14) : '你回来啦。今天想聊点什么？';
  ui.replyTag = '';
  ui.replyTitle = '';
  ui.inner = '';
  ui.expr = '冷淡';
  ui.choices = presetChoices();
  ui.typing = false;
}

function applyCleared() {
  stopTyping();
  clearReaction(false);
  historyOffset = 0;
  editing = false;
  draft = '';
  bookmarkExpanded = false;
  overlay = null;
  confirmDialog = null;
  snapshot = snapshot || { config: {}, messages: [], rounds: [] };
  ui.yourText = '';
  ui.reply = '都忘了。我们重新开始。';
  ui.replyTag = '';
  ui.replyTitle = '';
  ui.inner = '（……刚才那些，都不算数了吗。）';
  ui.expr = '冷淡';
  ui.choices = presetChoices();
  ui.typing = false;
  render();
  renderSplash();
}

function handleState(payload) {
  if (!payload) return;
  if (payload.snapshot) snapshot = payload.snapshot;
  if (payload.runtime) {
    const oldMode = runtime.chatMode;
    runtime = { ...runtime, ...payload.runtime };
    if ((page === 'paper' || page === 'chibi') && oldMode !== runtime.chatMode) {
      page = runtime.chatMode === 'chibi' ? 'chibi' : 'paper';
      if (page !== 'paper') {
        editing = false;
        draft = '';
      }
      switchBgmForPage();
    }
  }
  if (page === 'me') {
    const active = document.activeElement;
    const focusedInput = active && active.classList && active.classList.contains('text-input');
    if (!focusedInput) {
      const me = (snapshot && snapshot.meInfo) || {};
      meDraft = {
        nickname: me.nickname || '',
        school: me.school || '',
        birthday: me.birthday || ''
      };
    }
  }
  render();
}

function handleRuntime(payload) {
  if (!payload) return;
  const oldMode = runtime.chatMode;
  runtime = { ...runtime, ...payload };
  if ((page === 'paper' || page === 'chibi') && oldMode !== runtime.chatMode) {
    page = runtime.chatMode === 'chibi' ? 'chibi' : 'paper';
    if (page !== 'paper') {
      editing = false;
      draft = '';
    }
    switchBgmForPage();
  }
  render();
}

function handleChatEvent(event) {
  if (!event) return;
  if (event.type === 'user') {
    if ((page === 'paper' || page === 'chibi') && !editing) {
      stopTyping();
      clearReaction(false);
      historyOffset = 0;
      ui.yourText = event.text || '';
      ui.replyTag = '';
      ui.replyTitle = '';
      ui.inner = '';
      ui.typing = false;
      ui.choices = [];
      ui.pendingOtherUser = false;
      render();
    } else {
      // The pet sent this message, or this window is on a page that cannot
      // show it yet. Remember it so the reply can refresh the "you" cell.
      ui.pendingOtherUser = true;
    }
    return;
  }
  if (event.type === 'user-saved') {
    return;
  }
  if (event.type === 'cleared') {
    applyCleared();
    return;
  }
  if (event.type === 'reply') {
    handleReply(event);
  }
}

function handleReply(event) {
  if (event && event.snapshot) snapshot = event.snapshot;
  if (typeof event.userText === 'string' && event.userText.length > 0) {
    // The reply event names the message it answers, so even a message sent
    // from the desktop pet (or a quickly queued one) lands in the right cell.
    ui.yourText = event.userText;
    ui.pendingOtherUser = false;
  } else if (ui.pendingOtherUser) {
    const rounds = (snapshot && Array.isArray(snapshot.rounds)) ? snapshot.rounds : [];
    const last = rounds[rounds.length - 1];
    if (last && typeof last.yourText === 'string') ui.yourText = last.yourText;
    ui.pendingOtherUser = false;
  }
  const failure = !!event.error;
  const local = !!event.local;
  const animate = (page === 'paper' || page === 'chibi') && historyOffset === 0 && !failure && !local;

  const commit = () => {
    stopTyping();
    ui.reply = event.reply || '';
    ui.replyTag = '';
    ui.replyTitle = event.title || '';
    ui.expr = event.label || '冷淡';
    ui.inner = event.inner || '';
    ui.typing = false;
    ui.choices = Array.isArray(event.options) ? event.options.slice(0, 3) : [];
  };

  if (page === 'chibi' && animate) {
    commit();
    if (ui.reply.length > 0) {
      typing.active = true;
      typing.full = ui.reply;
      typing.shown = '';
      typing.index = 0;
      typing.bobTick = 0;
      startTypingTimer();
    }
    render();
    if (event.reaction) playReaction(event.reaction, 5700);
    return;
  }

  if (page === 'paper' && animate) {
    flipTo(false, () => {
      commit();
      render();
      if (event.reaction) playReaction(event.reaction, 5700);
    });
    return;
  }

  commit();
  render();
  if (event.reaction) playReaction(event.reaction, 5700);
}

function handleEditChat() {
  if (!snapshot) return;
  if (overlay) {
    overlay = null;
  }
  if (page !== 'paper' && page !== 'chibi') {
    openPage('paper');
  }
  // A request from the desktop pet should always land in the editable
  // latest page, even if this window was browsing older rounds.
  historyOffset = 0;
  startEdit();
}

/* ------------------------------------------------------------------ */
/* rendering: shared pieces                                            */
/* ------------------------------------------------------------------ */

function render() {
  if (!snapshot) return;
  const active = document.activeElement;
  const activeId = active && active.id;
  const selection = active && typeof active.selectionStart === 'number' ? active.selectionStart : null;

  const root = $('#page-root');
  if (root) root.innerHTML = renderPage();
  renderOverlay();
  drawBackgrounds();
  renderSplash();
  updateHeroTransforms();
  updateTypingDom();
  updateReactionDom();

  if (activeId) {
    const el = document.getElementById(activeId);
    if (el) {
      try {
        el.focus({ preventScroll: true });
        if (selection != null && typeof el.setSelectionRange === 'function') {
          el.setSelectionRange(selection, selection);
        }
      } catch (error) {
        // ignore
      }
    }
  }
}

function renderSplash() {
  const splash = $('#splash');
  if (!splash) return;
  splash.classList.toggle('hiding', !splashOn);
  const hint = $('#splash-hint');
  if (hint) hint.classList.toggle('ready', splashReady);
  const img = $('.splash-icon', splash);
  if (img && img.getAttribute('src') !== MEDIA + 'title_mygo.png') {
    img.setAttribute('src', MEDIA + 'title_mygo.png');
  }
}

function chibiHead(kind) {
  const name = kind === 'chibi' ? ((snapshot.config && snapshot.config.nameChar) || '高松灯')
    : kind === 'bookmark' ? '书签' : '我的';
  const sub = kind === 'chibi' ? '· 桌面小人' : kind === 'bookmark' ? '· 收藏的话' : '· 个人资料';
  return '<div class="chibi-head">'
    + '<span class="chibi-name">' + esc(name) + '</span><span class="chibi-sub">' + esc(sub) + '</span>'
    + '<span class="spacer"></span>'
    + '<button class="chibi-chip" data-action="back-paper">漫画</button>'
    + '<button class="top-btn menu-glyph" data-action="open-menu">≡</button>'
    + '</div>';
}

function topBar(kind) {
  if (kind === 'paper') {
    return '<div class="top-bar">'
      + '<span class="paper-title">' + esc(displayArticle()) + '</span>'
      + '<div class="top-actions">'
      + '<button class="top-btn" data-action="open-page" data-page="chibi">小人</button>'
      + '<button class="top-btn" data-action="open-page" data-page="bookmark">书签</button>'
      + '<button class="top-btn" data-action="open-page" data-page="me">我的</button>'
      + '<button class="top-btn bookmark" data-action="insert-bookmark">插入书签</button>'
      + '<button class="top-btn menu-glyph" data-action="open-menu">≡</button>'
      + '</div></div>';
  }
  return '<div class="chibi-top">' + chibiHead(kind) + '</div>';
}

function bottomTitle() {
  return '<div class="bottom-title" data-action="panic"><img src="' + MEDIA + 'title_mygo.png" alt="MyGO"></div>';
}

function bgmButton() {
  return '<button class="bgm-btn' + (bgmOn ? ' on' : '') + '" data-action="bgm" title="背景音乐">♪</button>';
}

function dotsCanvas(showShadow) {
  return '<canvas class="bg-canvas" id="dots-bg" data-shadow="' + (showShadow ? '1' : '0') + '"></canvas>';
}

function renderPage() {
  switch (page) {
    case 'chibi': return renderChibi();
    case 'bookmark': return renderBookmark();
    case 'me': return renderMe();
    case 'paper':
    default: return renderPaper();
  }
}

/* paper page */

function renderPaper() {
  const round = viewRound();
  const your = displayYour();
  const reply = displayReply();
  const tag = displayTag();
  const expr = displayEmotion();
  const inner = displayInner();
  const showHistory = historyOffset > 0 && !!round;
  const choices = showHistory ? [] : ui.choices;
  const nameChar = (snapshot.config && snapshot.config.nameChar) || '高松灯';
  const msgTotal = snapshot.msgTotal || 0;
  const memTotal = snapshot.memTotal || 0;
  const narration = (storyStages()[Math.max(0, Math.min(Number(snapshot.storyStage) || 0, storyStages().length - 1))] || {}).location || '羽丘 · 花坛';

  const youBlock = editing
    ? '<div class="you-bubble editing">'
      + '<div class="edit-row">'
      + '<input id="pet_chat_input" class="pet-input" type="text" maxlength="200" '
      + 'placeholder="说点什么…" value="' + esc(draft) + '">'
      + '<button class="text-btn" data-action="cancel-edit">取消</button>'
      + '<button class="text-btn send" data-action="send-chat">发送</button>'
      + '</div>'
      + '<div class="hint">键盘发送 · 点取消退出</div>'
      + '</div>'
    : '<div class="you-bubble">'
      + '<div class="your-text' + (your ? '' : ' empty') + '">'
      + esc(your || '点这里说点什么…') + '</div>'
      + '</div>';

  const replyDisplay = reply.length > 0 || ui.typing
    ? (reply || '…') + (ui.typing ? '▌' : '')
    : '';

  const bubble = (reply.length > 0 || ui.typing)
    ? '<div class="her-bubble">'
      + (tag ? '<div class="her-tag">' + esc(tag) + '</div>' : '')
      + '<div class="her-bubble-text">' + esc(replyDisplay) + '</div>'
      + '<svg class="her-bubble-tail" viewBox="0 0 20 14" aria-hidden="true">'
      + '<polygon points="0,0 20,0 4,14" fill="#fff" stroke="#1A161C" stroke-width="2"></polygon>'
      + '</svg>'
      + '</div>'
    : '';

  const historyBtn = showHistory
    ? '<button class="history-arrow" data-action="back-latest" title="回到最新">›</button>'
    : '';

  let choiceHtml = '';
  if (!showHistory && choices.length > 0) {
    choiceHtml = '<div class="paper-choices">'
      + choices.slice(0, 3).map((item) => '<button class="choice-btn" data-action="pick-choice" data-text="' + esc(item) + '">' + esc(item) + '</button>').join('')
      + '</div>';
  }

  return '<div class="page paper-page">'
    + '<canvas class="bg-canvas" id="paper-bg"></canvas>'
    + topBar('paper')
    + '<div class="paper-body"><div class="paper-column">'
    + '<div class="you-area" data-action="tap-you">'
    + '<img class="avatar" src="' + MEDIA + 'anuo.png" alt="你">'
    + '<div class="you-bubble-wrap">'
    + '<svg class="you-arrow" viewBox="0 0 16 18" aria-hidden="true">'
    + '<polygon points="16,0 16,18 0,9" fill="#fff" stroke="#1A161C" stroke-width="2"></polygon>'
    + '</svg>'
    + youBlock
    + '</div></div>'
    + '<div class="her-area">'
    + '<img class="her-face" id="her-face" src="' + MEDIA + emotionImageFor(expr) + '" alt="' + esc(nameChar) + '">'
    + '<div class="her-gradient"></div>'
    + '<div class="her-name">' + esc(nameChar) + '</div>'
    + bubble
    + historyBtn
    + choiceHtml
    + '</div>'
    + '<div class="note-area">'
    + '<div class="note-left">'
    + '<div class="narr-label">旁白</div>'
    + '<div class="narr-text">' + esc(narration) + '</div>'
    + '<div class="note-meta">第 ' + msgTotal + ' 次对话 · 记得 ' + memTotal + ' 件事</div>'
    + '</div>'
    + '<div class="note-right">'
    + '<div class="inner-label">内心</div>'
    + '<div class="inner-text">' + esc(inner || '（……还在想刚才的话。）') + '</div>'
    + '</div></div>'
    + '</div></div>'
    + bottomTitle()
    + bgmButton()
    + '</div>';
}

/* chibi page */

function renderChibi() {
  const nameChar = (snapshot.config && snapshot.config.nameChar) || '高松灯';
  const bubbleText = typing.active ? typing.shown : (ui.reply || '……');
  const editingMarkup = editing
    ? '<input id="pet_chat_input" class="chibi-input" type="text" maxlength="200" '
      + 'placeholder="说点什么…" value="' + esc(draft) + '">'
      + '<div class="chibi-up-actions">'
      + '<button class="text-btn" data-action="cancel-edit">取消</button>'
      + '<button class="text-btn send" data-action="send-chat">发送</button>'
      + '</div>'
    : '<div class="chibi-say' + (ui.yourText ? '' : ' empty') + '">' + esc(ui.yourText || '点这里说点什么…') + '</div>';

  return '<div class="page chibi-page" data-action="chibi-bg">'
    + dotsCanvas(true)
    + '<div class="chibi-top">'
    + chibiHead('chibi')
    + '<img class="chibi-avatar" src="' + MEDIA + 'reader_anuo2.png" alt="' + esc(nameChar) + '">'
    + '<div class="chibi-up-bubble" data-action="start-edit">'
    + '<svg class="chibi-up-arrow" viewBox="0 0 18 12" aria-hidden="true">'
    + '<polygon points="0,12 18,12 9,0" fill="#fff" stroke="#1A161C" stroke-width="2"></polygon>'
    + '</svg>'
    + '<div class="up-bubble">' + editingMarkup + '</div>'
    + '</div>'
    + '</div>'
    + '<div class="chibi-bottom">'
    + '<div class="chibi-bubble">'
    + '<div class="chibi-bubble-text" id="chibi-bubble-text">' + esc(bubbleText) + '</div>'
    + '<svg class="chibi-bubble-tail" viewBox="0 0 20 14" aria-hidden="true">'
    + '<polygon points="0,0 20,0 10,14" fill="#fff" stroke="#1A161C" stroke-width="2"></polygon>'
    + '</svg></div>'
    + '<div class="penguin-stack" data-action="tap-her">'
    + '<div class="penguin-bob" id="penguin-bob">'
    + '<img class="penguin-img" id="chibi-penguin" src="' + MEDIA + penguinImage() + '" alt="企鹅">'
    + '</div>'
    + (reaction ? '<img class="reaction-gif" src="' + MEDIA + (REACTION_IMAGES[reaction] || REACTION_IMAGES.kick) + '" alt="">' : '')
    + '</div></div>'
    + bottomTitle()
    + bgmButton()
    + '</div>';
}

/* bookmark page */

function renderBookmark() {
  const chapters = bookmarkChapters();
  const cards = (slot) => {
    const chapter = chapters[slot] || '';
    return '<button class="bookmark-card" data-action="open-bookmark" data-slot="' + slot + '">'
      + '<img class="bookmark-card-img" src="' + MEDIA + BOOKMARK_IMAGES[slot] + '" alt="">'
      + (chapter ? '<div class="bookmark-card-text">' + esc(chapter) + '</div>' : '')
      + '</button>';
  };
  let right;
  if (bookmarkExpanded) {
    right = '<div class="bookmark-scroll">'
      + [0, 1, 2, 3, 4].map(cards).join('')
      + '</div>';
  } else {
    right = '<div class="bookmark-stack" data-action="expand-bookmarks">'
      + [4, 3, 2, 1, 0].map((slot) => {
        const offset = (slot - 2) * 8;
        return '<div class="bookmark-card in-stack" style="--ox:' + offset + 'px; --oy:' + offset + 'px; --z:' + (4 - slot) + '">'
          + '<img class="bookmark-card-img" src="' + MEDIA + BOOKMARK_IMAGES[slot] + '" alt="">'
          + '</div>';
      }).join('')
      + '</div>';
  }
  return '<div class="page bookmark-page">'
    + dotsCanvas(false)
    + '<div class="bookmark-dim"></div>'
    + topBar('bookmark')
    + '<div class="bookmark-content' + (bookmarkExpanded ? ' expanded' : '') + '">'
    + '<div class="bookmark-left"' + (bookmarkExpanded ? ' data-action="collapse-bookmarks"' : '') + '>'
    + '<div class="bookmark-instruction">在这里查看你的书签\n点击书签前往书签所在的页面</div>'
    + '</div>'
    + '<div class="bookmark-right">' + right + '</div>'
    + '</div>'
    + bottomTitle()
    + '</div>';
}

/* me page */

function renderMe() {
  return '<div class="page me-page">'
    + dotsCanvas(true)
    + topBar('me')
    + '<div class="me-content">'
    + '<img class="me-card-img" src="' + MEDIA + 'me_card.png" alt="">'
    + '<div class="me-form">'
    + '<div class="field"><div class="field-label">昵称</div>'
    + '<input class="text-input" id="me-nickname" maxlength="20" placeholder="还没填写" value="' + esc(meDraft.nickname) + '"></div>'
    + '<div class="field"><div class="field-label">学校</div>'
    + '<input class="text-input" id="me-school" maxlength="20" placeholder="还没填写" value="' + esc(meDraft.school) + '"></div>'
    + '<div class="field"><div class="field-label">生日</div>'
    + '<input class="text-input" id="me-birthday" maxlength="20" placeholder="例如 04-19" value="' + esc(meDraft.birthday) + '"></div>'
    + '<div class="me-note"><div class="small-note">资料只存在本地，用来让她记住你。</div>'
    + '<button class="me-save" data-action="save-me">保存</button></div>'
    + '</div></div>'
    + bottomTitle()
    + '</div>';
}

/* ------------------------------------------------------------------ */
/* canvases                                                            */
/* ------------------------------------------------------------------ */

function prepareCanvas(canvas) {
  const rect = canvas.getBoundingClientRect();
  const width = Math.max(1, Math.round(rect.width));
  const height = Math.max(1, Math.round(rect.height));
  const dpr = window.devicePixelRatio || 1;
  canvas.width = Math.round(width * dpr);
  canvas.height = Math.round(height * dpr);
  const ctx = canvas.getContext('2d');
  ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
  return { ctx, width, height };
}

function drawPaperBackground(canvas) {
  const { ctx, width: w, height: h } = prepareCanvas(canvas);
  if (w <= 0 || h <= 0) return;
  const HEADER = 38;
  const PAPER = '#FAF7FA';
  const INK = '#1A161C';
  const YOU_BG = '#FCEBF3';
  const NOTE_BG = '#FAF8FA';
  const HALFTONE = '#D8D0DC';
  const INSET = 7;

  ctx.fillStyle = PAPER;
  ctx.fillRect(0, 0, w, h);
  const contentHeight = h - HEADER;
  const youBottom = HEADER + contentHeight * 160 / 778;
  const herBottom = youBottom + contentHeight * 464 / 778;

  ctx.fillStyle = INK;
  ctx.fillRect(0, 0, w, HEADER);
  ctx.fillStyle = YOU_BG;
  ctx.fillRect(0, HEADER, w, youBottom - HEADER);
  ctx.fillStyle = '#FFFFFF';
  ctx.fillRect(0, youBottom, w, herBottom - youBottom);
  const splitX = w * 0.54;
  ctx.fillStyle = NOTE_BG;
  ctx.fillRect(0, herBottom, splitX, h - herBottom);
  ctx.fillStyle = '#FFFFFF';
  ctx.fillRect(splitX, herBottom, w - splitX, h - herBottom);
  const innerBottom = h - INSET - 8 - 34;
  ctx.fillStyle = PAPER;
  ctx.fillRect(0, innerBottom, w, h - innerBottom);

  // halftone dots
  ctx.fillStyle = HALFTONE;
  for (let y = youBottom + 14; y < youBottom + 112; y += 11) {
    for (let x = INSET + 12; x < w - INSET - 12; x += 11) {
      ctx.beginPath();
      ctx.arc(x, y, 1.5, 0, Math.PI * 2);
      ctx.fill();
    }
  }

  // speed lines
  const sx0 = INSET;
  const sy0 = youBottom + 8;
  const sx1 = w - INSET;
  const sy1 = herBottom - 8;
  ctx.save();
  ctx.beginPath();
  ctx.rect(sx0, sy0, sx1 - sx0, sy1 - sy0);
  ctx.clip();
  ctx.strokeStyle = '#DCD4E0';
  ctx.lineWidth = 1.4;
  const cx = w / 2 - 18;
  const cy = herBottom - 66;
  const rmax = Math.max(sx1 - sx0, sy1 - sy0) * 1.15;
  const base = Math.min(sx1 - sx0, sy1 - sy0);
  for (let i = 0; i < 46; i++) {
    const angle = Math.PI * 2 * i / 46 + 0.31;
    const r0 = base * 0.52 + (i * 13) % 46;
    ctx.beginPath();
    ctx.moveTo(cx + r0 * Math.cos(angle), cy + r0 * Math.sin(angle));
    ctx.lineTo(cx + rmax * Math.cos(angle), cy + rmax * Math.sin(angle));
    ctx.stroke();
  }
  ctx.restore();

  ctx.fillStyle = '#E9E1EC';
  ctx.beginPath();
  ctx.ellipse(w / 2, herBottom - 8, Math.min(96, w * 0.26), 7, 0, 0, Math.PI * 2);
  ctx.fill();

  ctx.strokeStyle = INK;
  ctx.lineWidth = 4;
  ctx.beginPath();
  ctx.moveTo(INSET, youBottom);
  ctx.lineTo(w - INSET, youBottom);
  ctx.moveTo(INSET, herBottom);
  ctx.lineTo(w - INSET, herBottom);
  ctx.moveTo(splitX, herBottom);
  ctx.lineTo(splitX, innerBottom);
  ctx.stroke();

  ctx.lineWidth = 3.6;
  ctx.strokeRect(INSET, 46, w - INSET * 2, h - HEADER - 16 - 34);
}

function drawDotsBackground(canvas, showShadow) {
  const { ctx, width: w, height: h } = prepareCanvas(canvas);
  if (w <= 0 || h <= 0) return;
  ctx.fillStyle = '#FAF7FA';
  ctx.fillRect(0, 0, w, h);
  if (showShadow) {
    ctx.fillStyle = '#E8E0EA';
    ctx.beginPath();
    ctx.ellipse(w / 2, h * 0.82, Math.min(120, w * 0.3), 12, 0, 0, Math.PI * 2);
    ctx.fill();
  }
  ctx.fillStyle = '#D8D0DC';
  for (let y = 18; y < h; y += 18) {
    for (let x = 14; x < w; x += 18) {
      ctx.beginPath();
      ctx.arc(x, y, 1.4, 0, Math.PI * 2);
      ctx.fill();
    }
  }
}

function drawBackgrounds() {
  const paper = document.getElementById('paper-bg');
  if (paper) drawPaperBackground(paper);
  const dots = document.getElementById('dots-bg');
  if (dots) drawDotsBackground(dots, dots.dataset.shadow === '1');
}

/* ------------------------------------------------------------------ */
/* overlays                                                            */
/* ------------------------------------------------------------------ */

function openOverlay(type) {
  if (!snapshot) return;
  overlay = { type };
  if (type === 'settings') {
    const c = snapshot.config || {};
    settingsState = {
      provider: c.provider || 'deepseek',
      baseUrl: c.baseUrl || '',
      model: c.model || '',
      apiKey: c.apiKey || '',
      nameUser: c.nameUser || '你',
      nameChar: c.nameChar || '她',
      tempText: c.temperature == null ? '0.85' : String(c.temperature)
    };
  } else if (type === 'persona') {
    personaState = {
      slots: Array.isArray(snapshot.personas) ? snapshot.personas.slice(0, 5) : ['', '', '', '', ''],
      selected: Number.isFinite(Number(snapshot.personaChibi)) ? Number(snapshot.personaChibi) : 1,
      paper: Number(snapshot.personaPaper) || 0,
      chibi: Number(snapshot.personaChibi) || 1
    };
    while (personaState.slots.length < 5) personaState.slots.push('');
    if (personaState.selected < 0 || personaState.selected > 4) personaState.selected = 1;
  }
  render();
}

function closeOverlay() {
  overlay = null;
  settingsState = null;
  personaState = null;
  replaceIndex = -1;
  render();
}

function panelHeader(title, extra) {
  return '<div class="panel-head"><div class="panel-title">' + esc(title)
    + (extra ? '<small>' + esc(extra) + '</small>' : '')
    + '</div><button class="panel-close" data-action="close-overlay">×</button></div>';
}

function renderOverlay() {
  const root = $('#overlay-root');
  if (!root) return;
  let html = '';
  if (overlay) {
    switch (overlay.type) {
      case 'settings': html += renderSettingsPanel(); break;
      case 'memory': html += renderMemoryPanel(); break;
      case 'menu': html += renderMenuPanel(); break;
      case 'desktop': html += renderDesktopPanel(); break;
      case 'persona': html += renderPersonaPanel(); break;
      case 'story': html += renderStoryPanel(); break;
      case 'replace': html += renderReplacePanel(); break;
      default: break;
    }
  }
  if (confirmDialog) {
    html += '<div class="confirm-backdrop" data-action="confirm-cancel">'
      + '<div class="confirm-panel" data-action="noop">'
      + '<div class="confirm-title">' + esc(confirmDialog.title || '') + '</div>'
      + '<div class="confirm-message">' + esc(confirmDialog.message || '') + '</div>'
      + '<div class="confirm-actions">'
      + '<button class="btn btn-secondary" data-action="confirm-cancel">取消</button>'
      + '<button class="btn btn-primary" data-action="confirm-ok">' + esc(confirmDialog.okText || '确定') + '</button>'
      + '</div></div></div>';
  }
  root.innerHTML = html;
}

function renderSettingsPanel() {
  const s = settingsState;
  if (!s) return '';
  const chips = providers.map((provider) => {
    const selected = s.provider === provider.key;
    return '<button class="chip' + (selected ? ' selected' : '') + '" data-action="settings-preset" data-key="' + esc(provider.key) + '">' + esc(provider.label) + '</button>';
  }).join('');
  const field = (label, key, placeholder, value) => '<div class="form-field">'
    + '<div class="form-label">' + esc(label) + '</div>'
    + '<input class="form-input" data-settings="' + key + '" placeholder="' + esc(placeholder) + '" value="' + esc(value) + '">'
    + '</div>';
  return '<div class="modal-backdrop" data-action="close-overlay"><div class="panel settings-panel" data-action="noop">'
    + panelHeader('设置')
    + '<div class="panel-scroll">'
    + '<div class="form-field"><div class="form-label">服务商</div><div class="chips">' + chips + '</div></div>'
    + field('你的名字', 'nameUser', '你', s.nameUser)
    + field('她的名字', 'nameChar', '高松灯', s.nameChar)
    + field('接口地址', 'baseUrl', 'https://api.deepseek.com/v1', s.baseUrl)
    + field('模型', 'model', 'deepseek-chat', s.model)
    + field('API Key', 'apiKey', 'sk-...', s.apiKey)
    + field('温度（0.1 - 1.5）', 'tempText', '0.85', s.tempText)
    + '<div class="key-note"><button class="link-btn" data-action="settings-clear-key">清空 Key</button><div class="small-note">保存时为空即删除</div></div>'
    + '<div class="small-note">Key 保存在应用私有文件 api_key.txt，发消息时才读取，不会上传；留空保存会删除。</div>'
    + '</div>'
    + '<div class="panel-actions"><button class="btn btn-secondary" data-action="close-overlay">取消</button>'
    + '<button class="btn btn-primary" data-action="save-settings">保存</button></div>'
    + '</div></div>';
}

function renderMemoryPanel() {
  const messages = (snapshot.messages || []).slice().reverse();
  const nameChar = (snapshot.config && snapshot.config.nameChar) || '高松灯';
  let list;
  if (messages.length === 0) {
    list = '<div class="memory-empty"><div>（还没有对话记录。）</div><div class="small-note">跟她说句话，就会出现在这里。</div></div>';
  } else {
    list = '<div class="memory-list">' + messages.map((message) => {
      const you = message.role === 'user';
      const role = you ? '你' : nameChar;
      const time = formatClock(message.ts);
      return '<div class="memory-item' + (you ? ' you' : '') + '">'
        + '<div class="memory-meta"><b>' + esc(role) + '</b><span>' + esc(time) + '</span></div>'
        + '<div class="memory-body">' + esc(message.text) + '</div>'
        + '</div>';
    }).join('') + '</div>';
  }
  return '<div class="modal-backdrop" data-action="close-overlay"><div class="panel memory-panel" data-action="noop">'
    + panelHeader('过往经历', '共 ' + (snapshot.msgTotal || 0) + ' 条对话')
    + '<div class="panel-scroll">' + list + '</div>'
    + '<div class="panel-actions"><button class="btn btn-danger" data-action="memory-clear">清空</button>'
    + '<button class="btn btn-secondary" data-action="close-overlay">关闭</button></div>'
    + '</div></div>';
}

function formatClock(ts) {
  const date = new Date(Number(ts) || Date.now());
  const hh = String(date.getHours()).padStart(2, '0');
  const mm = String(date.getMinutes()).padStart(2, '0');
  return hh + ':' + mm;
}

function renderMenuPanel() {
  const mode = page === 'paper' || page === 'chibi' ? page : page;
  const modes = [['paper', '漫画'], ['chibi', '小人'], ['bookmark', '书签'], ['me', '我的']];
  const modeChips = modes.map(([value, label]) => '<button class="mode-chip' + (mode === value ? ' selected' : '')
    + '" data-action="menu-mode" data-mode="' + value + '">' + label + '</button>').join('');
  const panicOn = !!(snapshot.config && snapshot.config.panicOn);
  const row = (title, sub, action, extra) => '<button class="menu-row" data-action="' + action + '">'
    + '<div class="menu-row-text"><div class="menu-row-title">' + esc(title) + '</div>'
    + (sub ? '<div class="menu-row-sub">' + esc(sub) + '</div>' : '') + '</div>'
    + (extra || '<span class="menu-row-arrow">›</span>') + '</button>';

  return '<div class="modal-backdrop" data-action="close-overlay"><div class="panel menu-panel" data-action="noop">'
    + panelHeader('菜单')
    + '<div class="menu-modes">' + modeChips + '</div>'
    + row('说话', '回到漫画页，点你的格子', 'menu-speak')
    + '<div class="menu-sep"></div>'
    + row('桌面宠物 / 漫画卡片', '让她一直留在桌面上，跟着对话走', 'menu-desktop')
    + '<div class="menu-sep"></div>'
    + row('过往经历', '', 'menu-memory')
    + '<div class="menu-sep"></div>'
    + row('剧情', '看看你们走到哪一段了', 'menu-story')
    + '<div class="menu-sep"></div>'
    + row('性格', '存五条性格，漫画和小人各选一条', 'menu-persona')
    + '<div class="menu-sep"></div>'
    + row('设置', '', 'menu-settings')
    + '<div class="menu-sep"></div>'
    + '<div class="switch-row menu-switch"><div class="menu-row-text"><div class="menu-row-title">防社死</div>'
    + '<div class="menu-row-sub">打开后，连点页面底部标题两次：马上静音、卡片收起并退出应用</div></div>'
    + '<button class="switch' + (panicOn ? ' on' : '') + '" data-action="panic-toggle" aria-label="防社死"></button></div>'
    + '<div class="menu-sep"></div>'
    + '<button class="menu-row danger" data-action="menu-clear">撕毁对话与过往经历</button>'
    + '</div></div>';
}

function renderDesktopPanel() {
  const charName = (snapshot.config && snapshot.config.nameChar) || '高松灯';
  const visible = !!runtime.petVisible;
  const petMode = runtime.chatMode === 'chibi' ? 'chibi' : 'paper';
  const previewImage = MEDIA + (petMode === 'chibi' ? penguinImage() : emotionImageFor(ui.expr));
  return '<div class="modal-backdrop" data-action="close-overlay"><div class="panel desktop-panel" data-action="noop">'
    + panelHeader('桌面宠物')
    + '<div class="desktop-preview"><div class="preview-card">'
    + '<img class="preview-img" src="' + previewImage + '" alt="' + esc(charName) + '">'
    + '<div class="preview-panel">'
    + '<div class="preview-name">' + esc(charName) + '</div>'
    + '<div class="preview-line"></div>'
    + '<div class="preview-choice"></div><div class="preview-choice short"></div>'
    + '</div>'
    + '<div class="preview-talk">'
    + '<div class="preview-line"></div><div class="preview-line short"></div><div class="preview-line"></div>'
    + '</div></div></div>'
    + '<div class="desktop-copy"><h3>桌面宠物</h3>'
    + '<p>把最近一话的她放到系统桌面，台词、表情和话数都跟着对话走。</p>'
    + '<p>每次回复后自动同步。</p></div>'
    + '<div class="small-note desktop-note">桌宠是一个透明置顶的小窗口，可以拖动，也可以随时从托盘重新显示。'
    + '在桌宠上点一下就能像这里一样聊天、选选项或看表情。</div>'
    + '<div class="panel-actions"><button class="btn btn-secondary" data-action="desktop-switch">'
    + (petMode === 'chibi' ? '换成漫画形象' : '换成小人形象') + '</button>'
    + '<button class="btn btn-primary" data-action="desktop-toggle">' + (visible ? '隐藏桌宠' : '显示桌宠') + '</button></div>'
    + '</div></div>';
}

function renderPersonaPanel() {
  const s = personaState;
  if (!s) return '';
  const badge = (index) => {
    const p = s.paper === index;
    const c = s.chibi === index;
    if (p && c) return '漫画+小人';
    if (p) return '漫画';
    if (c) return '小人';
    return '未使用';
  };
  const slots = s.slots.map((text, index) => {
    const b = badge(index);
    return '<div class="persona-col">'
      + '<button class="persona-slot' + (s.selected === index ? ' selected' : '') + '" data-action="persona-slot" data-slot="' + index + '">' + (index + 1) + '</button>'
      + '<div class="persona-badge' + (b === '未使用' ? ' none' : '') + '">' + esc(b) + '</div>'
      + '</div>';
  }).join('');
  const text = s.slots[s.selected] || '';
  return '<div class="modal-backdrop" data-action="close-overlay"><div class="panel persona-panel" data-action="noop">'
    + panelHeader('性格')
    + '<div class="small-note persona-note">最多存五条性格。漫画和小人可以用不同的性格，对话是连续的。</div>'
    + '<div class="persona-slots">' + slots + '</div>'
    + '<textarea class="persona-textarea" id="persona-text" placeholder="例如：你叫高松灯，说话短，有一点自己的脾气……">' + esc(text) + '</textarea>'
    + '<div class="persona-foot"><button class="link-btn" data-action="persona-restore">恢复默认</button><div class="small-note" id="persona-count">' + text.length + ' 字</div></div>'
    + '<div class="persona-actions">'
    + '<button class="persona-btn' + (s.paper === s.selected ? ' selected' : '') + '" data-action="persona-use-paper">' + (s.paper === s.selected ? '漫画：这一条' : '用在漫画') + '</button>'
    + '<button class="persona-btn' + (s.chibi === s.selected ? ' selected' : '') + '" data-action="persona-use-chibi">' + (s.chibi === s.selected ? '小人：这一条' : '用在小人') + '</button>'
    + '</div>'
    + '<div class="panel-actions"><button class="btn btn-secondary" data-action="close-overlay">取消</button>'
    + '<button class="btn btn-primary" data-action="save-persona">保存</button></div>'
    + '</div></div>';
}

function renderStoryPanel() {
  const stages = storyStages();
  const stage = currentStage();
  const index = Math.max(0, Math.min(Number(snapshot.storyStage) || 0, Math.max(0, stages.length - 1)));
  const safeStage = stages[index] || stage;
  const percent = stages.length > 0 ? Math.round((index + 1) * 100 / stages.length) : 0;
  const next = stages[index + 1];
  const nextHtml = next
    ? '<div class="story-next"><p>下一段：' + esc(next.title) + '</p>'
      + '<p>继续和她说话就会往前推进；聊到「' + esc((next.keywords || []).join('、')) + '」会快一些。</p></div>'
    : '<div class="story-next">已经走到最后一段了。</div>';
  return '<div class="modal-backdrop" data-action="close-overlay"><div class="panel story-panel" data-action="noop">'
    + panelHeader('剧情')
    + '<div class="story-location">地点：' + esc(safeStage.location || '') + '</div>'
    + '<div class="story-progress"><div class="story-bar" style="width:' + percent + '%"></div></div>'
    + '<div class="story-text">第 ' + (index + 1) + ' / ' + stages.length + ' 段 · ' + esc(safeStage.title || '') + '</div>'
    + nextHtml
    + '<div class="panel-actions"><button class="btn btn-primary" data-action="close-overlay">知道了</button></div>'
    + '</div></div>';
}

function renderReplacePanel() {
  const buttons = [0, 1, 2, 3, 4].map((slot) => '<button class="btn btn-secondary" data-action="bookmark-pick" data-slot="' + slot + '">书签 ' + (slot + 1) + '</button>').join('');
  return '<div class="modal-backdrop" data-action="close-overlay"><div class="panel replace-panel" data-action="noop">'
    + '<div class="confirm-title">书签都插满了，要替换哪一个？</div>'
    + '<div class="replace-actions">' + buttons + '</div>'
    + '<div class="panel-actions"><button class="btn btn-secondary" data-action="close-overlay">取消</button></div>'
    + '</div></div>';
}

/* ------------------------------------------------------------------ */
/* actions                                                             */
/* ------------------------------------------------------------------ */

function openPage(mode) {
  const target = mode === 'chibi' || mode === 'bookmark' || mode === 'me' ? mode : 'paper';
  page = target;
  overlay = null;
  clearReaction(false);
  if (page !== 'paper') {
    editing = false;
    draft = '';
  }
  if (page === 'paper' || page === 'chibi') {
    switchBgmForPage();
    api.setChatMode(page).catch(() => {});
  }
  if (page === 'me') {
    const me = (snapshot && snapshot.meInfo) || {};
    meDraft = {
      nickname: me.nickname || '',
      school: me.school || '',
      birthday: me.birthday || ''
    };
  }
  render();
}

function switchBgmForPage() {
  const desired = page === 'chibi' ? 'chibi' : page === 'paper' ? 'manga' : bgmMode;
  if (!desired) return;
  if (!bgmAudio || bgmMode !== desired) {
    if (bgmAudio) bgmAudio.pause();
    bgmMode = desired;
    bgmAudio = new Audio(BGM + (desired === 'chibi' ? 'chibi.mp3' : 'manga.mp3'));
    bgmAudio.loop = true;
    bgmAudio.volume = 0.55;
  }
  if (bgmOn) {
    bgmAudio.play().catch(() => {});
  } else {
    bgmAudio.pause();
  }
}

function toggleBgm() {
  bgmOn = !bgmOn;
  switchBgmForPage();
  render();
}

function startEdit() {
  if (page === 'paper' && historyOffset > 0) {
    showToast('左滑回到最新一轮才能说话');
    return;
  }
  if (page !== 'paper' && page !== 'chibi') return;
  if (editing) return;
  editing = true;
  draft = '';
  ui.replyTag = '';
  tapGuard = Date.now();
  render();
  setTimeout(() => {
    const input = document.getElementById('pet_chat_input');
    if (input) {
      input.focus();
      try { input.setSelectionRange(input.value.length, input.value.length); } catch (error) {}
    }
  }, 180);
}

function cancelEdit() {
  editing = false;
  draft = '';
  render();
}

function pickChoice(text) {
  if (historyOffset > 0) return;
  draft = String(text || '');
  sendMessage(draft);
}

function sendMessage(raw) {
  const text = String(raw == null ? draft : raw).trim();
  editing = false;
  draft = '';
  if (text.length === 0) {
    render();
    return;
  }
  pokeCount = 0;
  clearReaction(false);
  historyOffset = 0;
  stopTyping();
  ui.yourText = text;
  ui.replyTag = '';
  ui.replyTitle = '';
  ui.inner = '';
  ui.typing = false;
  ui.choices = [];
  const keyEmpty = !snapshot.config || !String(snapshot.config.apiKey || '').trim();
  if (keyEmpty) {
    showToast('没有读到 API Key，正在用本地台词。（设置 → API Key）');
  }
  render();
  const mode = page === 'chibi' ? 'chibi' : 'paper';
  api.sendChat(text, mode).catch((error) => {
    showToast('发送失败：' + (error && error.message ? error.message : String(error)));
  });
}

function goOlder() {
  if (page !== 'paper' || editing) return;
  const total = (snapshot.rounds || []).length;
  if (total <= 0) return;
  if (historyOffset >= total - 1) {
    showToast('已经是最早的一轮了');
    return;
  }
  flipTo(true, () => {
    historyOffset += 1;
    render();
  });
}

function goNewer() {
  if (page !== 'paper' || editing || historyOffset <= 0) return;
  flipTo(false, () => {
    historyOffset -= 1;
    render();
  });
}

function backToLatest() {
  if (historyOffset <= 0) return;
  flipTo(false, () => {
    historyOffset = 0;
    render();
  });
}

function flipTo(forward, action) {
  if (flipping) {
    action();
    return;
  }
  flipping = true;
  api.capturePage().then((url) => {
    if (!url) {
      action();
      flipping = false;
      return;
    }
    const layer = $('#flip-layer');
    if (!layer) {
      action();
      flipping = false;
      return;
    }
    layer.innerHTML = '<div class="flip-card" style="background-image:url(\'' + url + '\')">'
      + '<div class="flip-shade"></div></div>';
    layer.hidden = false;
    const card = layer.querySelector('.flip-card');
    const shade = layer.querySelector('.flip-shade');
    if (!card || !shade) {
      action();
      layer.hidden = true;
      layer.innerHTML = '';
      flipping = false;
      return;
    }
    card.style.transformOrigin = forward ? '100% 50%' : '0% 50%';
    card.style.transform = 'rotateY(0deg)';
    // force layout
    void card.offsetWidth;
    action();
    requestAnimationFrame(() => {
      requestAnimationFrame(() => {
        card.style.transition = 'transform 460ms cubic-bezier(0.42, 0, 0.58, 1)';
        card.style.transform = 'rotateY(' + (forward ? 95 : -95) + 'deg)';
        shade.style.transition = 'opacity 460ms cubic-bezier(0.42, 0, 0.58, 1)';
        shade.style.opacity = '0.35';
      });
    });
    clearTimeout(flipTimer);
    flipTimer = setTimeout(() => {
      layer.hidden = true;
      layer.innerHTML = '';
      flipping = false;
    }, 480);
  }).catch(() => {
    action();
    flipping = false;
  });
}

function insertBookmark() {
  const rounds = (snapshot && snapshot.rounds) || [];
  if (rounds.length === 0) {
    showToast('还没有可以标记的对话');
    return;
  }
  const index = rounds.length - 1 - historyOffset;
  if (index < 0) {
    showToast('这一轮已经不在记录里了');
    return;
  }
  const bookmarks = (snapshot.bookmarks || []).slice(0, 5);
  let empty = -1;
  for (let i = 0; i < 5; i++) {
    if (!(Number(bookmarks[i]) >= 0)) { empty = i; break; }
  }
  if (empty >= 0) {
    setBookmarkSlot(empty, index);
    return;
  }
  replaceIndex = index;
  openOverlay('replace');
}

async function setBookmarkSlot(slot, index) {
  try {
    const result = await api.setBookmark(slot, index);
    if (result) snapshot = result;
  } catch (error) {
    showToast('书签保存失败');
  }
  render();
  showToast('书签 ' + (slot + 1) + ' 已插在第 ' + (index + 1) + ' 轮');
}

function applyBookmark(slot, index) {
  const old = (snapshot.bookmarks || [])[slot];
  if (!(Number(old) >= 0) || Number(old) === index) {
    setBookmarkSlot(slot, index);
    return;
  }
  confirmDialog = {
    title: '书签已经插在其他页面',
    message: '要把书签 ' + (slot + 1) + ' 换到这一轮吗？',
    okText: '换到此页',
    onOk: () => setBookmarkSlot(slot, index)
  };
  render();
}

function openBookmarkedRound(slot) {
  const index = Number((snapshot.bookmarks || [])[slot]);
  if (!(index >= 0)) {
    showToast('这个书签还没有插在任何一页');
    return;
  }
  const rounds = (snapshot.rounds || []).length;
  openPage('paper');
  historyOffset = Math.max(0, rounds - 1 - index);
  render();
}

function clearReaction(doRender = true) {
  reactionSeq += 1;
  reaction = '';
  reactionTimers.forEach((id) => clearTimeout(id));
  reactionTimers = [];
  stopAllSfx();
  if (doRender && page === 'chibi') render();
}

function stopAllSfx() {
  sfxTimers.forEach((id) => clearTimeout(id));
  sfxTimers = [];
  if (sfxCurrent) {
    try { sfxCurrent.pause(); } catch (error) {}
    sfxCurrent = null;
  }
}

function playSfxFor(name) {
  stopAllSfx();
  if (name === 'fly') {
    const windup = new Audio(SFX + 'windup.m4a');
    sfxCurrent = windup;
    windup.play().catch(() => {});
    sfxTimers.push(setTimeout(() => {
      const hit = new Audio(SFX + 'hit.wav');
      sfxCurrent = hit;
      hit.play().catch(() => {});
    }, 2520));
    return;
  }
  const files = { cry: 'cry.wav', wiggle: 'bgm.wav', kick: 'hit2.wav' };
  if (files[name]) {
    const audio = new Audio(SFX + files[name]);
    sfxCurrent = audio;
    audio.play().catch(() => {});
  }
}

function playReaction(name, ms) {
  const seq = ++reactionSeq;
  reaction = '';
  reactionTimers.forEach((id) => clearTimeout(id));
  reactionTimers = [];
  playSfxFor(name);
  render();
  const showTimer = setTimeout(() => {
    if (seq !== reactionSeq) return;
    reaction = name;
    render();
  }, 30);
  const hideTimer = setTimeout(() => {
    if (seq !== reactionSeq) return;
    reaction = '';
    stopAllSfx();
    render();
  }, ms);
  reactionTimers.push(showTimer, hideTimer);
}

function tapHer() {
  tapGuard = Date.now();
  pokeCount += 1;
  if (pokeCount === 4) {
    playReaction('cry', 8300);
    return;
  }
  if (pokeCount === 5) {
    pokeCount = 0;
    playReaction('fly', 3330);
    return;
  }
  playReaction('kick', 2300);
}

function handleChibiBackgroundClick(event) {
  if (editing) return;
  if (Date.now() - tapGuard < 300) return;
  // ignore clicks that landed on a control
  if (event && event.target && event.target.closest && event.target.closest('[data-action]') !== event.currentTarget) return;
  bgCount += 1;
  if (bgCount >= 5) {
    bgCount = 0;
    playReaction('back5', 7300);
    return;
  }
  if (bgCount === 3) {
    playReaction('wiggle', 5700);
  }
}

function panicTap() {
  if (!snapshot.config || !snapshot.config.panicOn) return;
  const now = Date.now();
  if (now - panicLastTap <= 700) {
    panicLastTap = 0;
    panicExit();
    return;
  }
  panicLastTap = now;
}

function panicExit() {
  stopTyping();
  clearReaction(false);
  if (bgmAudio) { try { bgmAudio.pause(); } catch (error) {} }
  api.panicExit().catch(() => {});
}

function confirmClear(title) {
  confirmDialog = {
    title: title || '撕毁',
    message: '撕毁全部对话与过往经历？插着的书签也会一起清空。',
    okText: '撕毁',
    onOk: clearAll
  };
  render();
}

async function clearAll() {
  try {
    const result = await api.clearAll();
    if (result) snapshot = result;
  } catch (error) {
    showToast('清空失败');
  }
  applyCleared();
  showToast('已撕毁');
}

async function saveMe() {
  const me = {
    nickname: String(meDraft.nickname || '').trim(),
    school: String(meDraft.school || '').trim(),
    birthday: String(meDraft.birthday || '').trim()
  };
  try {
    const result = await api.setMe(me);
    if (result) snapshot = result;
    meDraft = me;
    showToast('资料已保存。');
  } catch (error) {
    showToast('保存失败');
  }
  render();
}

async function saveSettings() {
  if (!settingsState || !snapshot) return;
  const s = settingsState;
  const base = snapshot.config || {};
  const temp = parseFloat(s.tempText);
  const nameUser = String(s.nameUser || '').trim();
  const nameChar = String(s.nameChar || '').trim();
  const cfg = {
    ...base,
    provider: s.provider,
    baseUrl: String(s.baseUrl || '').trim(),
    model: String(s.model || '').trim(),
    apiKey: String(s.apiKey || '').trim(),
    temperature: Number.isFinite(temp) && temp > 0 ? temp : 0.85,
    maxTokens: base.maxTokens,
    persona: base.persona,
    nameUser: nameUser.length > 0 ? nameUser.substring(0, 8) : '你',
    nameChar: nameChar.length > 0 ? nameChar.substring(0, 8) : '她',
    panicOn: base.panicOn
  };
  try {
    const result = await api.updateConfig(cfg);
    if (result) snapshot = result;
  } catch (error) {
    showToast('保存失败');
    return;
  }
  closeOverlay();
  showToast('已保存。下一句就用新配置。');
}

async function savePersona() {
  if (!personaState) return;
  const s = personaState;
  s.slots[s.selected] = s.slots[s.selected] || '';
  const list = s.slots.map((value) => String(value || '').trim());
  while (list.length < 5) list.push('');
  try {
    const result = await api.setPersonas(list, s.paper, s.chibi);
    if (result) snapshot = result;
  } catch (error) {
    showToast('保存失败');
    return;
  }
  closeOverlay();
  showToast('性格已保存，下一句生效。');
}

async function togglePanic() {
  if (!snapshot) return;
  const cfg = { ...snapshot.config, panicOn: !!(snapshot.config && snapshot.config.panicOn) ? false : true };
  try {
    const result = await api.updateConfig(cfg);
    if (result) snapshot = result;
  } catch (error) {
    showToast('保存失败');
  }
  render();
}

/* ------------------------------------------------------------------ */
/* typing + motion + audio                                             */
/* ------------------------------------------------------------------ */

function stopTyping() {
  if (typing.timer) {
    clearInterval(typing.timer);
    typing.timer = null;
  }
  typing.active = false;
}

function startTypingTimer() {
  stopTyping();
  if (!typing.full) return;
  typing.active = true;
  typing.timer = setInterval(() => {
    if (!typing.active) return;
    typing.index += 1;
    if (typing.index >= typing.full.length) {
      typing.shown = typing.full;
      typing.active = false;
      stopTyping();
      updateTypingDom();
      return;
    }
    typing.shown = typing.full.substring(0, typing.index);
    typing.bobTick = typing.bobTick === 1 ? 0 : 1;
    updateTypingDom();
  }, 90);
}

function updateTypingDom() {
  const bubble = document.getElementById('chibi-bubble-text');
  if (bubble) {
    bubble.textContent = typing.active ? typing.shown : (ui.reply || '……');
  }
}

function updateHeroTransforms() {
  const paperFace = document.getElementById('her-face');
  if (paperFace) {
    const sx = 1.5 * (1 + 0.004 * Math.sin(phase));
    const sy = 1.5 * (1 + 0.009 * Math.sin(phase));
    paperFace.style.transform = 'translateY(' + (1.6 * Math.sin(phase)).toFixed(3) + 'px) scale(' + sx.toFixed(5) + ',' + sy.toFixed(5) + ')';
  }
  const bob = document.getElementById('penguin-bob');
  const penguin = document.getElementById('chibi-penguin');
  if (bob) {
    const y = 2.4 * Math.sin(phase) + (typing.bobTick === 1 ? -7 : 0);
    bob.style.transform = 'translateY(' + y.toFixed(2) + 'px)';
  }
  if (penguin) {
    const sx = 1 + 0.006 * Math.sin(phase);
    const sy = 1 + 0.012 * Math.sin(phase);
    penguin.style.transform = 'scale(' + sx.toFixed(5) + ',' + sy.toFixed(5) + ')';
  }
}

function updateReactionDom() {
  // Reaction changes are rendered through render(); this is only here so the
  // method stays symmetric with updateTypingDom.
}

function startMotion() {
  if (heroTimer) return;
  heroTimer = setInterval(() => {
    phase = (phase + 0.055) % (Math.PI * 2);
    updateHeroTransforms();
  }, 120);
}

/* ------------------------------------------------------------------ */
/* toast + events                                                      */
/* ------------------------------------------------------------------ */

function showToast(message) {
  const el = $('#toast');
  if (!el) return;
  el.textContent = message;
  el.hidden = false;
  el.style.animation = 'none';
  void el.offsetWidth;
  el.style.animation = '';
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => {
    el.hidden = true;
  }, 2400);
}

function closeConfirm() {
  confirmDialog = null;
  render();
}

async function onAction(action, el, event) {
  switch (action) {
    case 'noop':
      return;
    case 'open-page':
      openPage(el.dataset.page);
      break;
    case 'back-paper':
      openPage('paper');
      break;
    case 'open-menu':
      tapGuard = Date.now();
      overlay = { type: 'menu' };
      render();
      break;
    case 'close-overlay':
      closeOverlay();
      break;
    case 'insert-bookmark':
      insertBookmark();
      break;
    case 'tap-you':
      if (event && event.target && event.target.closest && event.target.closest('.edit-actions')) return;
      startEdit();
      break;
    case 'start-edit':
      startEdit();
      break;
    case 'cancel-edit':
      cancelEdit();
      break;
    case 'send-chat':
      sendMessage(draft);
      break;
    case 'pick-choice':
      pickChoice(el.dataset.text);
      break;
    case 'back-latest':
      backToLatest();
      break;
    case 'bgm':
      toggleBgm();
      break;
    case 'panic':
      panicTap();
      break;
    case 'chibi-bg':
      if (event && event.target !== el) {
        const control = event.target.closest && event.target.closest('[data-action]');
        if (control && control !== el) return;
      }
      if (editing) return;
      if (Date.now() - tapGuard < 300) return;
      bgCount += 1;
      if (bgCount >= 5) {
        bgCount = 0;
        playReaction('back5', 7300);
      } else if (bgCount === 3) {
        playReaction('wiggle', 5700);
      }
      break;
    case 'tap-her':
      tapHer();
      break;
    case 'expand-bookmarks':
      tapGuard = Date.now();
      bookmarkExpanded = true;
      render();
      break;
    case 'collapse-bookmarks':
      bookmarkExpanded = false;
      render();
      break;
    case 'open-bookmark':
      openBookmarkedRound(Number(el.dataset.slot));
      break;
    case 'save-me':
      await saveMe();
      break;
    case 'settings-preset': {
      const provider = providers.find((item) => item.key === el.dataset.key);
      if (provider && settingsState) {
        settingsState.provider = provider.key;
        settingsState.baseUrl = provider.baseUrl;
        settingsState.model = provider.model;
        render();
      }
      break;
    }
    case 'settings-clear-key':
      if (settingsState) {
        settingsState.apiKey = '';
        render();
      }
      break;
    case 'save-settings':
      await saveSettings();
      break;
    case 'menu-mode':
      openPage(el.dataset.mode);
      break;
    case 'menu-speak':
      overlay = null;
      if (page !== 'paper' && page !== 'chibi') {
        openPage('paper');
      }
      startEdit();
      break;
    case 'menu-desktop':
      openOverlay('desktop');
      break;
    case 'menu-memory':
      openOverlay('memory');
      break;
    case 'menu-story':
      openOverlay('story');
      break;
    case 'menu-persona':
      openOverlay('persona');
      break;
    case 'menu-settings':
      openOverlay('settings');
      break;
    case 'menu-clear':
      overlay = null;
      confirmClear('撕毁');
      break;
    case 'memory-clear':
      confirmClear('撕毁');
      break;
    case 'confirm-cancel':
      closeConfirm();
      break;
    case 'confirm-ok': {
      const dialog = confirmDialog;
      if (!dialog) break;
      confirmDialog = null;
      try {
        if (dialog.onOk) await dialog.onOk();
      } catch (error) {
        showToast('操作失败');
      }
      break;
    }
    case 'panic-toggle':
      await togglePanic();
      break;
    case 'desktop-toggle':
      try {
        await api.setPetVisible(!runtime.petVisible);
      } catch (error) {
        showToast('切换桌宠失败');
      }
      break;
    case 'desktop-switch':
      try {
        await api.setChatMode(runtime.chatMode === 'chibi' ? 'paper' : 'chibi');
      } catch (error) {
        showToast('切换形象失败');
      }
      break;
    case 'persona-slot':
      if (personaState) {
        personaState.selected = Number(el.dataset.slot) || 0;
        render();
      }
      break;
    case 'persona-restore':
      if (personaState) {
        personaState.slots[personaState.selected] = personaState.selected === 1
          ? defaults.penguinPersona : defaults.persona;
        render();
      }
      break;
    case 'persona-use-paper':
      if (personaState) {
        personaState.paper = personaState.selected;
        render();
      }
      break;
    case 'persona-use-chibi':
      if (personaState) {
        personaState.chibi = personaState.selected;
        render();
      }
      break;
    case 'save-persona':
      await savePersona();
      break;
    case 'bookmark-pick': {
      const slot = Number(el.dataset.slot) || 0;
      const index = replaceIndex;
      overlay = null;
      replaceIndex = -1;
      render();
      applyBookmark(slot, index);
      break;
    }
    default:
      break;
  }
}

function bindEvents() {
  const root = $('#overlay-root');
  const pageRoot = $('#page-root');

  document.addEventListener('click', (event) => {
    const el = event.target && event.target.closest ? event.target.closest('[data-action]') : null;
    if (!el) return;
    const action = el.dataset.action;
    if (action === 'noop') return;
    if (action === 'confirm-cancel' && event.target.closest('.confirm-panel')) return;
    onAction(action, el, event).catch((error) => {
      console.error('[renderer] action failed', action, error);
    });
  });

  document.addEventListener('input', (event) => {
    const target = event.target;
    if (!target) return;
    if (target.id === 'pet_chat_input') {
      draft = target.value;
      return;
    }
    if (target.id === 'me-nickname') { meDraft.nickname = target.value; return; }
    if (target.id === 'me-school') { meDraft.school = target.value; return; }
    if (target.id === 'me-birthday') { meDraft.birthday = target.value; return; }
    if (target.id === 'persona-text' && personaState) {
      personaState.slots[personaState.selected] = target.value;
      const count = $('#persona-count');
      if (count) count.textContent = target.value.length + ' 字';
      return;
    }
    const field = target.dataset && target.dataset.settings;
    if (field && settingsState) {
      settingsState[field] = target.value;
    }
  });

  document.addEventListener('keydown', (event) => {
    const target = event.target;
    if (!target) return;
    if (target.id === 'pet_chat_input') {
      if (event.key === 'Enter' && !event.isComposing) {
        event.preventDefault();
        sendMessage(draft || target.value || '');
      } else if (event.key === 'Escape') {
        event.preventDefault();
        cancelEdit();
      }
    }
  });

  const splash = $('#splash');
  if (splash) {
    splash.addEventListener('click', () => {
      if (!splashReady || !splashOn) return;
      splashOn = false;
      renderSplash();
    });
  }

  // Horizontal swipe on the paper page mirrors the HarmonyOS PanGesture.
  pageRoot.addEventListener('pointerdown', (event) => {
    if (page !== 'paper') return;
    if (event.button !== undefined && event.button !== 0) return;
    const target = event.target;
    if (target && target.closest && target.closest('input, textarea, button')) return;
    swipeStart = { x: event.clientX, y: event.clientY };
  });
  pageRoot.addEventListener('pointerup', (event) => {
    if (!swipeStart || page !== 'paper') { swipeStart = null; return; }
    const dx = event.clientX - swipeStart.x;
    const dy = event.clientY - swipeStart.y;
    swipeStart = null;
    if (Math.abs(dx) < 42 || Math.abs(dy) > 80) return;
    if (dx > 42) goOlder();
    else goNewer();
  });
  pageRoot.addEventListener('pointercancel', () => { swipeStart = null; });

  window.addEventListener('resize', () => {
    if (!snapshot) return;
    // Keep the input value/caret while re-flowing the page.
    render();
  });
}

async function boot() {
  bindEvents();
  startMotion();
  try {
    const data = await api.bootstrap();
    snapshot = data.snapshot;
    runtime = data.runtime || runtime;
    providers = data.providers || [];
    story = data.story || [];
    defaults = data.defaults || defaults;
    page = runtime.chatMode === 'chibi' ? 'chibi' : 'paper';
    greet();
  } catch (error) {
    snapshot = {
      config: { nameUser: '你', nameChar: '高松灯', panicOn: false, apiKey: '' },
      messages: [], memories: [], msgTotal: 0, memTotal: 0, rounds: [], bookmarks: [], personas: [],
      personaPaper: 0, personaChibi: 0, storyStage: 0, meInfo: {}, lastChoices: []
    };
    ui.reply = '第一次见。最上面那一格是我给你留的位置，点一下就能说话。';
    ui.choices = presetChoices();
    ui.expr = '冷淡';
  }
  switchBgmForPage();
  startSplashTimers();
  render();
  api.onState(handleState);
  api.onRuntime(handleRuntime);
  api.onChatEvent(handleChatEvent);
  api.onEditChat(handleEditChat);
}

function startSplashTimers() {
  if (splashTimer) clearTimeout(splashTimer);
  splashTimer = setTimeout(() => {
    splashReady = true;
    renderSplash();
  }, 2400);
}

document.addEventListener('DOMContentLoaded', () => {
  boot().catch((error) => {
    console.error('[renderer] boot failed', error);
  });
});
