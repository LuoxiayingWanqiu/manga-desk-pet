# -*- coding: utf-8 -*-
"""MangaDesk 桌宠主程序（Python + tkinter + Pillow）。

三态：小人 / 纸窗 / 书签。纸窗里点自己的气泡就地说话。
运行：python app.py
"""
import os
import queue
import sys
import time
import tkinter as tk
from tkinter import messagebox

from PIL import Image, ImageDraw, ImageTk

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ai  # noqa: E402
import art  # noqa: E402
import remind  # noqa: E402
import store as st  # noqa: E402

KEY = "#fe00fe"          # 透明色键
SCALE = 0.92             # 纸窗缩放（小屏可改 0.8）

W = int(art.W * SCALE)
H = int(art.H * SCALE)


def _sc(box):
    return tuple(int(v * SCALE) for v in box)


class Pet:
    def __init__(self):
        self.cfg = st.load_config()
        self.store = st.Store()
        self._msg_count = 0
        self._mem_count = 0
        self.reminders = remind.Reminder(enabled=bool(self.cfg.get("remind", True)))
        self.last_active = time.time()
        self._last_poll = 0.0
        self.pending_key = None
        self.reply_tag = ""
        self.chat = None
        self.q = queue.Queue()

        self.state = "paper"
        self.cur_w, self.cur_h = W, H
        self.expr = "neutral"
        self.pose = "stand"
        self.your_text = ""
        self.reply = ""
        self.typing = False
        self.editing = False
        self.breath_t = 0.0
        self.blink = 0.0
        self.next_blink = time.time() + 3.5
        self.last_draw = 0.0

        self.root = tk.Tk()
        self.root.title("MangaDesk")
        self.root.overrideredirect(True)
        self.root.attributes("-topmost", True)
        self.root.configure(bg=KEY)

        self.canvas = tk.Canvas(self.root, width=W, height=H, highlightthickness=0, bd=0,
                                bg=KEY, cursor="arrow")
        self.canvas.pack()
        self.item = self.canvas.create_image(0, 0, anchor="nw")

        self.entry = None
        self.drag_start = None
        self.win_start = (0, 0)
        self.press_root = (0, 0)
        self.grab_dx = 0
        self.grab_dy = 0
        self.press_moved = False
        self.dragging = False
        self.hold_job = None

        sw = self.root.winfo_screenwidth()
        sh = self.root.winfo_screenheight()
        p = self.cfg.get("pos")
        if isinstance(p, list) and len(p) == 2:
            self.pos = [int(p[0]), int(p[1])]
        else:
            self.pos = [sw - W - 48, sh - H - 80]
        self.pos = list(self._clamp(self.pos[0], self.pos[1], W, H))
        self.root.geometry("%dx%d+%d+%d" % (W, H, self.pos[0], self.pos[1]))

        self.canvas.bind("<Button-1>", self.on_press)
        self.canvas.bind("<B1-Motion>", self.on_drag)
        self.canvas.bind("<ButtonRelease-1>", self.on_release)
        self.canvas.bind("<Button-3>", self.on_menu)
        self.canvas.bind("<Double-Button-1>", self.on_double)
        self.canvas.bind("<Button-2>", self.on_menu)

        self.greet()
        self.draw(force=True)
        self.tick()

    # ------------------------------------------------------------ 渲染
    def draw(self, force=False):
        now = time.time()
        if not force and now - self.last_draw < 0.075:
            return
        self.last_draw = now
        if self.state == "paper":
            img = art.compose(expr=self.expr, pose=self.pose, your_text=self.your_text,
                              reply=self.reply, reply_side="right", typing=self.typing,
                              breath=self.breath_t, blink=self.blink, editing=self.editing,
                              show_hint=not self.reply and not self.typing,
                              notes=self.notes(), reply_tag=self.reply_tag)
            img = img.resize((W, H), Image.LANCZOS)
        elif self.state == "chibi":
            img = art.render_chibi(self.expr, self.pose, self.breath_t, self.blink,
                                   w=self.cur_w, h=self.cur_h)
        else:  # bookmark
            img = self.bookmark_img()
        self.photo = ImageTk.PhotoImage(img)
        self.canvas.itemconfig(self.item, image=self.photo)

    def notes(self):
        """旁白格：她记得多少、聊过几次；空闲时再补一句提示。"""
        n = self._msg_count
        m = self._mem_count
        line1 = "第 %d 次对话" % n if n else "第一次见面"
        line2 = "她记得 %d 件事" % m if m else "她还什么都不记得"
        out = [line1, line2]
        if not self.reply and not self.typing:
            out.append("点上面那一格，跟她说话")
        return out

    def bookmark_img(self):
        w, h = self.cur_w, self.cur_h
        img = Image.new("RGBA", (w, h), KEY)
        d = ImageDraw.Draw(img)
        d.rounded_rectangle([2, 2, w - 2, h - 2], radius=14, fill=(252, 249, 251),
                            outline=art.INK, width=2)
        d.rectangle([w - 8, 18, w - 3, h - 18], fill=art.PINK_DEEP)
        head = art.sprite("head", 106)
        if head is not None:
            head = art.hard_alpha(head)
            img.alpha_composite(head, (int((w - 10 - head.width) / 2), 52))
        else:
            img.alpha_composite(art.render_chibi(self.expr, self.pose, self.breath_t,
                                                 self.blink, 90, 150),
                                (int(w / 2 - 45), 40))
        return img

    def show_reminder(self, key, text):
        """她走过来，说一句，然后就站在那儿等你理她。"""
        if self.state != "paper":
            self.set_state("paper")
        self.cancel_edit()
        self.typing = False
        self.reply = text
        self.expr = {"sleep": "sleepy", "comfort": "think", "sit": "smile"}.get(key, "smile")
        self.pending_key = key
        self.reply_tag = "提醒"
        self.draw(force=True)
        try:
            self.root.bell()
        except Exception:
            pass

    def toggle_remind(self):
        on = bool(self.remind_var.get())
        self.reminders.enabled = on
        self.cfg["remind"] = on
        st.save_config(self.cfg)

    def touch(self):
        """有人理她了：重置久坐计时、消掉待回应的提醒。"""
        self.last_active = time.time()
        if self.pending_key:
            self.reminders.ack(self.pending_key)
            self.pending_key = None

    def tick(self):
        self.breath_t = (self.breath_t + 0.045) % 6.28
        now = time.time()
        if now > self.next_blink:
            self.blink = 1.0
            self.next_blink = now + 2.6 + (now % 3)
        elif self.blink > 0:
            self.blink = max(0.0, self.blink - 0.22)
        try:
            while True:
                kind, payload = self.q.get_nowait()
                self.on_event(kind, payload)
        except queue.Empty:
            pass

        if now - self._last_poll > 2.0:
            self._last_poll = now
            hit = self.reminders.poll(last_active=self.last_active, now=now)
            if hit:
                self.show_reminder(*hit)

        self.draw()
        self.root.after(70, self.tick)

    # ------------------------------------------------------------ 交互
    HOLD_MS = 260      # 小人 / 书签态：按住多久算「长按拖动」
    MOVE_TOL = 6       # 按住期间挪动超过这个距离，就不算长按了

    def _clamp(self, x, y, w, h):
        sw = self.root.winfo_screenwidth()
        sh = self.root.winfo_screenheight()
        x = max(80 - w, min(int(x), sw - 80))
        y = max(0, min(int(y), sh - 80))
        return x, y

    def _save_pos(self):
        """记住位置：一律换算成纸窗左上角，重启后还回到原处。"""
        x = self.pos[0] + self.cur_w / 2 - W / 2
        y = self.pos[1] + self.cur_h - H
        self.cfg["pos"] = [int(x), int(y)]
        st.save_config(self.cfg)

    def on_press(self, e):
        self.press_root = (e.x_root, e.y_root)
        self.grab_dx = e.x_root - self.root.winfo_x()
        self.grab_dy = e.y_root - self.root.winfo_y()
        self.press_moved = False
        self.dragging = False
        self.hold_job = None

        if self.state in ("chibi", "bookmark"):
            # 小人 / 书签：先按着；260ms 后还在原地，才进入拖动
            self.hold_job = self.root.after(self.HOLD_MS, self.start_hold)
            return

        if e.y < 30 * SCALE:
            x = e.x / SCALE
            if 396 <= x < 448:
                self.touch()
                self.open_settings()
                return
            if 448 <= x < 496:
                self.touch()
                self.open_outfit()
                return
            if 496 <= x <= 546:
                self.touch()
                self.open_memory()
                return
            self.drag_start = (e.x_root, e.y_root)
            self.win_start = (self.root.winfo_x(), self.root.winfo_y())
            return
        self.touch()
        bx0, by0, bx1, by1 = _sc(art.P_YOU)
        if bx0 <= e.x <= bx1 and by0 <= e.y <= by1:
            self.start_edit()

    def start_hold(self):
        """长按到点：光标变十字，接下来鼠标动哪儿她跟到哪儿。"""
        self.hold_job = None
        if self.press_moved or self.state not in ("chibi", "bookmark"):
            return
        self.dragging = True
        try:
            self.canvas.configure(cursor="fleur")
        except Exception:
            pass

    def on_drag(self, e):
        if self.state in ("chibi", "bookmark"):
            if not self.dragging:
                if abs(e.x_root - self.press_root[0]) > self.MOVE_TOL or \
                        abs(e.y_root - self.press_root[1]) > self.MOVE_TOL:
                    self.press_moved = True
                    if self.hold_job:
                        self.root.after_cancel(self.hold_job)
                        self.hold_job = None
                return
            self.pos = list(self._clamp(e.x_root - self.grab_dx, e.y_root - self.grab_dy,
                                        self.cur_w, self.cur_h))
            self.root.geometry("+%d+%d" % (self.pos[0], self.pos[1]))
            return

        if not self.drag_start:
            return
        dx = e.x_root - self.drag_start[0]
        dy = e.y_root - self.drag_start[1]
        self.pos = list(self._clamp(self.win_start[0] + dx, self.win_start[1] + dy,
                                    self.cur_w, self.cur_h))
        self.root.geometry("+%d+%d" % (self.pos[0], self.pos[1]))

    def on_release(self, e):
        if self.hold_job:
            self.root.after_cancel(self.hold_job)
            self.hold_job = None
        if self.dragging:
            self.dragging = False
            try:
                self.canvas.configure(cursor="arrow" if self.state == "paper" else "hand2")
            except Exception:
                pass
            self._save_pos()
            return
        if self.drag_start:
            self.drag_start = None
            self._save_pos()

    def on_double(self, e):
        if self.state in ("chibi", "bookmark"):
            if self.hold_job:
                self.root.after_cancel(self.hold_job)
                self.hold_job = None
            self.dragging = False
            self.press_moved = True
            try:
                self.canvas.configure(cursor="arrow")
            except Exception:
                pass
            self.set_state("paper")
            return
        if self.state == "paper" and e.y < art.TITLE_H * SCALE:
            self.set_state("chibi")

    def on_menu(self, e):
        m = tk.Menu(self.root, tearoff=0)
        m.add_command(label="说话", command=self.start_edit)
        if not hasattr(self, "remind_var"):
            self.remind_var = tk.BooleanVar(value=bool(self.cfg.get("remind", True)))
        m.add_checkbutton(label="按时提醒我喝水 / 起来走走", variable=self.remind_var,
                          command=self.toggle_remind)
        m.add_command(label="设置…", command=self.open_settings)
        m.add_command(label="记忆…", command=self.open_memory)
        m.add_separator()
        m.add_command(label="收成小人", command=lambda: self.set_state("chibi"))
        m.add_command(label="贴到边上", command=lambda: self.set_state("bookmark"))
        m.add_separator()
        m.add_command(label="退出", command=self.quit)
        try:
            m.tk_popup(e.x_root, e.y_root)
        finally:
            m.grab_release()

    SIZES = {"paper": (W, H), "chibi": (212, 372), "bookmark": (96, 210)}

    def set_state(self, state):
        # 切形态时让「底边中点」不动，纸窗不会跳走
        bcx = self.pos[0] + self.cur_w / 2
        bby = self.pos[1] + self.cur_h

        self.state = state
        self.cancel_edit()
        w, h = self.SIZES[state]
        self.cur_w, self.cur_h = w, h

        if state == "paper":
            self.root.attributes("-transparentcolor", "")
            self.canvas.configure(width=w, height=h, bg="#fcf9fb")
            x, y = bcx - w / 2, bby - h
        elif state == "chibi":
            self.root.attributes("-transparentcolor", KEY)
            self.canvas.configure(width=w, height=h, bg=KEY)
            x, y = bcx - w / 2, bby - h
        else:  # bookmark
            self.root.attributes("-transparentcolor", KEY)
            self.canvas.configure(width=w, height=h, bg=KEY)
            x, y = self.root.winfo_screenwidth() - w, bby - h

        self.pos = list(self._clamp(x, y, w, h))
        self.root.geometry("%dx%d+%d+%d" % (w, h, self.pos[0], self.pos[1]))
        try:
            self.canvas.configure(cursor="arrow" if state == "paper" else "hand2")
        except Exception:
            pass
        self.draw(force=True)

    # ------------------------------------------------------------ 说话
    def start_edit(self):
        if self.state != "paper":
            self.set_state("paper")
        if self.entry:
            self.entry.focus_set()
            return
        self.editing = True
        bx0, by0, bx1, by1 = _sc(art.P_YOU)
        self.entry = tk.Entry(self.canvas, font=("Microsoft YaHei", 13), relief="flat",
                              bg="#fdf1f7", fg="#1a161c", insertbackground="#1a161c",
                              highlightthickness=0)
        self.canvas.create_window(bx0 + 108, by0 + 22, window=self.entry, anchor="nw",
                                  width=bx1 - bx0 - 124, height=by1 - by0 - 46)
        self.entry.insert(0, self.your_text)
        self.entry.focus_set()
        self.entry.select_range(0, "end")
        self.entry.bind("<Return>", lambda e: self.send())
        self.entry.bind("<Escape>", lambda e: self.cancel_edit())
        self.draw(force=True)

    def cancel_edit(self):
        if self.entry:
            self.entry.destroy()
            self.entry = None
        self.editing = False
        self.draw(force=True)

    def send(self):
        if not self.entry:
            return
        text = self.entry.get().strip()
        self.entry.destroy()
        self.entry = None
        self.editing = False
        if not text:
            self.draw(force=True)
            return
        self.touch()
        self.your_text = text
        self.reply = ""
        self.reply_tag = ""
        self.typing = True
        self.expr = "think"
        self.store.add_message("user", text)
        self.remember(text)
        self.draw(force=True)
        self.ask(text)

    def ask(self, text):
        msgs = ai.build_messages(self.cfg, self.store, text)
        self.chat = ai.Chat(self.cfg)

        def on_delta(d):
            self.q.put(("delta", d))

        def on_done():
            self.q.put(("done", None))

        def on_error(err):
            self.q.put(("error", err))

        self.chat.run(msgs, on_delta, on_done, on_error)

    def on_event(self, kind, payload):
        if kind == "delta":
            self.reply += payload
            self.draw()
        elif kind == "done":
            self.finish_reply()
        elif kind == "error":
            if payload == "NO_KEY":
                self.reply = ""
                self.typing = False
                r = ai.local_reply(self.your_text)
                self.type_local(r)
            else:
                self.reply = "（连不上模型：%s）" % payload
                self.typing = False
                self.expr = "sad"
                self.store.add_message("assistant", self.reply, "sad")
                self.draw(force=True)

    def type_local(self, text):
        """没配 Key 时，本地台词也走一遍打字机，保证观感一致。"""
        self.expr = "think"
        self.typing = True
        self.reply = ""

        def step(i=0):
            if i >= len(text):
                self.finish_reply()
                return
            self.reply = text[: i + 1]
            self.draw()
            self.root.after(38, lambda: step(i + 1))

        step()

    def refresh_counts(self):
        try:
            self._msg_count = self.store.count_messages()
            self._mem_count = len(self.store.memories(200))
        except Exception:
            self._msg_count = getattr(self, "_msg_count", 0)
            self._mem_count = getattr(self, "_mem_count", 0)

    def finish_reply(self):
        self.typing = False
        self.reply = self.reply.strip()
        if not self.reply:
            self.reply = "……"
        self.expr = ai.guess_emotion(self.reply)
        self.store.add_message("assistant", self.reply, self.expr)
        self.refresh_counts()
        self.draw(force=True)

    def remember(self, text):
        marks = ("我叫", "我是", "我在", "我住", "我喜欢", "我讨厌", "明天", "记得", "生日")
        if any(m in text for m in marks) and 4 <= len(text) <= 60:
            self.store.add_memory(text, "auto")

    def greet(self):
        self.refresh_counts()
        n = self.store.count_messages()
        if n == 0:
            self.reply = "第一次见。最上面那一格是我给你留的位置，点一下就能说话。"
            self.expr = "smile"
        else:
            mem = self.store.memories(1)
            self.reply = "你回来啦。" + ("上次你提过：" + mem[0][0][:14] if mem else "")
            self.expr = "smile"
        self.typing = False

    # ------------------------------------------------------------ 窗口
    def open_settings(self):
        win = tk.Toplevel(self.root)
        win.title("设置")
        win.configure(bg="#fcf9fb")
        win.attributes("-topmost", True)
        win.geometry("420x330+%d+%d" % (self.pos[0] - 60, self.pos[1] + 90))
        rows = [("服务商", "provider"), ("接口地址", "base_url"), ("模型", "model"),
                ("API Key", "api_key"), ("温度", "temperature")]
        ents = {}
        for i, (label, key) in enumerate(rows):
            tk.Label(win, text=label, bg="#fcf9fb", fg="#5c545e",
                     font=("Microsoft YaHei", 9)).place(x=18, y=16 + i * 48)
            e = tk.Entry(win, font=("Consolas", 10), relief="solid", bd=1)
            e.insert(0, str(self.cfg.get(key, "")))
            e.place(x=88, y=14 + i * 48, width=300, height=26)
            ents[key] = e
        tip = tk.Label(win, text="Key 只存在本机 config.json，不会上传。", bg="#fcf9fb",
                       fg="#928a9c", font=("Microsoft YaHei", 8))
        tip.place(x=18, y=252)

        def save():
            for key, e in ents.items():
                v = e.get().strip()
                self.cfg[key] = float(v) if key == "temperature" and v else v
            st.save_config(self.cfg)
            win.destroy()
            messagebox.showinfo("漫画桌宠", "已保存。下一句就用新配置。", parent=self.root)

        tk.Button(win, text="保存", command=save, bg="#d61e7a", fg="white", relief="flat",
                  font=("Microsoft YaHei", 10)).place(x=270, y=286, width=120, height=30)
        tk.Button(win, text="取消", command=win.destroy, relief="flat",
                  font=("Microsoft YaHei", 10)).place(x=180, y=286, width=80, height=30)

    def open_outfit(self):
        msg = ("现在用的是参考图里抠出来的立绘。\n"
               "想做换装，把新的立绘放进 sprites/，再改 make_sprite.py 的 jobs 就行。")
        messagebox.showinfo("换装", msg, parent=self.root)

    def open_memory(self):
        win = tk.Toplevel(self.root)
        win.title("记忆")
        win.configure(bg="#fcf9fb")
        win.attributes("-topmost", True)
        win.geometry("420x420+%d+%d" % (self.pos[0] - 60, self.pos[1] + 60))
        tk.Label(win, text="她记得的事", bg="#fcf9fb", fg="#1a161c",
                 font=("Microsoft YaHei", 11, "bold")).place(x=18, y=14)
        box = tk.Listbox(win, font=("Microsoft YaHei", 9), relief="flat", bg="#fdf7fa",
                         selectbackground="#f7a8c8")
        box.place(x=18, y=44, width=384, height=300)
        for text, tags in self.store.memories(50):
            box.insert("end", "· " + text)
        if box.size() == 0:
            box.insert("end", "（还没有。你跟她说点什么，我就记住了。）")

        def clear():
            if messagebox.askyesno("漫画桌宠", "清空全部对话与记忆？", parent=win):
                self.store.clear()
                box.delete(0, "end")
                box.insert("end", "（已清空）")

        tk.Button(win, text="清空", command=clear, relief="flat",
                  font=("Microsoft YaHei", 9)).place(x=18, y=356, width=80, height=28)
        tk.Button(win, text="关闭", command=win.destroy, relief="flat",
                  font=("Microsoft YaHei", 9)).place(x=320, y=356, width=82, height=28)

    def quit(self):
        try:
            st.save_config(self.cfg)
        except Exception:
            pass
        self.root.destroy()

    def run(self):
        self.root.mainloop()


def main():
    Pet().run()


if __name__ == "__main__":
    main()
