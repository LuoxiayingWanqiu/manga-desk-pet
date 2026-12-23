'use strict';

// ---------------------------------------------------------------------------
// Local dialogue and inner-thought lines (ported from Harmony service/Lines.ets)
// ---------------------------------------------------------------------------
const EMOTION_WORDS = {
  shy: ['害羞', '脸红', '别说了', '讨厌啦', '才不是'],
  smile: ['哈哈', '好呀', '当然', '笑', '嘿', '太好了'],
  sleepy: ['困', '睡', '晚安', '半夜', '熬夜'],
  sad: ['抱歉', '唉', '难过', '对不起', '哭'],
  surprised: ['欸', '诶', '真的吗', '居然', '什么'],
  think: ['我想想', '也许', '或许', '让我想']
};
const EMOTION_ORDER = ['shy', 'smile', 'sleepy', 'sad', 'surprised', 'think'];

const LOCAL_GREET = ['你来啦。', '今天想聊点什么？', '我刚翻了一页。'];
const LOCAL_TIRED = ['先坐下吧，别站着硬撑。', '累了就靠一会儿，我不吵你。', '把最烦的那件说出来，我听着。'];
const LOCAL_HAPPY = ['听着不错。', '那就好，我替你高兴。', '嗯，今天可以。赞成。'];
const LOCAL_SILENT = ['……', '我在。', '不说也行。'];
const LOCAL_DEFAULT = ['嗯，然后呢？', '我记着了。', '这个我懂。', '你先说，我不急。'];

const INNER_LINES = {
  tired: ['（他今天声音有点低。……我没问出口。）', '（说“别硬撑”的时候，其实是我自己想听人这么说。）'],
  happy: ['（他笑了一下。我看见了，但没敢跟着笑。）', '（这种时候，我总不知道该接什么话。）'],
  silent: ['（……安静一会儿也好。我先不要说话。）', '（他大概在忙。我就站在这儿。）'],
  think: ['（刚才那句是不是说得太直了。）', '（要不要补一句？算了，补了更奇怪。）'],
  sad: ['（他好像不太高兴。是我说的哪句吗。）', '（想道歉，又不知道在为什么道歉。）'],
  shy: ['（别看我这么久……我不知道该摆什么表情。）'],
  sleepy: ['（困。但他还在说话，再撑一会儿。）'],
  surprised: ['（欸，他居然记得这件事。）', '（我以为没人会注意到的。）'],
  smile: ['（今天说得比平时多。奇怪，不觉得累。）', '（下次他再来，我要不要先开口。）'],
  neutral: ['（刚才那句话，他听懂了吗。）', '（……我又把话咽回去了。）']
};
const REMEMBER_MARKS = ['我叫', '我是', '我在', '我住', '我喜欢', '我讨厌', '明天', '记得', '生日'];

function pick(lines) {
  if (!lines || lines.length === 0) return '……';
  return lines[Math.floor(Math.random() * lines.length)];
}

function localReply(userText) {
  const text = userText ?? '';
  if (text.indexOf('累') >= 0 || text.indexOf('烦') >= 0 || text.indexOf('崩') >= 0 ||
      text.indexOf('难受') >= 0 || text.indexOf('加班') >= 0 || text.indexOf('考试') >= 0 ||
      text.indexOf('赶') >= 0) return pick(LOCAL_TIRED);
  if (text.indexOf('好耶') >= 0 || text.indexOf('成了') >= 0 || text.indexOf('通过') >= 0 ||
      text.indexOf('开心') >= 0 || text.indexOf('顺利') >= 0) return pick(LOCAL_HAPPY);
  if (text.trim().length <= 2) return pick(LOCAL_SILENT);
  if (text.indexOf('你好') >= 0 || text.indexOf('在吗') >= 0 || text.indexOf('在不在') >= 0 ||
      text.toLowerCase().indexOf('hi') >= 0) return pick(LOCAL_GREET);
  return pick(LOCAL_DEFAULT);
}

