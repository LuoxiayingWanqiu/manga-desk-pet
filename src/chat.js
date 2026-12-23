'use strict';

const {
  localReply,
  resolveEmotion,
  innerThought,
  innerKeyOf,
  shouldRemember,
  splitChoices,
  splitTitle,
  splitInner,
  splitEmotion,
  splitPenguin,
  resolvePenguin,
  flattenChoices,
  nextStageIndex,
  storyInstruction
} = require('./core');
const { AiService } = require('./ai');

function presetChoices() {
  return ['你好。', '我可以坐在这里吗？', '你在等谁？'];
}

class ChatEngine {
  constructor(store, emit) {
    this.store = store;
    this.emit = emit || (() => {});
    this.queue = [];
    this.running = false;
    this.generation = 0;
  }

  send(text, mode) {
    const value = String(text || '').trim();
    if (value.length === 0) return false;
    this.queue.push({ text: value, mode: mode === 'chibi' ? 'chibi' : 'paper', generation: this.generation });
    this.emit('user', { text: value, mode: this.queue[this.queue.length - 1].mode });
    this.drain();
    return true;
  }

  // Called when the player wipes the whole conversation: drop queued work and
  // make the in-flight response a no-op, like requestSeq in Index.ets.
  invalidatePending() {
    this.generation += 1;
    this.queue = [];
  }

  async drain() {
    if (this.running) return;
    this.running = true;
    while (this.queue.length > 0) {
      const job = this.queue.shift();
      try {
        await this.run(job);
      } catch (error) {
        console.error('[chat] unexpected failure', error);
      }
    }
    this.running = false;
  }

  async run(job) {
    const store = this.store;
    const text = job.text;
    const mode = job.mode;
    const generation = job.generation;
    if (generation !== this.generation) return;

    store.addMessage('user', text, '');
    if (shouldRemember(text)) store.addMemory(text, 'auto');

    const chapter = store.getRounds().length;
    const oldStage = store.getStoryStage();
    const nextStage = nextStageIndex(oldStage, chapter, text);
    if (nextStage !== oldStage) store.setStoryStage(nextStage);
    const stageChanged = nextStage !== oldStage;
    this.emit('user-saved', { text, mode, stageChanged });

    let config = store.getConfig();
    if (String(config.apiKey || '').trim().length === 0) {
      const reply = localReply(text);
      const label = resolveEmotion(reply, '');
      const inner = innerThought(innerKeyOf(label));
      const result = this.commitReply(reply, label, reply, inner, '', '', false);
      this.emit('reply', { ...result, userText: text, mode, local: true, error: '' });
      return;
    }

    const turns = store.recentTurns(8);
    if (turns.length > 0) {
      const last = turns[turns.length - 1];
      if (last.role === 'user' && last.content === text) turns.pop();
    }
    turns.push({ role: 'user', content: text });

    const persona = store.personaFor(mode);
    const me = store.getMeInfo();
    const meBits = [];
    if (me.nickname) meBits.push('昵称「' + me.nickname + '」');
    if (me.school) meBits.push('学校「' + me.school + '」');
    if (me.birthday) meBits.push('生日「' + me.birthday + '」');
    const profile = meBits.length > 0
      ? '对方资料：' + meBits.join('，') + '。请自然记住，不要生硬复述。'
      : '';

    let answer;
    try {
      answer = await AiService.ask(config, turns, store.memoryDigest(6), storyInstruction(store.getStoryStage()), persona, profile);
    } catch (error) {
      if (generation !== this.generation) return;
      const message = error && error.message ? error.message : '网络错误';
      console.info('[chat] request failed: ' + message);
      const reply = '（连不上模型：' + message + '）';
      const inner = innerThought('neutral');
      store.addMessage('assistant', reply, '冷淡', inner, '', '');
      this.emit('reply', {
        reply, label: '冷淡', inner, title: '', raw: '', options: null, userText: text,
        penguin: store.getPenguin(), local: false, error: message, mode
      });
      return;
    }

    if (generation !== this.generation) return;

    const picked = splitChoices(answer);
    const titleParsed = splitTitle(picked.text);
    const innerParsed = splitInner(titleParsed.text);
    const parsed = splitEmotion(innerParsed.text);
    const penguinParsed = splitPenguin(parsed.text);
    let bodyText = penguinParsed.text;
    if (bodyText.length === 0) bodyText = this.recoverBody(answer);
    const label = resolveEmotion(bodyText, parsed.emotion);
    const penguinKey = resolvePenguin(bodyText, penguinParsed.penguin);
    let options = flattenChoices(picked.choices);
    if (options.length < 3) {
      try {
        const extra = await AiService.suggestChoices(config, turns);
        if (generation !== this.generation) return;
        const extraPicked = splitChoices(extra);
        const merged = [];
        for (let i = 0; i < 3; i++) {
          const value = picked.choices[i].length > 0 ? picked.choices[i] : extraPicked.choices[i];
          if (value.length > 0) merged.push(value);
        }
        if (merged.length > options.length) options = merged;
      } catch (error) {
        console.info('[chat] choice retry failed: ' + (error && error.message ? error.message : error));
      }
    }
    if (generation !== this.generation) return;

    // Harmony commits inside flipTo for paper mode; on the desktop the renderer
    // runs the page-flip and the typing animation itself, so store first.
    const result = this.commitReply(bodyText, label, answer, innerParsed.inner, penguinKey, titleParsed.title, true);
    const finalOptions = this.applyChoices(options);
    this.emit('reply', {
      ...result,
      options: finalOptions,
      userText: text,
      local: false,
      error: '',
      mode
    });
  }

  recoverBody(answer) {
    let rest = String(answer || '').replace(/【[^】]*】/g, '\n');
    rest = rest.replace(/\[[^\]]*\]/g, '\n');
    rest = rest.replace(/^[>*-]*\s*选项\s*[1一2三][^\n]*$/gm, '');
    return rest.replace(/\n{2,}/g, '\n').trim();
  }

  commitReply(text, label, raw, innerText, penguinKey, title, allowReaction) {
    const store = this.store;
    const fallback = innerThought(innerKeyOf(label));
    const inner = innerText.length > 0 ? innerText : fallback;
    if (penguinKey.length > 0) store.setPenguin(penguinKey);
    store.addMessage('assistant', text, label, inner, raw, title);
    const reaction = allowReaction && text.indexOf('你是') >= 0 && text.indexOf('凑企鹅') >= 0 ? 'chou' : '';
    return {
      reply: text,
      label,
      inner,
      title,
      raw,
      penguin: store.getPenguin(),
      reaction
    };
  }

  applyChoices(options) {
    const picks = [];
    for (let i = 0; i < 3; i++) {
      const value = i < options.length ? options[i] : '';
      if (typeof value === 'string' && value.trim().length > 0) picks.push(value.trim());
    }
    if (picks.length === 0) picks.push(...presetChoices());
    this.store.setLastChoices(picks);
    return picks;
  }
}

module.exports = { ChatEngine, presetChoices };
