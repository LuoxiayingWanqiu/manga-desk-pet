# -*- coding: utf-8 -*-
"""真机截图：把桌宠放到桌面上，抓全屏，确认透明与位置。"""
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import app as A  # noqa: E402
from PIL import ImageGrab  # noqa: E402


def pump(p, sec):
    end = time.time() + sec
    while time.time() < end:
        p.root.update()
        time.sleep(0.01)


p = A.Pet()
p.set_state("chibi")
pump(p, 0.6)
img = ImageGrab.grab()
img.save(os.path.join(os.path.dirname(os.path.abspath(__file__)), "preview", "desktop-live.png"))
print("shot", img.size)
p.root.destroy()
