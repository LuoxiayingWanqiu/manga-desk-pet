# -*- coding: utf-8 -*-
"""量头身比：估计「发顶→下巴」的头高，与总高求比值。

做法：
  1. 用 alpha 通道（抠完的图）当前景；没有 alpha 就用四边中位色当背景；
  2. 行宽曲线找主发团顶部（忽略呆毛那几像素）；
  3. 肤色掩码找最大的脸，脸的下沿 = 下巴；
  4. ratio = 总高 / 头高。
"""
from collections import deque

from PIL import Image

TARGET = 1.89
TOL = 0.10
LEG_TARGET = 0.086      # 裙摆下沿→脚底，占全身高（大肥鱼原图实测 8.6%）
LEG_TOL = 0.05
ASPECT_TARGET = 1.27    # 总高 / 最宽处（大肥鱼原图实测 1.27，比一般 chibi 更胖）


def widen_to_aspect(im, target=ASPECT_TARGET, limit=1.28):
    """横向拉宽到目标宽高比（总高 / 最宽处）。

    救「模型画瘦了」最省事的办法：只动宽度，高度和头身比不变。
    limit 是放大上限，避免把脸拉成饼。
    """
    rgb, fg, w, h, top, bot = _mask(im)
    total = bot - top + 1
    maxw = 1
    for y in range(h):
        xs = [x for x in range(w) if fg[y * w + x]]
        if xs:
            maxw = max(maxw, xs[-1] - xs[0] + 1)
    if not maxw or not total:
        return im
    cur = total / maxw
    if cur <= target:                    # 已经够胖（甚至更胖）就不动
        return im
    k = min(limit, cur / target)
    nw = int(round(w * k))
    out = im.resize((nw, h), Image.LANCZOS)
    return out



def _fg_alpha(im):
    a = im.getchannel("A")
    return a, a.getbbox()


