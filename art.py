# -*- coding: utf-8 -*-
"""MangaDesk 桌宠的绘制层：所有界面元素都由 Pillow 画出来，再交给 tkinter 显示。

入口：
    compose(**state)   -> 560x820 的整页漫画（纸面 + 斜切线 + 角色 + 气泡）
    render_chibi(...)  -> 小人态（透明背景，只截角色）
"""
import os

from PIL import Image, ImageDraw, ImageFilter, ImageFont

# ---------------------------------------------------------------- 主题常量
PAPER = (252, 249, 251)
PAPER_DOT = (236, 229, 236)
INK = (26, 22, 28)
INK_SOFT = (92, 84, 98)
GRAY = (146, 138, 152)
PINK = (247, 168, 200)
PINK_DEEP = (214, 30, 122)
SKIN = (253, 240, 235)
SKIN_SHADE = (240, 214, 208)
HAIR = (163, 157, 173)          # 灰紫短发
HAIR_DK = (137, 130, 149)
HAIR_HI = (192, 187, 200)
BLAZER = (204, 202, 209)        # 灰西装
BLAZER_DK = (183, 180, 190)
SHIRT = (251, 250, 252)
TIE = (74, 102, 72)             # 绿条纹领带
TIE_HI = (124, 150, 116)
SKIRT = (72, 96, 66)            # 绿百褶裙
SKIRT_DK = (58, 80, 54)
SOCK = (50, 47, 54)             # 深色及膝袜
SHOE = (110, 78, 60)            # 棕色乐福鞋
EYE = (124, 96, 152)
EYE_DK = (56, 42, 72)
WHITE = (255, 255, 255)

W, H = 560, 820                      # 纸窗尺寸（与方案一致）
A, B = 0.14, 0.36                    # 斜切线左右高度占比（面积正好 1:3）
TITLE_H = 54

FONT_DIR = "C:/Windows/Fonts"
_FONT_CACHE = {}


def font(size, bold=False):
    key = (size, bold)
    if key in _FONT_CACHE:
        return _FONT_CACHE[key]
    path = os.path.join(FONT_DIR, "msyhbd.ttc" if bold else "msyh.ttc")
    try:
        f = ImageFont.truetype(path, int(size))
    except Exception:
        f = ImageFont.load_default()
    _FONT_CACHE[key] = f
    return f


# ---------------------------------------------------------------- 基础图形
def diag_y(x, w=W, h=H):
    return h * (A + (B - A) * x / w)


def bubble(d, box, tail, fill=PINK, outline=INK, width=2, radius=16, tw=15):
    """圆角气泡 + 指向 tail 的三角尾巴（先画填充再描边，保证不被盖住）。"""
    x0, y0, x1, y1 = box
    tx, ty = tail
    if tx < x0:
        base = [(x0 + 3, max(y0 + radius, ty - tw)), (x0 + 3, min(y1 - radius, ty + tw))]
    elif tx > x1:
        base = [(x1 - 3, max(y0 + radius, ty - tw)), (x1 - 3, min(y1 - radius, ty + tw))]
    elif ty > y1:
        base = [(max(x0 + radius, tx - tw), y1 - 3), (min(x1 - radius, tx + tw), y1 - 3)]
    else:
        base = [(max(x0 + radius, tx - tw), y0 + 3), (min(x1 - radius, tx + tw), y0 + 3)]

    d.rounded_rectangle([x0, y0, x1, y1], radius=radius, fill=fill)
    d.polygon([base[0], (tx, ty), base[1]], fill=fill)
    d.rounded_rectangle([x0, y0, x1, y1], radius=radius, outline=outline, width=width)
    d.line([base[0], (tx, ty)], fill=outline, width=width)
    d.line([base[1], (tx, ty)], fill=outline, width=width)
    d.line([base[0], base[1]], fill=fill, width=width + 1)


