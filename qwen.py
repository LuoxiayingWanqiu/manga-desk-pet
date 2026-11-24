# -*- coding: utf-8 -*-
"""调用千问图像（Qwen-Image 3.0）生成 Q 版立绘，并抠成透明 PNG。

对外三个函数：
  load_key() / save_key(k)          读写 API Key（存 data/key.json）
  generate(img_path, ...)           -> [png bytes]，同时返回原始字节
  cutout(png_bytes)                 -> (RGBA 透明图, 抠掉的比例)
"""
import base64
import json
import os
import sys
import urllib.error
import urllib.request
from collections import deque

from PIL import Image, ImageFilter

BASE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(BASE, "data")
KEY_FILE = os.path.join(DATA, "key.json")
TEMPLATE = os.path.join(BASE, "template", "base.jpg")

API = "https://dashscope.aliyuncs.com/api/v1/services/aigc/multimodal-generation/generation"
MODEL = "qwen-image-3.0"

PROMPT = (
    "以第一张图为画风与比例模板：保留它的头身比（约 1.9 头身，头高约等于全身高的一半）、"
    "站姿、服装轮廓与配色、日系赛璐璐平涂画风与深色描边。"
    "把角色换成第二张图里的人物：保留 TA 的发型发色、眼睛颜色与形状、脸颊轮廓等全部身份特征。"
    "输出整只角色的正面全身像，居中，头部到脚完整入画，四周留白。"
    "背景必须是纯白色 #FFFFFF，不含任何阴影、地面或装饰。"
)

PROMPT_SOLO = (
    "参考输入图中的人物，画一张 Q 版全身像：约 1.9 头身，头高约为全身高的一半，"
    "大眼睛带高光，日系赛璐璐平涂 + 深色描边，保留发型、发色、瞳色、服装与配饰。"
    "正面站立，居中，头到脚完整入画。背景纯白 #FFFFFF，无阴影无地面。"
)

NEGATIVE = "写实, 照片, 3D, 手办, 黏土, 塑料感, 成人比例, 长腿, 超过两个头身, 半身, 裁切, 文字, 水印"


# ---------------------------------------------------------------- key
def load_key():
    """读 key：支持 {"api_key": "..."} 或整份文件只写一串 key。"""
    try:
        with open(KEY_FILE, encoding="utf-8-sig") as f:
            raw = f.read().strip()
    except Exception:
        return ""
    if not raw:
        return ""
    if raw.startswith("{"):
        try:
            d = json.loads(raw)
            return (d.get("api_key") or d.get("key") or "").strip()
        except Exception:
            return ""
    return raw.strip().strip('"').strip("'").strip()


def save_key(k):
    os.makedirs(DATA, exist_ok=True)
    with open(KEY_FILE, "w", encoding="utf-8") as f:
        json.dump({"api_key": (k or "").strip()}, f)


# ---------------------------------------------------------------- api
def _data_uri(path):
    ext = os.path.splitext(path)[1].lower().lstrip(".")
    mime = {"jpg": "jpeg", "jpeg": "jpeg", "png": "png", "webp": "webp"}.get(ext, "png")
    with open(path, "rb") as f:
        return "data:image/%s;base64,%s" % (mime, base64.b64encode(f.read()).decode())


