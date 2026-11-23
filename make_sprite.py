# -*- coding: utf-8 -*-
"""从参考拼图里把人物切出来，做透明背景的立绘。"""
import os

from PIL import Image, ImageFilter

SRC = r"C:\Users\asdff\.dsh\attachments\v1\objects\bf\bf42a8449827b2e40e600a480b61056b3692e589cfc1a33bef842ebf8f817d4f"
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "sprites")


def keep_biggest(out):
    """去掉抠图后残留的小碎片（文字、箭头）。"""
    w, h = out.size
    a = out.getchannel("A").load()
    seen = bytearray(w * h)
    best, best_n = None, 0
    for y in range(0, h, 2):
        for x in range(0, w, 2):
            i = y * w + x
            if seen[i] or a[x, y] < 120:
                continue
            comp, stack, n = [], [(x, y)], 0
            seen[i] = 1
            while stack:
                cx, cy = stack.pop()
                comp.append((cx, cy))
                n += 1
                for dx, dy in ((2, 0), (-2, 0), (0, 2), (0, -2)):
                    nx, ny = cx + dx, cy + dy
                    if 0 <= nx < w and 0 <= ny < h and not seen[ny * w + nx] and a[nx, ny] >= 120:
                        seen[ny * w + nx] = 1
                        stack.append((nx, ny))
            if n > best_n:
                best, best_n = comp, n
    if not best:
        return out
    mask = Image.new("L", (w, h), 0)
    mp = mask.load()
    for cx, cy in best:
        for dx in (-1, 0, 1):
            for dy in (-1, 0, 1):
                nx, ny = cx + dx, cy + dy
                if 0 <= nx < w and 0 <= ny < h:
                    mp[nx, ny] = 255
    mask = mask.filter(ImageFilter.MinFilter(3))
    a2 = out.getchannel("A")
    out.putalpha(Image.composite(a2, Image.new("L", (w, h), 0), mask))
    return out


def clear_white_holes(out):
    """两条腿之间的空隙是封闭的纯白，边界泛洪进不去，这里从中心线再泛一遍。"""
    w, h = out.size
    px = out.load()

    def bg(c):
        r, g, b, a = c
        return a > 0 and r > 247 and g > 247 and b > 247 and abs(r - g) <= 4 and abs(g - b) <= 4

    stack = []
    for y in range(int(h * 0.45), h, 3):
        for x in range(w // 2 - 6, w // 2 + 7, 3):
            if 0 <= x < w and bg(px[x, y]):
                stack.append((x, y))
    seen = set()
    while stack:
        x, y = stack.pop()
        if (x, y) in seen or not (0 <= x < w and 0 <= y < h):
            continue
        c = px[x, y]
        if not bg(c):
            continue
        seen.add((x, y))
        px[x, y] = (c[0], c[1], c[2], 0)
        stack.extend(((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)))
    return out


def cut(img, box, tol=26, fade_bottom=0.0, kill_sky=False):
    """从边框泛洪去背，返回 RGBA。"""
    crop = img.crop(box).convert("RGB")
    w, h = crop.size
    # 用左上角一小块估计背景色
    bg = crop.crop((0, 0, 8, 8)).resize((1, 1), Image.BOX).getpixel((0, 0))
    px = crop.load()
    seen = bytearray(w * h)
    stack = []
    for x in range(w):
        stack.append((x, 0))
        stack.append((x, h - 1))
    for y in range(h):
        stack.append((0, y))
        stack.append((w - 1, y))
    while stack:
        x, y = stack.pop()
        if x < 0 or y < 0 or x >= w or y >= h:
            continue
        i = y * w + x
        if seen[i]:
            continue
        r, g, b = px[x, y]
        if abs(r - bg[0]) + abs(g - bg[1]) + abs(b - bg[2]) > tol:
            continue
        seen[i] = 1
        stack.extend(((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)))
    mask = Image.new("L", (w, h), 255)
    mp = mask.load()
    for y in range(h):
        for x in range(w):
            if seen[y * w + x]:
                mp[x, y] = 0
    # 让边缘往里收一点，去掉背景残边
    mask = mask.filter(ImageFilter.MinFilter(3))
    mask = mask.filter(ImageFilter.GaussianBlur(1.1))
    out = crop.convert("RGBA")
    out.putalpha(mask)

    if kill_sky:
        w2, h2 = out.size
        px2 = out.load()
        for y in range(h2):
            for x in range(w2):
                r, g, b, a = px2[x, y]
                if b > 195 and b - r > 14:
                    px2[x, y] = (r, g, b, 0)
        mask2 = out.getchannel("A").filter(ImageFilter.MinFilter(3))
        mask2 = mask2.filter(ImageFilter.GaussianBlur(1.0))
        out.putalpha(mask2)

    out = clear_white_holes(out)
    out = keep_biggest(out)

    # 找到人物外接框后裁紧
    bbox = out.getbbox()
    if bbox:
        out = out.crop(bbox)

    # 底边渐隐：让她从纸面里"长"出来，而不是一张贴纸被切断
    if fade_bottom > 0:
        w2, h2 = out.size
        a = out.getchannel("A").load()
        start = int(h2 * (1.0 - fade_bottom))
        for y in range(start, h2):
            k = 1.0 - (y - start) / max(1, h2 - start)
            k = k ** 1.4
            for x in range(w2):
                a[x, y] = int(a[x, y] * k)
    return out


def main():
    os.makedirs(OUT, exist_ok=True)
    img = Image.open(SRC)
    jobs = {
        "body": (288, 62, 402, 572),      # 右侧全身
        "bust": (88, 302, 246, 636),      # 左下半个身
        "head": (60, 40, 210, 250),       # 左上侧脸
    }
    for name, box in jobs.items():
        sp = cut(img, box,
                 fade_bottom=0.16 if name == "bust" else 0.0,
                 kill_sky=(name == "head"))
        sp.save(os.path.join(OUT, name + ".png"))
        print(name, sp.size)


if __name__ == "__main__":
    main()