def wrap(text, fnt, max_w):
    lines, cur = [], ""
    for ch in text:
        if ch == "\n":
            lines.append(cur)
            cur = ""
            continue
        if ch == " " and not cur:
            continue
        if fnt.getlength(cur + ch) <= max_w:
            cur += ch
        else:
            lines.append(cur)
            cur = ch
    if cur:
        lines.append(cur)
    return lines


# ---------------------------------------------------------------- 角色
def chibi(d, cx, foot, scale=1.0, expr="neutral", pose="stand",
          breath=0.0, blink=0.0, wave=0.0):
    """Q 版角色：灰紫短发 + 灰西装 + 绿领带 + 绿百褶裙 + 及膝袜。
    cx/foot = 脚底中点；scale=1 时约 180x340。"""
    s = scale * (1.0 + breath * 0.010)

    def X(x):
        return cx + x * s

    def Y(y):
        return foot + y * s

    def R(box, r, fill):
        d.rounded_rectangle([X(box[0]), Y(box[1]), X(box[2]), Y(box[3])],
                            radius=int(r * s), fill=fill)

    hcy = -208                  # 头心
    hrx, hry = 45, 49           # 脸

    # ---------------- 后发（bob：上圆 + 两侧垂到下巴、末端略外翻）
    d.ellipse([X(-56), Y(hcy - 58), X(56), Y(hcy + 44)], fill=HAIR)
    for sx in (-1, 1):
        d.polygon([(X(sx * 54), Y(hcy - 14)), (X(sx * 58), Y(hcy + 30)),
                   (X(sx * 46), Y(hcy + 54)), (X(sx * 30), Y(hcy + 50)),
                   (X(sx * 34), Y(hcy - 20))], fill=HAIR)
    for sx in (-1, 1):
        d.polygon([(X(sx * 50), Y(hcy + 6)), (X(sx * 44), Y(hcy + 40)),
                   (X(sx * 36), Y(hcy + 34)), (X(sx * 40), Y(hcy + 2))], fill=HAIR_DK)

    # ---------------- 腿 / 及膝袜 / 乐福鞋
    for lx in (-14, 14):
        R((lx - 7.5, -50, lx + 7.5, -30), 6, SKIN)
        R((lx - 8, -33, lx + 8, -7), 5, SOCK)
        R((lx - 9.5, -12, lx + 9.5, 0), 5, SHOE)
        d.line([X(lx - 9), Y(-1.5), X(lx + 9), Y(-1.5)], fill=(86, 60, 46),
               width=max(1, int(2 * s)))

    # ---------------- 百褶裙
    d.polygon([X(-26), Y(-102), X(26), Y(-102), X(43), Y(-50), X(-43), Y(-50)], fill=SKIRT)
    for i in (-2, -1, 0, 1, 2):
        d.line([X(i * 11), Y(-100), X(i * 17), Y(-52)], fill=SKIRT_DK, width=max(1, int(2 * s)))
    d.line([X(-42), Y(-52), X(42), Y(-52)], fill=SKIRT_DK, width=max(1, int(2 * s)))

    # ---------------- 西装外套
    d.polygon([X(-27), Y(-154), X(27), Y(-154), X(31), Y(-100), X(-31), Y(-100)], fill=BLAZER)
    # 衬衫领口（白色 V）
    d.polygon([X(-13), Y(-154), X(13), Y(-154), X(0), Y(-120)], fill=SHIRT)
    # 西装翻领
    d.polygon([X(-27), Y(-154), X(-6), Y(-148), X(-15), Y(-112), X(-30), Y(-116)], fill=BLAZER_DK)
    d.polygon([X(27), Y(-154), X(6), Y(-148), X(15), Y(-112), X(30), Y(-116)], fill=BLAZER_DK)
    # 领带：结 + 两条斜纹
    d.polygon([X(-5), Y(-146), X(5), Y(-146), X(7), Y(-138), X(-7), Y(-138)], fill=TIE)
    d.polygon([X(-4), Y(-138), X(4), Y(-138), X(3), Y(-108), X(0), Y(-104), X(-3), Y(-108)],
              fill=TIE)
    for i in range(3):
        yy = -136 + i * 9
        d.line([X(-3), Y(yy), X(3), Y(yy - 3)], fill=TIE_HI, width=max(1, int(1.6 * s)))

    # ---------------- 手臂（西装袖 + 手）
    if pose == "crossed" or wave <= 0:
        for sx in (-1, 1):
            d.polygon([(X(sx * 30), Y(-151)), (X(sx * 16), Y(-149)),
                       (X(sx * 2), Y(-110)), (X(sx * 16), Y(-102))], fill=BLAZER)
        d.ellipse([X(-9), Y(-112), X(1), Y(-102)], fill=SKIN)
        d.ellipse([X(-1), Y(-114), X(9), Y(-104)], fill=SKIN)
    else:
        for sx in (-1, 1):
            up = -14 if sx > 0 else 0
            R((sx * 33 - 8, -150 + up, sx * 33 + 8, -112 + up), 8, BLAZER)
            d.ellipse([X(sx * 33 - 6), Y(-114 + up), X(sx * 33 + 6), Y(-102 + up)], fill=SKIN)

    # ---------------- 脖子
    R((-7, hcy + 40, 7, hcy + 56), 5, SKIN_SHADE)

    # ---------------- 脸
    d.ellipse([X(-hrx), Y(hcy - hry), X(hrx), Y(hcy + hry)], fill=SKIN)

    # ---------------- 刘海（中分、两侧斜扫、额前碎发）
    top = [(-46, -8), (-42, -32), (-30, -47), (-12, -55), (8, -55), (26, -49),
           (38, -37), (46, -12)]
    fringe = [(45, -16), (35, -2), (26, -20), (14, -4), (3, -24), (-8, -6),
              (-20, -22), (-33, -4), (-42, -18)]
    d.polygon([(X(px), Y(hcy + py)) for px, py in top + fringe], fill=HAIR)
    # 中分线与发丝
    d.line([X(-1), Y(hcy - 52), X(-4), Y(hcy - 26)], fill=HAIR_DK, width=max(1, int(2 * s)))
    d.line([X(10), Y(hcy - 50), X(6), Y(hcy - 28)], fill=HAIR_DK, width=max(1, int(1.5 * s)))
    # 两缕侧发（贴着颊，略长）
    for sx in (-1, 1):
        d.polygon([(X(sx * 44), Y(hcy - 26)), (X(sx * 50), Y(hcy + 6)),
                   (X(sx * 42), Y(hcy + 46)), (X(sx * 32), Y(hcy + 40)),
                   (X(sx * 36), Y(hcy - 10))], fill=HAIR)

    # ---------------- 五官
    ey = hcy + 12
    ex = 19
    closed = blink > 0.5 or expr == "sleepy"
    for sx in (-1, 1):
        x = X(sx * ex)
        if closed:
            d.arc([x - 10 * s, Y(ey - 5), x + 10 * s, Y(ey + 9)], 195, 345,
                  fill=EYE_DK, width=max(2, int(2.6 * s)))
        else:
            ry = 12.5 if expr == "surprised" else 11
            d.ellipse([x - 9 * s, Y(ey - ry), x + 9 * s, Y(ey + ry)], fill=WHITE)
            d.ellipse([x - 8 * s, Y(ey - ry), x + 8 * s, Y(ey + ry)], fill=EYE)
            d.ellipse([x - 5 * s, Y(ey - ry + 2), x + 5 * s, Y(ey + ry - 1)], fill=EYE_DK)
            d.ellipse([x - 4.5 * s, Y(ey - 7), X(sx * ex) - 0.5 * s, Y(ey - 1)], fill=WHITE)
            d.ellipse([x + 2 * s, Y(ey + 3), x + 5 * s, Y(ey + 6)], fill=(244, 236, 250))
            # 上眼线
            d.arc([x - 10 * s, Y(ey - ry - 1), x + 10 * s, Y(ey + 6)], 195, 345,
                  fill=EYE_DK, width=max(2, int(2.6 * s)))
    # 眉
    for sx in (-1, 1):
        x = X(sx * ex)
        by = ey - 24
        if expr in ("sad", "think"):
            d.line([x - sx * 8 * s, Y(by + 4), x + sx * 6 * s, Y(by)], fill=HAIR_DK,
                   width=max(2, int(2.2 * s)))
        else:
            d.line([x - 7 * s, Y(by), x + 7 * s, Y(by + 2)], fill=HAIR_DK,
                   width=max(2, int(2.2 * s)))

    if expr in ("smile", "shy", "surprised", "neutral"):
        for sx in (-1, 1):
            d.ellipse([X(sx * 32 - 10), Y(ey + 15), X(sx * 32 + 10), Y(ey + 24)],
                      fill=(250, 190, 200))

    my = ey + 26
    if expr == "smile":
        d.arc([X(-8), Y(my - 6), X(8), Y(my + 7)], 15, 165, fill=(120, 84, 96),
              width=max(2, int(2.2 * s)))
    elif expr == "shy":
        d.arc([X(-6), Y(my - 5), X(6), Y(my + 4)], 25, 155, fill=(120, 84, 96),
              width=max(2, int(2.2 * s)))
    elif expr == "surprised":
        d.ellipse([X(-4.5), Y(my - 4), X(4.5), Y(my + 5)], fill=(120, 84, 96))
    elif expr == "sleepy":
        d.ellipse([X(-4.5), Y(my - 1), X(4.5), Y(my + 4)], fill=(120, 84, 96))
    elif expr == "sad":
        d.arc([X(-8), Y(my + 1), X(8), Y(my + 12)], 195, 345, fill=(120, 84, 96),
              width=max(2, int(2.2 * s)))
    elif expr == "think":
        d.line([X(-4), Y(my), X(4), Y(my + 2)], fill=(120, 84, 96), width=max(2, int(2.2 * s)))
    else:
        d.line([X(-5), Y(my), X(5), Y(my)], fill=(120, 84, 96), width=max(2, int(2.2 * s)))