def _fg_bg(im):
    rgb = im.convert("RGB")
    w, h = rgb.size
    px = rgb.load()
    pts = [px[x, 0] for x in range(0, w, max(1, w // 32))]
    pts += [px[x, h - 1] for x in range(0, w, max(1, w // 32))]
    pts.sort(key=lambda c: c[0] + c[1] + c[2])
    bg = pts[len(pts) // 2]
    m = bytearray(w * h)
    for y in range(h):
        o = y * w
        for x in range(w):
            r, g, b = px[x, y]
            if abs(r - bg[0]) + abs(g - bg[1]) + abs(b - bg[2]) > 60:
                m[o + x] = 1
    return rgb, m


def _skin(im):
    rgb = im.convert("RGB")
    w, h = rgb.size
    px = rgb.load()
    m = bytearray(w * h)
    for y in range(h):
        o = y * w
        for x in range(w):
            r, g, b = px[x, y]
            mx, mn = max(r, g, b), min(r, g, b)
            if mx == 0:
                continue
            sat = (mx - mn) / mx
            if r > 150 and r >= g >= b and (r - b) > 18 and 0.10 < sat < 0.62 and g > 110:
                m[o + x] = 1
    return m


def _largest(m, w, h, y0, y1):
    seen = bytearray(w * h)
    best = None
    for y in range(y0, y1):
        for x in range(w):
            i = y * w + x
            if not m[i] or seen[i]:
                continue
            q = deque([i])
            seen[i] = 1
            xs, ys = [], []
            while q:
                j = q.popleft()
                jy, jx = divmod(j, w)
                xs.append(jx)
                ys.append(jy)
                for dj in (-1, 1, -w, w):
                    k = j + dj
                    if 0 <= k < w * h and m[k] and not seen[k]:
                        seen[k] = 1
                        q.append(k)
            if best is None or len(xs) > best[0]:
                best = (len(xs), min(xs), min(ys), max(xs), max(ys))
    return best


def _mask(im):
    """返回 (rgb, fg 掩码, w, h, top, bottom)。有真 alpha 用 alpha，否则按四边底色抠。"""
    im = im.convert("RGBA")
    w, h = im.size
    alpha = im.getchannel("A")
    bb = alpha.getbbox()
    amin = alpha.getextrema()[0]
    use_alpha = amin < 250 and bb is not None and bb[2] - bb[0] > 10
    if use_alpha:
        fg = bytearray(1 if v > 40 else 0 for v in alpha.tobytes())
        t, b = bb[1], bb[3] - 1
        rgb = im.convert("RGB")
    else:
        rgb, fg = _fg_bg(im)
        t, b = 0, h - 1
        for y in range(h):
            if 1 in fg[y * w:(y + 1) * w]:
                t = y
                break
        for y in range(h - 1, -1, -1):
            if 1 in fg[y * w:(y + 1) * w]:
                b = y
                break
    return rgb, fg, w, h, t, b


def hem_of(im):
    """裙摆下沿所在行：只在下半身里找最宽的一段（避免被头发宽度带偏）。"""
    rgb, fg, w, h, t, b = _mask(im)
    y0 = t + int((b - t) * 0.45)
    widths = [sum(fg[y * w:(y + 1) * w]) for y in range(y0, b + 1)]
    peak = max(widths) or 1
    hem = y0
    for i, v in enumerate(widths):
        if v >= peak * 0.55:
            hem = y0 + i
    return hem


def squash_legs(im, target=LEG_TARGET):
    """把裙摆以下的部分纵向压短，使「腿/全身高」≈ target。纯形变，不重画。"""
    im = im.convert("RGBA")
    w, h = im.size
    hem = hem_of(im)
    if hem >= h - 4:
        return im
    newleg = max(6, int(round((hem + 1) * target / (1.0 - target))))
    legs = im.crop((0, hem + 1, w, h)).resize((w, newleg), Image.LANCZOS)
    out = Image.new("RGBA", (w, hem + 1 + newleg), (0, 0, 0, 0))
    out.paste(im.crop((0, 0, w, hem + 1)), (0, 0))
    out.paste(legs, (0, hem + 1))
    return out


def layout_fix(im, target=LEG_TARGET):
    """腿压短、躯干等量拉长：总高与头身比不变，只把「腿长」改成模板值。

    大肥鱼原图腿长只占全身 8.6%，而模型爱画 20%+；这一步是确定性修正，
    纯纵向重采样，不重画、不改色。
    """
    im = im.convert("RGBA")
    m = measure(im)
    if not m.get("ratio"):
        return im
    rgb, fg, w, h, t, b = _mask(im)
    chin = t + m["head"] - 1
    hem = hem_of(im)
    total = b - t + 1
    legs_old, legs_new = b - hem, int(round(total * target))
    torso_old = hem - chin
    torso_new = torso_old + (legs_old - legs_new)
    if legs_new < 4 or torso_new < 10 or abs(legs_old - legs_new) < 3:
        return im
    out = Image.new("RGBA", (w, total), (0, 0, 0, 0))
    y = 0
    head = im.crop((0, t, w, chin + 1))
    out.paste(head, (0, y))
    y += head.height
    torso = im.crop((0, chin + 1, w, hem + 1)).resize((w, torso_new), Image.LANCZOS)
    out.paste(torso, (0, y))
    y += torso_new
    legs = im.crop((0, hem + 1, w, b + 1)).resize((w, legs_new), Image.LANCZOS)
    out.paste(legs, (0, y))
    box = out.getbbox()
    return out.crop(box) if box else out


def measure(im):
    """返回 dict(ratio, head, total, ok, note)。"""
    rgb, fg, w, h, t, b = _mask(im)

    widths = [sum(fg[y * w:(y + 1) * w]) for y in range(t, b + 1)]
    peak = max(widths) or 1

    # 裙摆下沿：从脚底往上，第一处行宽重新变宽到 peak 的 45% 以上
    hem = None
    for i in range(len(widths) - 1, -1, -1):
        if widths[i] >= peak * 0.45:
            hem = t + i
            break
    top_main = t
    for i, v in enumerate(widths):
        if v >= peak * 0.35:
            top_main = t + i
            break

    total = b - top_main + 1
    sk = _skin(rgb)
    blob = _largest(sk, w, h, t, min(b, t + int(total * 0.85)))
    if not blob:
        return {"ratio": None, "ok": False, "note": "没找到脸，无法量比例"}
    _, fx0, fy0, fx1, fy1 = blob
    chin = fy1
    head = chin - top_main + 1
    if head <= 5:
        return {"ratio": None, "ok": False, "note": "头高异常"}
    ratio = total / head
    leg = (b - hem) / total if hem is not None else None
    leg_ok = leg is not None and abs(leg - LEG_TARGET) <= LEG_TOL
    return {"ratio": round(ratio, 2), "head": head, "total": total,
            "leg": None if leg is None else round(leg, 3), "leg_ok": leg_ok,
            "ok": abs(ratio - TARGET) <= TOL and leg_ok,
            "note": "头 %.0f / 总高 %.0f / 腿 %.0f%%" % (
                head, total, (leg or 0) * 100)}


def shorten_body(im, target=ASPECT_TARGET, limit=0.45):
    """把「下巴以下」压短，让总高/最宽处 接近 target。头不动，不改宽度。

    和 widen_to_aspect 的区别：那个是把人拉胖，这个是把人截矮——
    大肥鱼/企鹅立牌的「宽」来自矮，不来自胖。
    """
    rgb, fg, w, h, top, bot = _mask(im)
    total = bot - top + 1
    maxw = 1
    for y in range(h):
        xs = [x for x in range(w) if fg[y * w + x]]
        if xs:
            maxw = max(maxw, xs[-1] - xs[0] + 1)
    if not maxw:
        return im
    cur = total / maxw
    if cur <= target:
        return im
    need = int(round(target * maxw))          # 目标总高
    delta = total - need
    m = measure(im)
    chin = top + (m.get('head') or 0)
    body_h = bot - chin + 1
    if body_h <= 8 or delta <= 0:
        return im
    k = max(1 - limit, (body_h - delta) / body_h)
    new_body = max(8, int(round(body_h * k)))
    body = im.crop((0, chin, w, bot + 1))
    body = body.resize((w, new_body), Image.LANCZOS)
    out = Image.new('RGBA', (w, chin + new_body + (h - bot - 1)), (0, 0, 0, 0))
    out.alpha_composite(im.crop((0, 0, w, chin)), (0, 0))
    out.alpha_composite(body, (0, chin))
    if h - bot - 1 > 0:
        out.alpha_composite(im.crop((0, bot + 1, w, h)), (0, chin + new_body))
    return out
