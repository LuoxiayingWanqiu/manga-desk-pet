# -*- coding: utf-8 -*-
"""交互测试：小人态双击进纸窗、长按拖动、单击不动作。"""
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import app as A  # noqa: E402


class E(object):
    def __init__(self, xr, yr, x=10, y=10):
        self.x_root = xr
        self.y_root = yr
        self.x = x
        self.y = y


def pump(p, sec):
    end = time.time() + sec
    while time.time() < end:
        p.root.update()
        time.sleep(0.01)


def main():
    p = A.Pet()
    p.set_state("chibi")
    pump(p, 0.15)
    x0, y0 = p.root.winfo_x(), p.root.winfo_y()
    cx, cy = x0 + 60, y0 + 120

    # ① 单击（按下即抬起）：不该换状态
    p.on_press(E(cx, cy))
    pump(p, 0.05)
    p.on_release(E(cx, cy))
    assert p.state == "chibi", p.state
    print("click: stays chibi")

    # ② 双击：进纸窗
    p.on_press(E(cx, cy))
    p.on_double(E(cx, cy))
    p.on_release(E(cx, cy))
    pump(p, 0.1)
    assert p.state == "paper", p.state
    print("double: -> paper")

    # ③ 长按 300ms 再移动：应该拖动，且松手后位置变了
    p.set_state("chibi")
    pump(p, 0.1)
    x0, y0 = p.root.winfo_x(), p.root.winfo_y()
    cx, cy = x0 + 60, y0 + 120
    p.on_press(E(cx, cy))
    pump(p, 0.35)
    assert p.dragging, "should be dragging after hold"
    p.on_drag(E(cx - 120, cy - 60))
    p.on_release(E(cx - 120, cy - 60))
    pump(p, 0.1)
    nx, ny = p.root.winfo_x(), p.root.winfo_y()
    assert (nx, ny) != (x0, y0), ((x0, y0), (nx, ny))
    print("hold+drag: moved to", nx, ny)
    assert p.cfg.get("pos") == [nx + 176 // 2 - A.W // 2, ny + 372 - A.H] or \
        abs(p.cfg.get("pos", [0])[0] - (nx + 88 - A.W // 2)) <= 1
    print("pos saved:", p.cfg.get("pos"))

    # ④ 快速移动（没长按）：不拖动
    x0, y0 = p.root.winfo_x(), p.root.winfo_y()
    cx, cy = x0 + 60, y0 + 120
    p.on_press(E(cx, cy))
    p.on_drag(E(cx - 200, cy - 100))
    pump(p, 0.35)
    p.on_release(E(cx - 200, cy - 100))
    assert not p.dragging
    assert (p.root.winfo_x(), p.root.winfo_y()) == (x0, y0), "quick swipe must not move"
    print("quick swipe: no move")

    p.root.destroy()
    print("INTERACT OK")


if __name__ == "__main__":
    main()