SPRITE_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "sprites")
_SPRITE_CACHE = {}


def sprite(name, height=None):
    """载入立绘：sprites/<name>.png，按高度等比缩放并锐化一次后缓存。"""
    key = (name, height)
    if key in _SPRITE_CACHE:
        return _SPRITE_CACHE[key]
    path = os.path.join(SPRITE_DIR, name + ".png")
    if not os.path.exists(path):
        return None
    img = Image.open(path).convert("RGBA")
    if height:
        w = max(1, int(round(img.width * height / img.height)))
        img = img.resize((w, height), Image.LANCZOS)
        img = img.filter(ImageFilter.UnsharpMask(radius=1.1, percent=55, threshold=2))
    _SPRITE_CACHE[key] = img
    return img


def ground_shadow(d, cx, y, w=90):
    d.ellipse([cx - w, y - 6, cx + w, y + 8], fill=(232, 224, 234))


# ---------------------------------------------------------------- 纸面（漫画分格）
PAGE = (250, 247, 250)
PANEL_LINE = 4          # 分格线粗细

P_YOU = (14, 32, 546, 168)        # 上格：你的头像 + 台词
P_HER = (14, 178, 546, 648)       # 中格：她的舞台
P_NOTE = (14, 658, 302, 806)      # 下左：旁白
P_FACE = (312, 658, 546, 806)     # 下右：特写