function guessEmotion(text) {
  for (const key of EMOTION_ORDER) {
    for (const word of EMOTION_WORDS[key]) {
      if (text.indexOf(word) >= 0) return key;
    }
  }
  if (text.endsWith('？') || text.endsWith('?')) return 'surprised';
  return 'smile';
}

function innerThought(emotion) {
  return pick(INNER_LINES[emotion] || INNER_LINES.neutral);
}

function shouldRemember(text) {
  if (text.length < 4 || text.length > 60) return false;
  return REMEMBER_MARKS.some((mark) => text.indexOf(mark) >= 0);
}

// ---------------------------------------------------------------------------
// Emotion / title / inner / penguin tag parsing (ported from Emotions.ets)
// ---------------------------------------------------------------------------
const EMOTION_LABELS = ['开心', '害羞', '喜欢', '可爱', '呼喊', '严肃', '冷淡', '沉思'];
const TAG_PATTERN = /【表情[:：]\s*([^】]*)】/;
const TAG_PATTERN_ALT = /\[表情[:：]\s*([^\]]*)\]/;
const INNER_PATTERN = /【内心[:：]\s*([^】]*)】/;
const INNER_PATTERN_ALT = /\[内心[:：]\s*([^\]]*)\]/;
const TITLE_PATTERN = /【标题[:：]\s*([^】]*)】/;
const TITLE_PATTERN_ALT = /\[标题[:：]\s*([^\]]*)\]/;
const PENGUIN_PATTERN = /【企鹅[:：]\s*([^】]*)】/;
const PENGUIN_PATTERN_ALT = /\[企鹅[:：]\s*([^\]]*)\]/;

function normalizeLabel(raw) {
  const value = (raw || '').trim();
  return EMOTION_LABELS.includes(value) ? value : '';
}

function splitPattern(text, pattern, alt) {
  const source = text ?? '';
  let label = '';
  let rest = source;
  const first = pattern.exec(source);
  if (first !== null && first.length > 1) {
    label = first[1].trim();
    rest = source.replace(pattern, '');
  } else {
    const second = alt.exec(source);
    if (second !== null && second.length > 1) {
      label = second[1].trim();
      rest = source.replace(alt, '');
    }
  }
  return { text: rest.trim(), label };
}

