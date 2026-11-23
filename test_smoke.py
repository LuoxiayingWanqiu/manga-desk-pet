# -*- coding: utf-8 -*-
"""最小自测：不连网、不弹窗，跑一遍三态与一次本地回复。"""
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import app  # noqa: E402

p = app.Pet()
for _ in range(6):
    p.root.update()
    time.sleep(0.02)

# 1) 三种状态能切
for state in ("chibi", "bookmark", "paper"):
    p.set_state(state)
    p.root.update()
assert p.state == "paper"

# 2) 就地输入 + 发送（没配 Key → 本地台词）
p.start_edit()
p.root.update()
p.entry.insert(0, "今天实验又崩了，好累")
p.send()
for _ in range(120):
    p.root.update()
    time.sleep(0.03)
    if not p.typing and p.reply:
        break
assert p.reply, "没有回复"
print("reply:", p.reply)
print("emotion:", p.expr)

# 3) 记忆与消息落库
print("messages:", p.store.count_messages())
print("memories:", [t for t, _ in p.store.memories(3)])

# 4) 提醒能落在窗口里
p.set_state("chibi")
p.show_reminder("water", "我倒了杯水，你也来一口？")
p.root.update()
assert p.state == "paper", "提醒时应该回到纸窗"
assert "水" in p.reply
assert p.pending_key == "water"
p.touch()
assert p.pending_key is None

# 5) 设置/记忆面板能开
p.open_settings()
p.root.update()
p.open_memory()
p.root.update()
for w in list(p.root.children.values()):
    if w.winfo_class() == "Toplevel":
        w.destroy()
p.root.update()

p.root.destroy()
print("SMOKE OK")