SLOTS = {
    "L1": (22, 200, 220, 292),
    "L2": (22, 306, 220, 398),
    "L3": (22, 412, 220, 504),
    "R1": (340, 200, 538, 292),
    "R2": (340, 306, 538, 398),
    "R3": (340, 412, 538, 504),
}


def panel(d, box, fill=(255, 255, 255)):
    d.rectangle(list(box), fill=fill)


def panel_border(d, box, w=PANEL_LINE):
    d.rectangle(list(box), outline=INK, width=w)


def halftone(d, box, color=(216, 208, 220), step=11, r=1.7):
    x0, y0, x1, y1 = box
    for y in range(int(y0), int(y1), step):
        for x in range(int(x0), int(x1), step):
            d.ellipse([x, y, x + r, y + r], fill=color)


def header(d):
    d.rectangle([0, 0, W, H], fill=PAGE)
    d.text((16, 8), "漫画桌宠", font=font(13, True), fill=INK)
    for i, label in enumerate(("设置", "换装", "记忆")):
        d.text((W - 152 + i * 48, 11), label, font=font(9), fill=INK_SOFT)
    d.line([(14, 30), (W - 14, 30)], fill=INK, width=2)


def your_panel(d, text, editing=False):
    x0, y0, x1, y1 = P_YOU
    panel(d, P_YOU, (252, 238, 245))
    cx, cy, r = 60, (y0 + y1) // 2, 33
    d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=WHITE, outline=INK, width=3)
    d.arc([cx - 18, cy - 8, cx + 18, cy + 16], 200, 340, fill=INK, width=2)
    d.ellipse([cx - 12, cy - 4, cx - 6, cy + 2], fill=INK)
    d.ellipse([cx + 4, cy - 4, cx + 10, cy + 2], fill=INK)
    d.arc([cx - 10, cy + 8, cx + 10, cy + 18], 205, 335, fill=(198, 24, 112), width=2)
    d.line([(104, y0 + 18), (104, y1 - 18)], fill=INK, width=2)

    f = font(15)
    if text:
        ty = y0 + 24
        for ln in wrap(text, f, 396)[:3]:
            d.text((116, ty), ln, font=f, fill=INK)
            ty += 23
    else:
        d.text((116, y0 + 26), "点这一格，说点什么…", font=font(14), fill=(178, 120, 150))

    d.rectangle([x0 + 6, y1 - 26, x0 + 62, y1 - 8], fill=INK)
    d.text((x0 + 12, y1 - 24), "你", font=font(10, True), fill=WHITE)
    if editing:
        d.text((x1 - 88, y1 - 26), "Enter 发送", font=font(8.5), fill=(198, 24, 112))


