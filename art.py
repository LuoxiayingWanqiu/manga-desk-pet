# -*- coding: utf-8 -*-
"""MangaDesk 桌宠的绘制层：所有界面元素都由 Pillow 画出来，再交给 tkinter 显示。

入口：
    compose(**state)   -> 560x820 的整页漫画（纸面 + 斜切线 + 角色 + 气泡）
    render_chibi(...)  -> 小人态（透明背景，只截角色）
"""
import math
import os

from PIL import Image, ImageDraw, ImageFilter, ImageFont, ImageOps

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
FONT_SCALE = 1.30          # 全局字号倍率：原来 8/9px 的中文根本看不清


def font(size, bold=False):
    size = max(9, int(round(size * FONT_SCALE)))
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

_AVATAR = None      # Q 版形象（桌面小人用）
_AVATAR_PATH = None  # 上面那张图的文件路径（做任务栏图标用）
_PORTRAIT = None    # 原比例立绘（漫画页主格 / 特写用）


def set_avatar(path):
    """切换当前 Q 版形象；path 为空则回到内置立绘。"""
    global _AVATAR, _AVATAR_PATH
    _AVATAR = None
    _AVATAR_PATH = None
    if path:
        try:
            _AVATAR = Image.open(path).convert("RGBA")
            _AVATAR_PATH = path
        except Exception:
            _AVATAR = None
            _AVATAR_PATH = None
    _SPRITE_CACHE.clear()
    return _AVATAR is not None


def _key_white(img, thresh=236):
    """把纯白背景抠成透明（漫画立绘是白底）。"""
    from collections import deque
    rgb = img.convert("RGB")
    w, h = rgb.size
    px = rgb.load()
    seen = bytearray(w * h)
    q = deque()

    def push(x, y):
        i = y * w + x
        if 0 <= x < w and 0 <= y < h and not seen[i]:
            c = px[x, y]
            if c[0] >= thresh and c[1] >= thresh and c[2] >= thresh:
                seen[i] = 1
                q.append(i)

    for x in range(w):
        push(x, 0)
        push(x, h - 1)
    for y in range(h):
        push(0, y)
        push(w - 1, y)
    while q:
        i = q.popleft()
        x, y = i % w, i // w
        push(x + 1, y)
        push(x - 1, y)
        push(x, y + 1)
        push(x, y - 1)
    a = img.getchannel("A").copy()
    ap = a.load()
    for y in range(h):
        row = y * w
        for x in range(w):
            if seen[row + x]:
                ap[x, y] = 0
    out = img.copy()
    out.putalpha(a)
    return out


def set_portrait(path):
    """切换原比例立绘（漫画页用）；不受 Q 版形象影响。"""
    global _PORTRAIT
    _PORTRAIT = None
    if path:
        try:
            img = Image.open(path).convert("RGBA")
            if img.getchannel("A").getextrema()[0] >= 250:
                img = _key_white(img)
            _PORTRAIT = img
        except Exception:
            _PORTRAIT = None
    _SPRITE_CACHE.clear()
    return _PORTRAIT is not None


def avatar_file():
    """当前 Q 版形象的文件路径（做 ico 用），没有则 None。"""
    return _AVATAR_PATH


def has_avatar():
    return _AVATAR is not None


def has_portrait():
    return _PORTRAIT is not None


def avatar_aspect():
    """当前形象的 宽/高，用来把小窗调成合适的比例。"""
    if _AVATAR is None:
        return None
    return _AVATAR.width / float(_AVATAR.height)


def _fit(img, height):
    w = max(1, int(round(img.width * height / img.height)))
    return img.resize((w, height), Image.LANCZOS)