def generate(img_path, key, model=MODEL, size="1024*1024", n=1, seed=None,
             use_template=True, timeout=300, prompt=None, style_ref=None):
    """返回 (png_bytes 列表, usage)。异常抛 RuntimeError，带服务端原文。

    qwen-image-3.0 走 DashScope 原生多模态端点：
      POST /api/v1/services/aigc/multimodal-generation/generation
      input.messages[0].content = [{"image": data uri}, ..., {"text": prompt}]
      返回 output.choices[0].message.content[].image 是一个 OSS 链接，需要再下回来。
    """
    if not key:
        raise RuntimeError("没有 API Key，先在窗口里填一次。")
    content = []
    ref = style_ref or TEMPLATE
    if use_template and ref and os.path.exists(ref):
        content.append({"image": _data_uri(ref)})
    content.append({"image": _data_uri(img_path)})
    content.append({"text": prompt or (PROMPT if use_template else PROMPT_SOLO)})

    params = {"size": size, "n": int(n), "prompt_extend": False,
              "watermark": False, "negative_prompt": NEGATIVE}
    if seed is not None:
        params["seed"] = int(seed)
    payload = {"model": model, "input": {"messages": [{"role": "user", "content": content}]},
               "parameters": params}

    req = urllib.request.Request(API, data=json.dumps(payload).encode(), method="POST")
    req.add_header("Content-Type", "application/json")
    req.add_header("Authorization", "Bearer " + key)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            j = json.loads(r.read().decode())
    except urllib.error.HTTPError as e:
        body = e.read().decode(errors="replace")
        raise RuntimeError("HTTP %s: %s" % (e.code, body[:600]))
    except Exception as e:
        raise RuntimeError("%s: %s" % (type(e).__name__, e))

    out = []
    for ch in ((j.get("output") or {}).get("choices") or []):
        for c in ((ch.get("message") or {}).get("content") or []):
            if c.get("image"):
                if c["image"].startswith("http"):
                    with urllib.request.urlopen(c["image"], timeout=120) as r:
                        out.append(r.read())
                else:
                    out.append(base64.b64decode(c["image"]))
    if not out:
        raise RuntimeError("服务端没返回图片：" + json.dumps(j, ensure_ascii=False)[:500])
    return out, (j.get("usage") or {})


# ---------------------------------------------------------------- 抠图
def _bg_color(px, w, h):
    pts = [px[x, 0] for x in range(0, w, max(1, w // 32))]
    pts += [px[x, h - 1] for x in range(0, w, max(1, w // 32))]
    pts += [px[0, y] for y in range(0, h, max(1, h // 32))]
    pts += [px[w - 1, y] for y in range(0, h, max(1, h // 32))]
    pts.sort(key=lambda c: c[0] + c[1] + c[2])
    return pts[len(pts) // 2]


def cutout(png_bytes, tol=40):
    """从四边泛洪抠掉背景（支持渐变/多色背景），返回 (RGBA, 被抠掉的像素比例)。"""
    import io
    im = Image.open(io.BytesIO(png_bytes)).convert("RGB")
    w, h = im.size
    px = im.load()

    # 边框上采一圈样本色，量化后当「背景色集合」
    samples = []
    step = max(1, min(w, h) // 64)
    for x in range(0, w, step):
        samples += [px[x, 0], px[x, h - 1]]
    for y in range(0, h, step):
        samples += [px[0, y], px[w - 1, y]]
    keys = {}
    for c in samples:
        q = (c[0] // 12, c[1] // 12, c[2] // 12)
        keys.setdefault(q, c)
    bgset = list(keys.values())

    def is_bg(c):
        for b in bgset:
            if abs(c[0] - b[0]) + abs(c[1] - b[1]) + abs(c[2] - b[2]) <= tol:
                return True
        return False

    seen = bytearray(w * h)
    q = deque()
    for x in range(w):
        for y in (0, h - 1):
            if is_bg(px[x, y]) and not seen[y * w + x]:
                seen[y * w + x] = 1
                q.append((x, y))
    for y in range(h):
        for x in (0, w - 1):
            if is_bg(px[x, y]) and not seen[y * w + x]:
                seen[y * w + x] = 1
                q.append((x, y))
    while q:
        x, y = q.popleft()
        for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            nx, ny = x + dx, y + dy
            if 0 <= nx < w and 0 <= ny < h and not seen[ny * w + nx] and is_bg(px[nx, ny]):
                seen[ny * w + nx] = 1
                q.append((nx, ny))

    alpha = Image.frombytes("L", (w, h), bytes(0 if v else 255 for v in seen))
    # 边缘收缩 1px，去掉白边
    alpha = alpha.filter(ImageFilter.MinFilter(3))
    out = im.convert("RGBA")
    out.putalpha(alpha)
    cut_ratio = sum(seen) / float(w * h)
    return out, cut_ratio


def trim(im, pad=8):
    """裁掉四周空白，留 pad 边距。"""
    bb = im.getchannel("A").getbbox()
    if not bb:
        return im
    l, t, r, b = bb
    l, t = max(0, l - pad), max(0, t - pad)
    r, b = min(im.width, r + pad), min(im.height, b + pad)
    return im.crop((l, t, r, b))
