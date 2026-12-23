'use strict';

const { completionsUrl, buildBody, buildSuggestBody } = require('./core');

const REQUEST_TIMEOUT_MS = 60000;

function friendlyError(error) {
  if (error && error.name === 'TimeoutError') return '请求超时';
  if (error && error.name === 'AbortError') return '请求超时';
  const parts = [];
  if (error && error.message) parts.push(error.message);
  const cause = error && error.cause;
  if (cause) {
    if (cause.code) parts.push(cause.code);
    if (cause.message && parts.indexOf(cause.message) < 0) parts.push(cause.message);
  }
  return parts.length > 0 ? parts.join(' · ') : '网络错误';
}

async function chatCompletion(config, body) {
  const apiKey = String(config.apiKey || '').trim();
  if (apiKey.length === 0) throw new Error('没有 API Key');
  const url = completionsUrl(config.baseUrl);
  let response;
  try {
    response = await fetch(url, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        'Accept': 'application/json',
        'Authorization': 'Bearer ' + apiKey
      },
      body: JSON.stringify(body),
      signal: AbortSignal.timeout(REQUEST_TIMEOUT_MS)
    });
  } catch (error) {
    throw new Error(friendlyError(error));
  }
  const text = await response.text();
  if (!response.ok) {
    let detail = text;
    try {
      const parsed = JSON.parse(text);
      const apiError = parsed && parsed.error;
      detail = apiError && (apiError.message || apiError.code) ? String(apiError.message || apiError.code) : text;
    } catch (error) {
      detail = text;
    }
    detail = String(detail || '').replace(/\s+/g, ' ').trim();
    if (detail.length > 160) detail = detail.substring(0, 160) + '…';
    throw new Error('HTTP ' + response.status + (detail ? ' · ' + detail : ''));
  }
  let parsed;
  try {
    parsed = JSON.parse(text);
  } catch (error) {
    throw new Error('模型返回的不是 JSON');
  }
  const choice = parsed && Array.isArray(parsed.choices) ? parsed.choices[0] : null;
  const message = choice && choice.message ? choice.message : null;
  const content = message && typeof message.content === 'string' ? message.content : '';
  if (content.trim().length === 0) throw new Error('模型没有返回内容');
  return content;
}

class AiService {
  static ask(config, turns, digest, story, persona, profile) {
    return chatCompletion(config, buildBody(config, turns, digest, story, persona, profile));
  }

  static suggestChoices(config, turns) {
    return chatCompletion(config, buildSuggestBody(config, turns));
  }
}

module.exports = { AiService };