def sprite(name, height=None):
    """载入立绘。

    chibi           -> Q 版形象（桌面小人）
    body/bust/head  -> 原比例立绘（漫画页主格、特写），没有原图时退回 Q 版
    最后都退回 sprites/<name>.png。
    """
    key = (name, height)
    if key in _SPRITE_CACHE:
        return _SPRITE_CACHE[key]
    path = os.path.join(SPRITE_DIR, name + ".png")

    img = None
    if name == "chibi":
        img = _AVATAR if _AVATAR is not None else _PORTRAIT
    elif name in ("body", "bust", "head"):
        img = _PORTRAIT if _PORTRAIT is not None else _AVATAR
        if img is not None and name == "bust":
            hh = max(1, int(img.height * 0.60))
            cw = min(img.width, int(hh * 0.80))
            x0 = max(0, (img.width - cw) // 2)
            img = img.crop((x0, 0, x0 + cw, hh))
        elif img is not None and name == "head":
            hh = max(1, int(img.height * 0.30))
            cw = min(img.width, int(hh * 1.00))
            x0 = max(0, (img.width - cw) // 2)
            img = img.crop((x0, 0, x0 + cw, hh))

    if img is not None:
        if height:
            img = _fit(img, height)
            img = img.filter(ImageFilter.UnsharpMask(radius=1.1, percent=45, threshold=2))
        _SPRITE_CACHE[key] = img
        return img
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

P_YOU = (14, 32, 546, 192)        # 上格：你的头像 + 台词
P_HER = (14, 192, 546, 652)       # 中格：她的舞台
P_NOTE = (14, 648, 300, 806)      # 下左：旁白
P_FACE = (300, 648, 546, 806)     # 下右：内心
PAGE_BOX = (14, 32, 546, 806)
SPLIT_Y = 648
SPLIT_X = 300

# 分格线不是水平竖直的，手画的手感：每条线两端各偏 6~10px
YOU_QUAD = [(14, 32), (546, 32), (546, 176), (14, 192)]
HER_QUAD = [(14, 192), (546, 176), (546, 656), (14, 640)]
NOTE_QUAD = [(14, 640), (294, 648), (300, 806), (14, 806)]
INNER_QUAD = [(294, 648), (546, 656), (546, 806), (300, 806)]

# 「你」格气泡里的输入框（画布坐标），app.py 建 tk.Entry 时也用这块，保证严丝合缝
YOU_ENTRY = (122, 112, 500, 152)

SLOTS = {
    "L1": (22, 200, 220, 292),
    "L2": (22, 306, 220, 398),
    "L3": (22, 412, 220, 504),
    "R1": (340, 200, 538, 292),
    "R2": (340, 306, 538, 398),
    "R3": (340, 412, 538, 504),
}


def tag(d, x, y, text, size=10):
    """名字直接写在画面上，不套框；用白色描边保证压在网点上也读得清。"""
    f = font(size, True)
    for dx, dy in ((-1, 0), (1, 0), (0, -1), (0, 1), (-1, -1), (1, 1), (-1, 1), (1, -1)):
        d.text((x + dx, y + dy), text, font=f, fill=WHITE)
    d.text((x, y), text, font=f, fill=INK)
    return f.getlength(text)


def _split_y(x, p0, p1):
    """直线 p0→p1 在 x 处的 y。"""
    if p1[0] == p0[0]:
        return p0[1]
    t = (x - p0[0]) / float(p1[0] - p0[0])
    return p0[1] + (p1[1] - p0[1]) * t


def page_lines(d):
    """整页只有一套线：外框 + 三道内部分隔线，全部带一点倾斜。"""
    x0, y0, x1, y1 = PAGE_BOX
    d.line([(x0, y0), (x1, y0)], fill=INK, width=PANEL_LINE)
    d.line([(x0, y1), (x1, y1)], fill=INK, width=PANEL_LINE)
    d.line([(x0, y0), (x0, y1)], fill=INK, width=PANEL_LINE)
    d.line([(x1, y0), (x1, y1)], fill=INK, width=PANEL_LINE)
    # 上下两道斜线在竖线处断开，接缝必须严丝合缝
    d.line([(YOU_QUAD[3]), (YOU_QUAD[2])], fill=INK, width=PANEL_LINE)
    d.line([(HER_QUAD[3]), (HER_QUAD[2])], fill=INK, width=PANEL_LINE)
    # 竖线从「上斜线的交点」起、到下边界止，接缝不留缝
    d.line([(NOTE_QUAD[1]), (NOTE_QUAD[2])], fill=INK, width=PANEL_LINE)


def panel(d, box, fill=(255, 255, 255)):
    d.rectangle(list(box), fill=fill)


def panel_border(d, box, w=PANEL_LINE):
    d.rectangle(list(box), outline=INK, width=w)


def poly_panel(d, pts, fill=(255, 255, 255)):
    d.polygon(pts, fill=fill)


def poly_border(d, pts, w=PANEL_LINE):
    d.line(list(pts) + [pts[0]], fill=INK, width=w, joint="curve")


def rect_mask(size, box, inset=0):
    m = Image.new("L", size, 0)
    x0, y0, x1, y1 = box
    ImageDraw.Draw(m).rectangle([x0 + inset, y0 + inset, x1 - inset, y1 - inset],
                                fill=255)
    return m


def poly_mask(size, pts):
    m = Image.new("L", size, 0)
    ImageDraw.Draw(m).polygon(pts, fill=255)
    return m


def halftone(d, box, color=(216, 208, 220), step=11, r=1.7):
    x0, y0, x1, y1 = box
    for y in range(int(y0), int(y1), step):
        for x in range(int(x0), int(x1), step):
            d.ellipse([x, y, x + r, y + r], fill=color)


def header(d):
    d.rectangle([0, 0, W, H], fill=PAGE)
    # 漫画页眉：黑底条 + 话数，别像软件工具栏
    d.rectangle([0, 0, W, 28], fill=INK)
    d.text((14, 6), "第 1 话　第一次见面", font=font(11, True), fill=WHITE)
    for i, label in enumerate(("换装", "记忆", "设置")):
        d.text((W - 132 + i * 42, 8), label, font=font(9), fill=(226, 220, 228))


def _limb(d, pts, w, ink=INK):
    d.line(pts, fill=ink, width=w, joint="curve")
    r = max(1, w // 2)
    for (x, y) in (pts[0], pts[-1]):
        d.ellipse([x - r, y - r, x + r, y + r], fill=ink)


def reader_icon(d, cx, hy, k=1.0, w=3):
    """「你」：大头 Q 版剪影，没脸、不分性别、简笔。"""
    r = 17 * k
    d.ellipse([cx - r, hy - r, cx + r, hy + r], fill=WHITE, outline=INK, width=w)
    _limb(d, [(cx + 1.5 * k, hy - r + 1), (cx + 4 * k, hy - r - 6 * k),
              (cx + 11 * k, hy - r - 9 * k)], max(2, int(w * 0.85)))
    _limb(d, [(cx, hy + r - 1), (cx, hy + r + 4 * k)], w)
    by = hy + r + 3 * k
    bw, bh = 11 * k, 13 * k
    d.rounded_rectangle([cx - bw, by, cx + bw, by + bh], radius=int(6 * k),
                        fill=WHITE, outline=INK, width=w)
    _limb(d, [(cx - bw + 1, by + 2), (cx - bw - 9 * k, by + 8 * k)], w)
    _limb(d, [(cx + bw - 1, by + 2), (cx + bw + 9 * k, by + 8 * k)], w)
    _limb(d, [(cx - 4 * k, by + bh), (cx - 4 * k, by + bh + 7 * k)], w)
    _limb(d, [(cx + 4 * k, by + bh), (cx + 4 * k, by + bh + 7 * k)], w)


YOU_BUB = (106, 44, 516, 150)      # 气泡框（页面坐标）
YOU_DIV = 96                       # 气泡内「上一句」与输入行的分界


def you_entry_box(has_prev):
    """输入行的位置：没上一句时贴着提示语，有上一句时在分界线下面。"""
    x0, _, x1, _ = YOU_BUB
    y = YOU_DIV + 6 if has_prev else 52
    return (x0 + 14, y, x1 - 84, y + 36)


def your_panel(d, text, editing=False, name="你"):
    x0, y0, x1, y1 = P_YOU
    icy = y0 + 74
    reader_icon(d, 60, y0 + 58, k=1.4, w=3)

    bubble(d, YOU_BUB, (88, icy - 8), WHITE, INK, 3, 16, tw=13)
    bx0, by0, bx1, by1 = YOU_BUB

    if text:
        f = font(12.5)
        ty = by0 + 10
        for ln in wrap(text, f, (bx1 - bx0) - 30)[:2]:
            d.text((bx0 + 16, ty), ln, font=f, fill=INK)
            ty += 20
        if editing:
            d.line([(bx0 + 14, YOU_DIV), (bx1 - 14, YOU_DIV)],
                   fill=(214, 186, 204), width=1)
    if editing:
        d.text((bx1 - 78, by1 - 22), "Enter 发送", font=font(8.5), fill=(198, 24, 112))
    elif not text:
        d.text((bx0 + 16, by0 + 12), "点这里说点什么…", font=font(12), fill=(178, 120, 150))


def speedlines(d, box, cx, cy, n=44, color=(214, 206, 218)):
    """放射速度线：画在传入的图层上，由调用方用格子蒙版裁切。"""
    import math
    x0, y0, x1, y1 = box
    rmax = max(x1 - x0, y1 - y0) * 1.35
    for i in range(n):
        a = 2 * math.pi * i / n + 0.31
        r0 = 150 + (i * 37) % 90
        d.line([(cx + r0 * math.cos(a), cy + r0 * math.sin(a)),
                (cx + rmax * math.cos(a), cy + rmax * math.sin(a))],
               fill=color + (255,), width=2)


def her_panel(img, d, expr, pose, breath, blink, name="她"):
    x0, y0, x1, y1 = P_HER
    layer = Image.new("RGBA", img.size, (0, 0, 0, 0))
    ld = ImageDraw.Draw(layer)
    ld.rectangle(list(P_HER), fill=WHITE + (255,))
    speedlines(ld, P_HER, W / 2 - 40, y1 - 120)
    halftone(ld, (x0 + 14, y0 + 16, x1 - 14, y0 + 150))
    halftone(ld, (x1 - 150, y1 - 132, x1 - 14, y1 - 14), color=(228, 222, 230), step=9, r=1.3)
    sp = sprite("bust", 476)
    if sp is not None and sp.width > W - 60:
        k = (W - 60) / float(sp.width)
        sp = sp.resize((int(sp.width * k), int(sp.height * k)), Image.LANCZOS)
    if sp is not None:
        bob = int(breath * 2.2)
        layer.alpha_composite(sp, (int(W / 2 - sp.width / 2), y1 - sp.height + bob))
    else:
        ground_shadow(ld, W / 2, y1 - 10, 96)
        chibi(ld, W / 2, y1 - 8, 1.22, expr, pose, breath, blink)

    a = layer.getchannel("A")
    a = Image.composite(a, Image.new("L", img.size, 0), rect_mask(img.size, P_HER))
    layer.putalpha(a)
    img.alpha_composite(layer)

    d = ImageDraw.Draw(img)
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


def note_panel(d, lines):
    """旁白格：斜边格子 + 切角 + 分隔线，像漫画旁注，不像表格。"""
    x0, y0, x1, y1 = P_NOTE
    panel(d, P_NOTE, (250, 248, 250))
    d.text((x0 + 16, y0 + 16), "旁白", font=font(9, True), fill=(150, 142, 156))
    f = font(11)
    ty = y0 + 46
    for ln in lines[:4]:
        for seg in wrap(ln, f, (x1 - x0) - 30)[:2]:
            d.text((x0 + 15, ty), seg, font=f, fill=(74, 68, 78))
            ty += 22


def inner_panel(d, text):
    """内心格：干净的纸底 + 角标 + 括号里的心里话。"""
    x0, y0, x1, y1 = P_FACE
    panel(d, P_FACE, WHITE)
    f = font(10)
    ty = y0 + 48
    for seg in wrap(text, f, (x1 - x0) - 34)[:4]:
        d.text((x0 + 17, ty), seg, font=f, fill=(60, 54, 66))
        ty += 21


def face_crop(box, anchor=(0.5, 0.42)):
    """特写格：把脸铺满格子（cover 裁切），比等比缩放更稳，不会溢出。"""
    head = sprite("head", 0)
    if head is None:
        return None
    bw = max(1, (box[2] - box[0]) - 14)
    bh = max(1, (box[3] - box[1]) - 14)
    return ImageOps.fit(head, (bw, bh), method=Image.LANCZOS, centering=anchor)


def compose(expr="neutral", pose="stand", your_text="", reply="", reply_side="right",
            typing=False, breath=0.0, blink=0.0, editing=False, show_hint=True,
            hint="", notes=None, reply_tag="", inner="",
            user_name="你", char_name="她", inner_tag="内心"):
    img = Image.new("RGBA", (W, H), PAGE + (255,))
    d = ImageDraw.Draw(img)
    header(d)

    # 一整块画面：每格先把矩形铺满，再用斜线去“切”视觉分割（内容不被切掉）
    panel(d, P_YOU, (252, 238, 245))
    your_panel(d, your_text, editing, user_name)
    d = her_panel(img, d, expr, pose, breath, blink, char_name)

    if reply:
        key = ("R" if reply_side.startswith("r") else "L") + "1"
        box = SLOTS[key]
        draw_slot(d, box, reply, "right" if reply_side.startswith("r") else "left",
                  typing, tag=reply_tag)

    # 下排：旁白格
    lines = list(notes or [])
    if not lines and show_hint:
        lines = [hint or "点上面那一格，跟她说话"]
    note_panel(d, lines)

    # 下排：内心格
    inner_panel(d, inner or "（……还在想刚才的话。）")

    page_lines(d)
    # 她的名字写在格子上角（带白描边），不套框；「你」不再有名字
    tag(d, P_HER[0] + 16, P_HER[1] + 16, char_name, 11)
    tag(d, P_FACE[0] + 14, P_FACE[1] + 14, inner_tag, 10)
    d.text((W / 2 - 6, H - 12), "01", font=font(8), fill=GRAY)
    return img


def hard_alpha(img, thr=128):
    """色键透明只认「全透明/全不透明」，软边会被渲染成紫边。"""
    out = img.copy()
    out.putalpha(out.getchannel("A").point(lambda v: 255 if v > thr else 0))
    return out


def render_chibi(expr="neutral", pose="stand", breath=0.0, blink=0.0, w=150, h=300):
    """小人态：透明背景，只留角色。

    breath 是相位（0..2π）：呼吸缩放 + 上下浮动 + 极轻微摇摆，脚底不动。
    """
    sp = sprite("chibi", h - 16)
    if sp is not None:
        ph = breath
        sy = 1.0 + 0.010 * math.sin(ph)          # 呼吸：高度微变
        sx = 1.0 + 0.004 * math.sin(ph)          # 宽度补偿，避免看起来被压扁
        sp = sp.resize((max(1, int(sp.width * sx)), max(1, int(sp.height * sy))),
                       Image.LANCZOS)
        if sp.width > w - 2:                      # 形象太胖就按宽度缩
            sp = sp.resize((w - 2, max(1, int(sp.height * (w - 2) / sp.width))),
                           Image.LANCZOS)
        deg = 1.1 * math.sin(ph * 0.5)            # 缓慢摇摆
        if abs(deg) > 0.05:
            sp = sp.rotate(deg, resample=Image.BICUBIC, expand=True)
        # 旋转后可能超出画布，按外框再收一次
        if sp.width > w - 2 or sp.height > h - 2:
            k = min((w - 2) / sp.width, (h - 2) / sp.height)
            sp = sp.resize((max(1, int(sp.width * k)), max(1, int(sp.height * k))),
                           Image.LANCZOS)
        bob = math.sin(ph) * 2.0                  # 上下浮动
        img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        x = (w - sp.width) // 2
        y = max(0, h - 7 - sp.height + int(bob))   # 留 7px 底边，别把鞋切掉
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
















