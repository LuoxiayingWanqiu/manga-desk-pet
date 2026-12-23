'use strict';

const { PET_PERSONA, PET_PENGUIN_PERSONA, STORY_STAGES } = require('./generated');

const PET_PROVIDERS = [
  { key: 'deepseek', label: 'DeepSeek', baseUrl: 'https://api.deepseek.com/v1', model: 'deepseek-chat' },
  { key: 'qwen', label: '通义千问', baseUrl: 'https://dashscope.aliyuncs.com/compatible-mode/v1', model: 'qwen-plus' },
  { key: 'kimi', label: 'Kimi', baseUrl: 'https://api.moonshot.cn/v1', model: 'moonshot-v1-8k' },
  { key: 'glm', label: '智谱 GLM', baseUrl: 'https://open.bigmodel.cn/api/paas/v4', model: 'glm-4-flash' },
  { key: 'openrouter', label: 'OpenRouter', baseUrl: 'https://openrouter.ai/api/v1', model: 'openai/gpt-4o-mini' },
  { key: 'ollama', label: '本地 Ollama', baseUrl: 'http://127.0.0.1:11434/v1', model: 'qwen2.5:7b' }
];

const BOOKMARK_SLOTS = 5;
const PERSONA_SLOTS = 5;
const MESSAGE_CAP = 120;
const MEMORY_CAP = 60;

function createDefaultConfig() {
  return {
    provider: 'deepseek',
    baseUrl: 'https://api.deepseek.com/v1',
    model: 'deepseek-chat',
    apiKey: '',
    temperature: 0.85,
    maxTokens: 360,
    persona: PET_PERSONA,
    nameUser: '你',
    nameChar: '高松灯',
    panicOn: false
  };
}

module.exports = {
  PET_PERSONA,
  PET_PENGUIN_PERSONA,
  STORY_STAGES,
  PET_PROVIDERS,
  BOOKMARK_SLOTS,
  PERSONA_SLOTS,
  MESSAGE_CAP,
  MEMORY_CAP,
  createDefaultConfig
};