def her_panel(img, d, expr, pose, breath, blink):
    x0, y0, x1, y1 = P_HER
    panel(d, P_HER, WHITE)
    halftone(d, (x0 + 10, y0 + 8, x1 - 10, y0 + 116))
    sp = sprite("bust", 404)
    if sp is not None:
        bob = int(breath * 2.2)
        img.alpha_composite(sp, (int(W / 2 - sp.width / 2), y1 - sp.height - 6 + bob))
        d = ImageDraw.Draw(img)
    else:
        ground_shadow(d, W / 2, y1 - 10, 96)
        chibi(d, W / 2, y1 - 8, 1.22, expr, pose, breath, blink)
    d.rectangle([x0 + 8, y0 + 10, x0 + 54, y0 + 28], fill=INK)
    d.text((x0 + 14, y0 + 12), "她", font=font(10, True), fill=WHITE)
    return d


def draw_slot(d, box, text, side, typing=False, tag=""):
    x0, y0, x1, y1 = box
    cy = (y0 + y1) / 2
    tail = (x1 + 24, cy + 10) if side == "left" else (x0 - 24, cy + 10)
    bubble(d, box, tail, WHITE, INK, 3, 14)
    f = font(12)
    lines = wrap(text, f, (x1 - x0) - 26)[:4]
    pad = 10 if tag else 0
    if tag:
        tw = font(8, True).getlength(tag) + 12
        d.rectangle([x0 + 10, y0 + 8, x0 + 10 + tw, y0 + 22], fill=INK)
        d.text((x0 + 16, y0 + 10), tag, font=font(8, True), fill=WHITE)
    total = len(lines) * 19
    ty = cy - total / 2 + 1 + pad / 2
    for ln in lines:
        d.text((x0 + 13, ty), ln, font=f, fill=INK)
        ty += 19
    if typing and lines:
        cw = f.getlength(lines[-1])
        d.line([(x0 + 14 + cw, ty - 17), (x0 + 14 + cw, ty - 3)], fill=INK, width=2)