function splitTitle(text) {
  const p = splitPattern(text, TITLE_PATTERN, TITLE_PATTERN_ALT);
  let title = p.label.replace(/[《》「」“”"']/g, '');
  if (title.length > 16) title = title.substring(0, 16);
  return { text: p.text, title };
}

function splitInner(text) {
  return splitPattern(text, INNER_PATTERN, INNER_PATTERN_ALT);
}

function splitEmotion(text) {
  const p = splitPattern(text, TAG_PATTERN, TAG_PATTERN_ALT);
  return { text: p.text, emotion: normalizeLabel(p.label) };
}

function splitPenguin(text) {
  return splitPattern(text, PENGUIN_PATTERN, PENGUIN_PATTERN_ALT);
}

function emotionImage(label) {
  if (label === '开心') return 'happy.png';
  if (label === '害羞') return 'shy.png';
  if (label === '喜欢') return 'like.png';
  if (label === '可爱') return 'cute.png';
  if (label === '呼喊') return 'shout.png';
  if (label === '严肃') return 'serious.png';
  if (label === '沉思') return 'think.png';
  return 'cold.png';
}

function labelFromKey(key) {
  if (key === 'shy') return '害羞';
  if (key === 'smile') return '开心';
  if (key === 'surprised') return '呼喊';
  if (key === 'sleepy') return '沉思';
  if (key === 'sad') return '冷淡';
  if (key === 'think') return '沉思';
  return '冷淡';
}

function resolveEmotion(text, label) {
  const direct = normalizeLabel(label);
  if (direct.length > 0) return direct;
  return labelFromKey(guessEmotion(text));
}

function innerKeyOf(label) {
  if (label === '害羞') return 'shy';
  if (label === '开心' || label === '喜欢' || label === '可爱') return 'smile';
  if (label === '呼喊') return 'surprised';
  if (label === '严肃' || label === '沉思') return 'think';
  return 'neutral';
}

function emotionInstruction() {
  return '每次回复的最后另起一行，写一个表情标签，格式是「【表情：X】」，' +
    'X 只能从 开心、害羞、喜欢、可爱、呼喊、严肃、冷淡、沉思 里选一个。' +
    '标签之外不要解释它。';
}

const PENGUIN_LABELS = ['开心', '喜欢', '可爱', '呼喊', '冷淡', '伤心'];

function penguinKeyOfValue(raw) {
  const value = (raw || '').trim();
  if (value === '开心' || value === 'happy') return 'happy';
  if (value === '喜欢' || value === 'like') return 'like';
  if (value === '可爱' || value === 'cute') return 'cute';
  if (value === '呼喊' || value === 'shout') return 'shout';
  if (value === '伤心' || value === 'sad') return 'sad';
  if (value === '冷淡' || value === 'cold') return 'cold';
  return '';
}

function resolvePenguin(text, label) {
  const direct = penguinKeyOfValue(label);
  if (direct.length > 0) return direct;
  const content = text ?? '';
  if (content.indexOf('哭') >= 0 || content.indexOf('难过') >= 0 ||
      content.indexOf('伤心') >= 0 || content.indexOf('眼泪') >= 0) return 'sad';
  if (content.indexOf('笑') >= 0 || content.indexOf('哈哈') >= 0 ||
      content.indexOf('开心') >= 0 || content.indexOf('高兴') >= 0) return 'happy';
  if (content.indexOf('喜欢') >= 0 || content.indexOf('爱') >= 0) return 'like';
  if (content.indexOf('可爱') >= 0) return 'cute';
  if (content.indexOf('啊') >= 0 || content.indexOf('！') >= 0 ||
      content.indexOf('喊') >= 0 || content.indexOf('惊') >= 0) return 'shout';
  return 'cold';
}

function penguinLabelFromKey(key) {
  if (key === 'happy') return '开心';
  if (key === 'like') return '喜欢';
  if (key === 'cute') return '可爱';
  if (key === 'shout') return '呼喊';
  if (key === 'sad') return '伤心';
  return '冷淡';
}

function penguinInstruction() {
  return '再另起一行，写一个企鹅表情标签，格式是「【企鹅：X】」，' +
    'X 只能从 开心、喜欢、可爱、呼喊、冷淡、伤心 里选一个，' +
    '它决定桌面小人显示哪张企鹅图；标签之外不要解释它。';
}

// ---------------------------------------------------------------------------
// Choice parsing (ported from Choices.ets)
// ---------------------------------------------------------------------------
const OPT_ALL = /选项\s*([1一2二3三])\s*】?\s*[:：、.．]?\s*([^】\n]*)/g;
const NUM_RE = /^[>\-*\s]*([1-3一二三])\s*[.、．)）]\s*([^】]+?)\s*】?$/;

function cleanChoice(raw) {
  let value = raw.replace(/[*_`#]/g, '').trim();
  value = value.replace(/^[“”"'「」『』]+/, '');
  value = value.replace(/[“”"'「」『』]+$/, '');
  return value.trim();
}

function slotOf(label) {
  if (label === '1' || label === '一') return 0;
  if (label === '2' || label === '二') return 1;
  return 2;
}

function splitChoices(raw) {
  const source = raw ?? '';
  const found = ['', '', ''];
  let firstIndex = -1;
  OPT_ALL.lastIndex = 0;
  let match = OPT_ALL.exec(source);
  while (match !== null) {
    if (firstIndex < 0) firstIndex = match.index;
    const slot = slotOf(match[1]);
    const value = cleanChoice(match[2]);
    if (value.length > 0 && found[slot].length === 0) found[slot] = value;
    match = OPT_ALL.exec(source);
  }

  let body = firstIndex >= 0 ? source.substring(0, firstIndex) : source;
  body = body.replace(/\*+\s*$/, '');
  body = body.replace(/[【\s]+$/, '');

  if (found[0].length === 0 && found[1].length === 0 && found[2].length === 0) {
    const lines = body.split(/\r?\n/);
    const consumed = [];
    for (let i = lines.length - 1; i >= 0 && i >= lines.length - 3; i--) {
      const line = lines[i].replace(/[*_`#]/g, '').trim();
      const num = NUM_RE.exec(line);
      if (num !== null && num.length > 2) {
        const slot = slotOf(num[1]);
        const value = cleanChoice(num[2]);
        if (value.length > 0 && found[slot].length === 0) {
          found[slot] = value;
          consumed.push(i);
        }
      }
    }
    if (consumed.length > 0) {
      const remain = [];
      for (let i = 0; i < lines.length; i++) {
        if (consumed.indexOf(i) < 0) remain.push(lines[i]);
      }
      body = remain.join('\n');
    }
  }
  return { text: body.trim(), choices: found };
}

function flattenChoices(list) {
  return list.filter((item) => item.length > 0);
}

// ---------------------------------------------------------------------------
// Story (ported from Story.ets)
// ---------------------------------------------------------------------------
const { STORY_STAGES } = require('./generated');

function nextStageIndex(current, chapter, text) {
  const safeCurrent = current < 0 ? 0 : current;
  const next = safeCurrent + 1;
  if (next >= STORY_STAGES.length) return safeCurrent;
  const stage = STORY_STAGES[next];
  if (chapter < stage.needChapter) return safeCurrent;
  let matched = stage.keywords.length === 0;
  const content = text.toLowerCase();
  for (const keyword of stage.keywords) {
    if (content.indexOf(keyword.toLowerCase()) >= 0) {
      matched = true;
      break;
    }
  }
  if (matched || chapter >= stage.needChapter + 10) return next;
  return safeCurrent;
}

function storyInstruction(index) {
  const safe = index < 0 ? 0 : Math.min(index, STORY_STAGES.length - 1);
  const stage = STORY_STAGES[safe];
  let text = '你们的关系暗线现在停在第 ' + (safe + 1).toString() + ' 段「' + stage.title +
    '」，地点是「' + stage.location + '」。' + stage.tone;
  if (stage.cast.length > 0) {
    text += '\n这一段身边会出现的人：' + stage.cast +
      '。可以在对话里自然地提到他们、转述他们的话，但不要一次全部抛出来。';
  }
  if (safe + 1 < STORY_STAGES.length) {
    text += '\n你的「内心」和三个推荐选项要自然地暗示、诱导玩家继续往下走（' +
      STORY_STAGES[safe + 1].nudge + '），但不要说破、不要提「剧情」「下一段」这些词。';
  }
  return text;
}

// ---------------------------------------------------------------------------
// Prompt / body construction (ported from AiService.ets)
// ---------------------------------------------------------------------------
function completionsUrl(baseUrl) {
  let base = (baseUrl || '').trim();
  while (base.endsWith('/')) base = base.substring(0, base.length - 1);
  if (base.endsWith('/chat/completions')) return base;
  return base + '/chat/completions';
}

function buildPersonality(config, digest, story, personaText, profile) {
  const nameChar = (config.nameChar || '').trim() || '她';
  const nameUser = (config.nameUser || '').trim() || '你';
  let persona = (personaText || '').trim();
  if (persona.length === 0) persona = (config.persona || '').trim();
  if (persona.length === 0) persona = require('./generated').PET_PERSONA;
  let text = '你的名字是「' + nameChar + '」，你称呼对方为「' + nameUser + '」。\n' + persona;
  if (profile.length > 0) text += '\n' + profile;
  if (digest.length > 0) text += '\n你记得这些事：' + digest;
  if (story.length > 0) text += '\n' + story;
  text += '\n先另起一行写「【标题：…】」，用不超过 10 个字概括这一话的内容，' +
    '不要书名号，不要解释。\n' +
    '\n' + emotionInstruction() +
    '\n' + penguinInstruction() +
    '\n正文之后另起一行，写「【内心：…】」，用第一人称写出你没说出口的真实想法，不超过 25 个字，不要解释。\n' +
    '再另起三行，按顺序给出三句玩家可能说的话，格式严格为：\n' +
    '【选项1：…】最希望玩家说的、你听了会高兴的一句\n' +
    '【选项2：…】听了没太大感觉的一句\n' +
    '【选项3：…】你不喜欢、但玩家可能会说的一句\n' +
    '三句都用玩家口吻，每句不超过 18 个字，不要加引号，不要解释。\n' +
    '示例：\n' +
    '【标题：雨天的伞】\n' +
    '【表情：冷淡】\n' +
    '【企鹅：冷淡】\n' +
    '你今天来得比平时晚。雨声盖住了脚步声，我差点以为你不来了。\n' +
    '【内心：他今天好像有点不一样。】\n' +
    '【选项1：我在，慢慢说。】\n' +
    '【选项2：哦，这样啊。】\n' +
    '【选项3：随便你。】\n' +
    '注意：每一次回复都必须同时有一句说出口的正文、标题、表情、企鹅表情、内心和三行选项，缺一不可，不要省略。' +
    '正文就是她真正说出来的话，必须写成完整的一两句话，不许只写标签；' +
    '如果历史里出现只有标签、没有正文的旧回复，那是格式错误，不要模仿。';
  return text;
}

function buildHistory(turns) {
  const out = [];
  for (const turn of turns) {
    if (!turn.content || turn.content.trim().length === 0) continue;
    out.push({ role: turn.role, content: turn.content });
  }
  return out;
}

function buildBody(config, turns, digest, story, persona, profile) {
  const messages = [{ role: 'system', content: buildPersonality(config, digest, story, persona, profile) }];
  for (const item of buildHistory(turns)) messages.push(item);
  const temperature = Number.isFinite(config.temperature) && config.temperature > 0 ? config.temperature : 0.85;
  let maxTokens = Number.isFinite(config.maxTokens) && config.maxTokens > 0 ? config.maxTokens : 360;
  if (maxTokens < 360) maxTokens = 360;
  return { model: config.model, messages, temperature, max_tokens: maxTokens, stream: false };
}

function buildSuggestBody(config, turns) {
  const messages = [{
    role: 'system',
    content: '你是对话选项生成器。根据给出的对话，只输出三行，不要任何解释：\n' +
      '【选项1：…】对方说了会让你高兴的一句\n' +
      '【选项2：…】你听了没太大感觉的一句\n' +
      '【选项3：…】你不喜欢、但对方可能会说的一句\n' +
      '三句都用对方（玩家）的口吻，每句不超过 18 个字。'
  }];
  for (const item of buildHistory(turns)) messages.push(item);
  return { model: config.model, messages, temperature: 0.7, max_tokens: 160, stream: false };
}

module.exports = {
  localReply,
  guessEmotion,
  innerThought,
  shouldRemember,
  EMOTION_LABELS,
  PENGUIN_LABELS,
  splitTitle,
  splitInner,
  splitEmotion,
  splitPenguin,
  emotionImage,
  resolveEmotion,
  innerKeyOf,
  resolvePenguin,
  penguinLabelFromKey,
  splitChoices,
  flattenChoices,
  nextStageIndex,
  storyInstruction,
  completionsUrl,
  buildBody,
  buildSuggestBody,
  buildPersonality
};
