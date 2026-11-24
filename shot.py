# -*- coding: utf-8 -*-
"""把三种状态导成 PNG（与 app.py 同一套像素），贴在模拟桌面上方便目检。"""
import os
import sys

from PIL import Image, ImageDraw, ImageFilter

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import art  # noqa: E402

SCALE = 0.92
W, H = int(art.W * SCALE), int(art.H * SCALE)


def desktop(w=1240, h=900):
    img = Image.new("RGB", (w, h), (232, 226, 236))
    d = ImageDraw.Draw(img)
    for y in range(h):
        t = y / h
        d.line([(0, y), (w, y)], fill=(int(238 - 16 * t), int(231 - 20 * t), int(240 - 14 * t)))
    for i in range(7):
        x = 40 + i * 128
        d.rounded_rectangle([x, 44, x + 84, 128], radius=10, fill=(226, 219, 232))
        d.rounded_rectangle([x + 18, 60, x + 66, 98], radius=6, fill=(238, 233, 243))
    d.rounded_rectangle([0, h - 40, w, h], radius=0, fill=(220, 213, 228))
    return img


def shadowed(img, pad=26, blur=14, alpha=70):
    w, h = img.size
    out = Image.new("RGBA", (w + pad * 2, h + pad * 2), (0, 0, 0, 0))
    sh = Image.new("RGBA", out.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(sh)
    d.rectangle([pad, pad + 6, pad + w, pad + h + 10], fill=(30, 24, 36, alpha))
    sh = sh.filter(ImageFilter.GaussianBlur(blur))
    out.alpha_composite(sh)
    out.alpha_composite(img, (pad, pad))
    return out


def main(out_dir="preview"):
    os.makedirs(out_dir, exist_ok=True)

    # 1) 纸窗：正在说话
    paper = art.compose(
        expr="shy",
        your_text="今天实验又崩了，老师还催进度。",
        reply="又崩啦？先坐下，把报错发我。",
        reply_side="right",
        typing=True,
        breath=1.2,
        show_hint=False,
        notes=["第 12 次对话", "她记得 3 件事"],
    ).resize((W, H), Image.LANCZOS)

    # 2) 纸窗：空闲（旁白显示计数）
    idle = art.compose(expr="smile", breath=0.4, notes=["第 12 次对话", "她记得 3 件事", "点上面那一格，跟她说话"]) \
        .resize((W, H), Image.LANCZOS)

    bg = desktop()
    sh1 = shadowed(paper)
    bg.paste(sh1, (520, 46), sh1)

    bg2 = desktop()
    im2 = shadowed(idle)
    bg2.paste(im2, (520, 46), im2)
    # 她的回答气泡放在纸窗外侧，验证「对话在纸面上」
    bg2.save(os.path.join(out_dir, "app-paper.png"))
    bg.save(os.path.join(out_dir, "app-talking.png"))

    # 1.5) 提醒
    remind = art.compose(
        expr="smile",
        your_text="今天实验又崩了，老师还催进度。",
        reply="我倒了杯水，你也来一口？",
        reply_side="right",
        notes=["第 12 次对话", "她记得 3 件事", "21:40 提醒"],
        show_hint=False,
        breath=0.8,
        reply_tag="提醒",
    ).resize((W, H), Image.LANCZOS)
    bg3 = desktop()
    im3 = shadowed(remind)
    bg3.paste(im3, (520, 46), im3)
    bg3.save(os.path.join(out_dir, "app-remind.png"))

    # 3) 小人态
    chibi = art.render_chibi("smile", breath=1.4, w=176, h=372)
    desk3 = desktop()
    desk3.paste(chibi, (300, 420), chibi)
    desk3.save(os.path.join(out_dir, "app-chibi.png"))

    # 4) 书签态
    bm = Image.new("RGBA", (96, 210), (255, 255, 255, 0))
    d = ImageDraw.Draw(bm)
    d.rounded_rectangle([2, 2, 93, 207], radius=14, fill=(252, 249, 251), outline=art.INK, width=2)
    d.rectangle([88, 18, 93, 192], fill=art.PINK_DEEP)
    head = art.sprite("head", 106)
    if head is not None:
        bm.alpha_composite(art.hard_alpha(head), (int((86 - head.width) / 2) + 2, 52))
    bm = shadowed(bm, 18, 10, 60)
    desk4 = desktop()
    desk4.paste(bm, (1120, 120), bm)
    desk4.save(os.path.join(out_dir, "app-bookmark.png"))

    print("ok")


if __name__ == "__main__":
    main(*sys.argv[1:])
