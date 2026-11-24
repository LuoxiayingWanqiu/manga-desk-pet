# -*- coding: utf-8 -*-
"""把立牌照片抠成透明立绘。

思路（第四版，能跑通）：
1) 只把「中性黑」当墙：max(r,g,b) < 118。红围巾 R 高、绿领带 G 高，
   用平均亮度会把它们误判成墙，所以必须取通道最大值。
2) 从画面四边灌水，灌不到的可走像素 = 立牌内部。
3) 补内部小洞（眼睛、鼻孔）。
4) 内部向外扩 RING 像素，与实际黑描边相交，把描边补回来。
5) 只保留与肚子连通的那一块，清掉背景里粘上来的深色碎块。
6) 收边 + 羽化。
"""
import os
import sys

import numpy as np
from PIL import Image, ImageChops, ImageDraw, ImageFilter

BASE = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.join(BASE, "refs", "penguin.jpg")
OUT = os.path.join(BASE, "sprites", "body.png")
PREVIEW = os.path.join(BASE, "preview", "cut-body.png")
MASK_PREVIEW = os.path.join(BASE, "preview", "cut-mask.png")

BLACK = 118
RING = 12
TARGET_H = 362

BORDER_PTS = lambda w, h: ((0, 0), (w - 1, 0), (0, h - 1), (w - 1, h - 1),
                           (w // 2, 0), (w // 2, h - 1), (0, h // 2), (w - 1, h // 2))


def fill_holes(mask):
    """把被 mask 包住的洞补上。"""
    inv = mask.point(lambda v: 0 if v == 255 else 255)
    img = inv.copy()
    w, h = img.size
    for pt in BORDER_PTS(w, h):
        if img.getpixel(pt) == 255:
            ImageDraw.floodfill(img, pt, 128, thresh=0)
    outside = img.point(lambda v: 255 if v == 128 else 0)
    holes = ImageChops.multiply(inv, outside.point(lambda v: 0 if v == 255 else 255))
    holes = holes.point(lambda v: 255 if v == 255 else 0)
    return ImageChops.lighter(mask, holes)


def main():
    im = Image.open(SRC).convert("RGB")
    w, h = im.size
    arr = np.asarray(im)
    black = Image.fromarray(((arr.max(axis=2) < BLACK) * 255).astype(np.uint8), "L")
    walkable = black.point(lambda v: 0 if v == 255 else 255)

    img = walkable.copy()
    for pt in BORDER_PTS(w, h):
        if img.getpixel(pt) == 255:
            ImageDraw.floodfill(img, pt, 128, thresh=0)
    outside = img.point(lambda v: 255 if v == 128 else 0)
    enclosed = ImageChops.multiply(walkable, outside.point(lambda v: 0 if v == 255 else 255))
    enclosed = enclosed.point(lambda v: 255 if v == 255 else 0)
    area = enclosed.histogram()[255]
    print("enclosed area", area)
    if area < 100000:
        print("too small — 描边可能断开了")
        sys.exit(1)

    solid = fill_holes(enclosed)
    ring = ImageChops.multiply(solid.filter(ImageFilter.MaxFilter(RING * 2 + 1)), black)
    fig = ImageChops.lighter(solid, ring)
    fig = fig.filter(ImageFilter.MinFilter(3)).filter(ImageFilter.MaxFilter(3))

    # 只保留与主体连通的块：背景里的深色杂物会被切断
    m2 = fig.point(lambda v: 255 if v > 120 else 0)
    bb = solid.getbbox()
    cx, cy = (bb[0] + bb[2]) // 2, (bb[1] + bb[3]) // 2
    seed = None
    for r in range(0, 400, 6):
        for dy in range(-r, r + 1, 6):
            for dx in range(-r, r + 1, 6):
                x, y = cx + dx, cy + dy
                if 0 <= x < w and 0 <= y < h and solid.getpixel((x, y)) == 255:
                    seed = (x, y)
                    break
            if seed:
                break
        if seed:
            break
    if seed is None:
        print("no seed for main component")
        sys.exit(1)
    ImageDraw.floodfill(m2, seed, 128, thresh=0)
    fig = m2.point(lambda v: 255 if v == 128 else 0)

    alpha = fig.filter(ImageFilter.GaussianBlur(0.8)).point(lambda v: 255 if v > 120 else 0)
    alpha = alpha.filter(ImageFilter.GaussianBlur(0.5))

    out = im.convert("RGBA")
    out.putalpha(alpha)
    out = out.crop(alpha.getbbox())
    print("cut size", out.size, "ratio %.3f" % (out.width / out.height))

    tw = max(1, int(round(out.width * TARGET_H / out.height)))
    small = out.resize((tw, TARGET_H), Image.LANCZOS)
    small.save(OUT)
    print("saved", OUT, small.size)

    mask_img = Image.new("RGB", im.size, (250, 248, 250))
    mask_img.paste(im, (0, 0), alpha)
    mask_img.save(MASK_PREVIEW)

    pw, ph = small.width + 80, small.height + 80
    prev = Image.new("RGB", (pw * 2, ph), (255, 255, 255))
    d = ImageDraw.Draw(prev)
    d.rectangle([0, 0, pw, ph], fill=(236, 232, 240))
    d.rectangle([pw, 0, pw * 2, ph], fill=(46, 42, 54))
    prev.paste(small, (40, 40), small)
    prev.paste(small, (pw + 40, 40), small)
    prev.save(PREVIEW)
    print("preview", PREVIEW)


if __name__ == "__main__":
    main()
