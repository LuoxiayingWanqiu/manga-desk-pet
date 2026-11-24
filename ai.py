# -*- coding: utf-8 -*-
"""AI 接入：任何 OpenAI 兼容的 /chat/completions（SSE 流式）。

没填 Key 时走本地台词库，保证「没有 Key 也能看见她说话」。
"""
import json
import random
import threading
import urllib.error
import urllib.request

EMOTION_WORDS = {
    "shy": ["害羞", "脸红", "别说了", "讨厌啦", "才不是"],
    "smile": ["哈哈", "好呀", "当然", "笑", "嘿", "太好了"],
    "sleepy": ["困", "睡", "晚安", "半夜", "熬夜"],
    "sad": ["抱歉", "唉", "难过", "对不起", "哭"],
    "surprised": ["欸", "诶", "真的吗", "居然", "什么"],
    "think": ["我想想", "也许", "或许", "让我想"],
}

LOCAL_LINES = {
    "greet": ["你来啦。", "今天想聊点什么？", "我刚翻了一页。"],
    "tired": ["先坐下吧，别站着硬撑。", "累了就靠一会儿，我不吵你。",
              "把最烦的那件说出来，我听着。"],
    "happy": ["听着不错。", "那就好，我替你高兴。", "嗯，今天可以。赞成。"],
    "silent": ["……", "我在。", "不说也行。"],
    "default": ["嗯，然后呢？", "我记着了。", "这个我懂。", "你先说，我不急。"],
}

# 内心独白：她说完话之后，自己没说出口的那半句（本地生成，不花 API 钱）
INNER_LINES = {
    "tired": ["（他今天声音有点低。……我没问出口。）",
              "（说“别硬撑”的时候，其实是我自己想听人这么说。）"],
    "happy": ["（他笑了一下。我看见了，但没敢跟着笑。）",
              "（这种时候，我总不知道该接什么话。）"],
    "silent": ["（……安静一会儿也好。我先不要说话。）",
               "（他大概在忙。我就站在这儿。）"],
    "think": ["（刚才那句是不是说得太直了。）",
              "（要不要补一句？算了，补了更奇怪。）"],
    "sad": ["（他好像不太高兴。是我说的哪句吗。）",
            "（想道歉，又不知道在为什么道歉。）"],
    "shy": ["（别看我这么久……我不知道该摆什么表情。）"],
    "sleepy": ["（困。但他还在说话，再撑一会儿。）"],
    "surprised": ["（欸，他居然记得这件事。）", "（我以为没人会注意到的。）"],
    "smile": ["（今天说得比平时多。奇怪，不觉得累。）",
              "（下次他再来，我要不要先开口。）"],
    "neutral": ["（刚才那句话，他听懂了吗。）", "（……我又把话咽回去了。）"],
}


def inner_thought(user_text, reply, expr):
    """从这一轮对话里，抽她没说出口的那半句。"""
    pool = INNER_LINES.get(expr) or INNER_LINES["neutral"]
    return random.choice(pool)


def guess_emotion(text):
    for name, words in EMOTION_WORDS.items():
        if any(w in text for w in words):
            return name
    if text.endswith("？") or text.endswith("?"):
        return "surprised"
    return "smile"


def local_reply(user_text):
    t = user_text or ""
    if any(w in t for w in ("累", "烦", "崩", "难受", "加班", "考试", "赶")):
        pool = LOCAL_LINES["tired"]
    elif any(w in t for w in ("好耶", "成了", "通过", "开心", "顺利")):
        pool = LOCAL_LINES["happy"]
    elif len(t.strip()) <= 2:
        pool = LOCAL_LINES["silent"]
    elif any(w in t for w in ("你好", "在吗", "在不在", "hi", "hi")):
        pool = LOCAL_LINES["greet"]
    else:
        pool = LOCAL_LINES["default"]
    return random.choice(pool)


def build_messages(cfg, store, user_text):
    sys_prompt = cfg.get("persona", "")
    digest = store.memory_digest(6) if store else ""
    if digest:
        sys_prompt += "\n你记得这些事：" + digest
    msgs = [{"role": "system", "content": sys_prompt}]
    msgs += store.recent(8) if store else []
    msgs.append({"role": "user", "content": user_text})
    return msgs


class Chat:
    """一次流式请求。回调都在工作线程里触发，UI 侧自行切回主线程。"""

    def __init__(self, cfg):
        self.cfg = cfg
        self._stop = False

    def stop(self):
        self._stop = True

    def run(self, messages, on_delta, on_done, on_error):
        th = threading.Thread(target=self._run, args=(messages, on_delta, on_done, on_error),
                              daemon=True)
        th.start()
        return th

    def _run(self, messages, on_delta, on_done, on_error):
        key = (self.cfg.get("api_key") or "").strip()
        if not key:
            on_error("NO_KEY")
            return
        url = self.cfg.get("base_url", "").rstrip("/") + "/chat/completions"
        body = json.dumps({
            "model": self.cfg.get("model", ""),
            "messages": messages,
            "temperature": float(self.cfg.get("temperature", 0.85)),
            "max_tokens": int(self.cfg.get("max_tokens", 220)),
            "stream": True,
        }).encode("utf-8")
        req = urllib.request.Request(url, data=body, method="POST", headers={
            "Content-Type": "application/json",
            "Authorization": "Bearer " + key,
        })
        try:
            with urllib.request.urlopen(req, timeout=60) as resp:
                for raw in resp:
                    if self._stop:
                        break
                    line = raw.decode("utf-8", "ignore").strip()
                    if not line or not line.startswith("data:"):
                        continue
                    data = line[5:].strip()
                    if data == "[DONE]":
                        break
                    try:
                        obj = json.loads(data)
                        delta = obj["choices"][0].get("delta", {}).get("content") or ""
                    except Exception:
                        continue
                    if delta:
                        on_delta(delta)
        except urllib.error.HTTPError as e:
            on_error("HTTP %s %s" % (e.code, e.reason))
            return
        except Exception as e:
            on_error("NET %s" % e)
            return
        on_done()