def face_crop(height):
    """特写格：侧脸整张，等比缩到格子的高度。"""
    head = sprite("head", 0)
    if head is None:
        return None
    w = max(1, int(round(head.width * height / head.height)))
    return head.resize((w, height), Image.LANCZOS)


def compose(expr="neutral", pose="stand", your_text="", reply="", reply_side="right",
            typing=False, breath=0.0, blink=0.0, editing=False, show_hint=True,
            hint="", notes=None, reply_tag=""):
    img = Image.new("RGBA", (W, H), PAGE + (255,))
    d = ImageDraw.Draw(img)
    header(d)

    your_panel(d, your_text, editing)
    d = her_panel(img, d, expr, pose, breath, blink)

    # 分格线压在人物与网点上
    for box in (P_YOU, P_HER):
        panel_border(d, box)

    if reply:
        key = ("R" if reply_side.startswith("r") else "L") + "1"
        box = SLOTS[key]
        draw_slot(d, box, reply, "right" if reply_side.startswith("r") else "left",
                  typing, tag=reply_tag)

    # 下排：旁白格
    panel(d, P_NOTE, (246, 242, 246))
    d.text((P_NOTE[0] + 12, P_NOTE[1] + 10), "旁白", font=font(9, True), fill=(150, 140, 158))
    f = font(10.5)
    ty = P_NOTE[1] + 34
    lines = list(notes or [])
    if not lines and show_hint:
        lines = [hint or "点上面那一格，跟她说话"]
    for ln in lines[:4]:
        for seg in wrap(ln, f, (P_NOTE[2] - P_NOTE[0]) - 26)[:2]:
            d.text((P_NOTE[0] + 12, ty), seg, font=f, fill=INK_SOFT)
            ty += 18

    # 下排：特写格
    panel(d, P_FACE, WHITE)
    crop = face_crop((P_FACE[3] - P_FACE[1]) - 14)
    if crop is not None:
        x = P_FACE[0] + ((P_FACE[2] - P_FACE[0]) - crop.width) // 2
        img.alpha_composite(crop, (x, P_FACE[3] - crop.height - 6))
        d = ImageDraw.Draw(img)
    d.rectangle([P_FACE[2] - 46, P_FACE[1] + 8, P_FACE[2] - 8, P_FACE[1] + 26], fill=INK)
    d.text((P_FACE[2] - 42, P_FACE[1] + 10), "特写", font=font(9, True), fill=WHITE)

    for box in (P_NOTE, P_FACE):
        panel_border(d, box)

    d.text((W / 2 - 6, H - 12), "01", font=font(8), fill=GRAY)
    return img


def hard_alpha(img, thr=128):
    """色键透明只认「全透明/全不透明」，软边会被渲染成紫边。"""
    out = img.copy()
    out.putalpha(out.getchannel("A").point(lambda v: 255 if v > thr else 0))
    return out


def render_chibi(expr="neutral", pose="stand", breath=0.0, blink=0.0, w=150, h=300):
    """小人态：透明背景，只留角色。"""
    sp = sprite("body", h - 10)
    if sp is not None:
        if sp.width > w - 4:
            nw = w - 4
            nh = max(1, int(round(sp.height * nw / sp.width)))
            sp = sp.resize((nw, nh), Image.LANCZOS)
        img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        bob = int(breath * 1.6)
        x = int((w - sp.width) / 2)
        y = h - sp.height + bob
        img.alpha_composite(sp, (x, y))
        return hard_alpha(img)
    big = 3
    img = Image.new("RGBA", (w * big, h * big), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    chibi(d, w * big / 2, h * big - 12, 1.02 * big, expr, pose, breath, blink)
    img = img.resize((w, h), Image.LANCZOS)
    a = img.getchannel("A").point(lambda v: 255 if v > 110 else 0)
    img.putalpha(a)
    return img
