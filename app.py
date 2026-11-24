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
import characters  # noqa: E402
import remind  # noqa: E402
import store as st  # noqa: E402

KEY = "#fe00fe"          # 透明色键
PAPER_BG = "#ffffff"     # 纸窗背景（白，不再露紫色）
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
        self.inner = ""
        self.chat = None
        self.q = queue.Queue()

        # 上次选的形象：Q 版给桌面小人，原比例立绘给漫画页
        cid = characters.current(self.cfg)
        art.set_avatar(characters.avatar_path(cid) if cid else None)
        art.set_portrait(characters.portrait_path(cid) if cid else None)
        self.fit_chibi_size()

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
        self.root.configure(bg=PAPER_BG)

        self.zoom = 1.0          # 整页等比缩放系数（窗口拉大拉小时变）
        self.canvas = tk.Canvas(self.root, width=W, height=H, highlightthickness=0, bd=0,
                                bg=PAPER_BG, cursor="arrow")
        self.vbar = tk.Scrollbar(self.root, orient="vertical", command=self.canvas.yview)
        self.canvas.configure(yscrollcommand=self.vbar.set)
        self.canvas.pack(side="left", fill="both", expand=True)
        self.item = self.canvas.create_image(0, 0, anchor="nw")
        self.canvas.bind("<Configure>", self._on_resize)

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
        self.root.bind("<Alt-F4>", lambda e: self.quit())
        self.root.bind("<Map>", self._on_map)

        self.greet()
        self.draw(force=True)
        self.tick()

        # 每次启动都先站成小人；漫画页是点开才有的
        try:
            self.fit_chibi_size()
        except Exception:
            pass
        self.set_state("chibi")
        self.cfg["state"] = "chibi"

    # ------------------------------------------------------------ 渲染
    def draw(self, force=False):
        now = time.time()
        if not force and now - self.last_draw < 0.075:
            return
        self.last_draw = now
        if self.state == "paper":
            img = art.compose(expr=self.expr, pose=self.pose,
                              your_text=self.your_text,
                              reply=self.reply, reply_side="right", typing=self.typing,
                              breath=(0.0 if self.state == "paper" else self.breath_t),
                              blink=(0.0 if self.state == "paper" else self.blink),
                              editing=self.editing,
                              show_hint=not self.reply and not self.typing,
                              notes=self.notes(), reply_tag=self.reply_tag,
                              inner=self.inner,
                              user_name=self.cfg.get("name_user") or "你",
                              char_name=self.cfg.get("name_char") or "她")
            cw = max(200, self.canvas.winfo_width())
            ch = max(200, self.canvas.winfo_height())
            z = min(cw / float(art.W), ch / float(art.H))
            z = max(0.45, min(2.0, z))
            self.zoom = z
            tw, th = int(art.W * z), int(art.H * z)
            img = img.resize((tw, th), Image.LANCZOS)
            self.off_x = max(0, (cw - tw) // 2)
            self.off_y = max(0, (ch - th) // 2)
            self.canvas.coords(self.item, self.off_x, self.off_y)
            self.canvas.configure(scrollregion=(0, 0, max(cw, tw), max(ch, th)))
            need_bar = (art.H * z > ch + 1) or (art.W * z > cw + 1)
            if need_bar != getattr(self, "_bar_on", False):
                self._bar_on = need_bar
                try:
                    self.canvas.pack_forget()
                    if need_bar:
                        self.vbar.pack(side="right", fill="y")
                    else:
                        self.vbar.pack_forget()
                    self.canvas.pack(side="left", fill="both", expand=True)
                except Exception:
                    pass
        elif self.state == "chibi":
            img = art.render_chibi(self.expr, self.pose, self.breath_t, self.blink,
                                   w=self.cur_w, h=self.cur_h)
        else:  # bookmark
            img = self.bookmark_img()
        self.photo = ImageTk.PhotoImage(img)
        self.canvas.itemconfig(self.item, image=self.photo)

    def _name_hit(self, px, py):
        """双击画面上的名字就能改。"""
        spots = [("name_char", (24, 188, 132, 222))]
        for key, (x0, y0, x1, y1) in spots:
            if x0 <= px <= x1 and y0 <= py <= y1:
                return key
        return None

    def edit_name(self, key):
        from tkinter import simpledialog
        cur = self.cfg.get(key) or ("你" if key == "name_user" else "她")
        v = simpledialog.askstring("改名字", "叫什么呢？", initialvalue=cur, parent=self.root)
        if v is None:
            return
        v = v.strip()[:8]
        self.cfg[key] = v
        st.save_config(self.cfg)
        self.draw(force=True)

    def _on_resize(self, e=None):
        """窗口 resize / 最大化时，整页等比缩放，不拉伸。"""
        if self.state != "paper":
            return
        cw = max(200, self.canvas.winfo_width())
        ch = max(200, self.canvas.winfo_height())
        z = max(0.45, min(2.0, min(cw / float(art.W), ch / float(art.H))))
        if abs(z - getattr(self, "zoom", 1.0)) > 0.008:
            self.draw(force=True)

    def _zoom_box(self, box):
        z, ox, oy = getattr(self, "zoom", 1.0), getattr(self, "off_x", 0), getattr(self, "off_y", 0)
        return tuple(int(v * z + (ox if i % 2 == 0 else oy)) for i, v in enumerate(box))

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
    HOLD_MS = 260      # 已废弃：现在按下即可拖，不再需要长按
    MOVE_TOL = 3       # 按住期间挪动超过这个距离才算拖动（区分单击/双击）

    def _clamp(self, x, y, w, h):
        """把窗口整个收进屏幕内（原来留 80px 余量，754 高的纸窗会被推到大半截出屏）。"""
        sw = self.root.winfo_screenwidth()
        sh = self.root.winfo_screenheight()
        x = max(0, min(int(x), max(0, sw - int(w))))
        y = max(0, min(int(y), max(0, sh - int(h))))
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
            # 小人 / 书签：按下就能拖，不用长按（原来要按住 260ms，手感像坏了）
            self.dragging = True
            try:
                self.canvas.configure(cursor="fleur")
            except Exception:
                pass
            return

        z = getattr(self, "zoom", 1.0) or 1.0
        px = (e.x - getattr(self, "off_x", 0)) / z
        py = (e.y - getattr(self, "off_y", 0)) / z
        if py < 30:
            if 396 <= px < 448:
                self.touch()
                self.open_settings()
                return
            if 448 <= px < 496:
                self.touch()
                self.open_outfit()
                return
            if 496 <= px <= 546:
                self.touch()
                self.open_memory()
                return
            self.drag_start = (e.x_root, e.y_root)
            self.win_start = (self.root.winfo_x(), self.root.winfo_y())
            return
        self.touch()
        nk = self._name_hit(px, py)
        if nk:
            self.edit_name(nk)
            return
        bx0, by0, bx1, by1 = self._zoom_box(art.P_YOU)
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
                return
            if abs(e.x_root - self.press_root[0]) <= self.MOVE_TOL and \
                    abs(e.y_root - self.press_root[1]) <= self.MOVE_TOL:
                return
            self.press_moved = True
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

    def apply_character(self, cid):
        """切换当前形象（None = 回到内置立绘）。"""
        self.cfg["character"] = cid
        st.save_config(self.cfg)
        ok = art.set_avatar(characters.avatar_path(cid) if cid else None)
        art.set_portrait(characters.portrait_path(cid) if cid else None)
        self.fit_chibi_size()
        self.draw(force=True)
        return ok

    def open_characters(self):
        try:
            import creator
        except Exception as e:
            messagebox.showerror("形象库打不开", "%s: %s" % (type(e).__name__, e))
            return
        win = getattr(self, "_char_win", None)
        if win is not None and win.winfo_exists():
            win.lift()
            win.focus_force()
            return
        self._char_win = creator.CharacterWindow(self)

    def on_menu(self, e):
        m = tk.Menu(self.root, tearoff=0)
        m.add_command(label="说话", command=self.start_edit)
        m.add_command(label="最小化（收进任务栏）", command=self.minimize)
        m.add_separator()
        if not hasattr(self, "remind_var"):
            self.remind_var = tk.BooleanVar(value=bool(self.cfg.get("remind", True)))
        m.add_checkbutton(label="按时提醒我喝水 / 起来走走", variable=self.remind_var,
                          command=self.toggle_remind)
        m.add_separator()
        m.add_command(label="形象库…（上传图片生成）", command=self.open_characters)
        m.add_command(label="设置…", command=self.open_settings)
        m.add_command(label="记忆…", command=self.open_memory)
        m.add_separator()
        m.add_command(label="收成小人", command=lambda: self.set_state("chibi"))
        m.add_command(label="贴到边上", command=lambda: self.set_state("bookmark"))
        m.add_separator()
        m.add_command(label="退出", command=self.confirm_quit)
        try:
            m.tk_popup(e.x_root, e.y_root)
        finally:
            m.grab_release()

    SIZES = {"paper": (int(art.W * 0.84), int(art.H * 0.84)), "chibi": (176, 372), "bookmark": (96, 210)}
    CHIBI_H = 232      # 小人高度（原来 372 太大只）

    def fit_chibi_size(self):
        """小人窗按形象的实际比例调宽，避免人被压成一小坨或左右裁掉。"""
        a = art.avatar_aspect()
        h = self.CHIBI_H
        if a:
            w = int(round(h * a))
            w = max(80, min(250, w))
        else:
            w = int(round(h * 0.47))
        self.SIZES["chibi"] = (w, h)
        if getattr(self, "state", None) == "chibi" and hasattr(self, "cur_w"):
            self.set_state("chibi")

    def set_state(self, state):
        # 切形态时让「底边中点」不动，纸窗不会跳走
        bcx = self.pos[0] + self.cur_w / 2
        bby = self.pos[1] + self.cur_h

        self.state = state
        self.cancel_edit()
        w, h = self.SIZES[state]
        self.cur_w, self.cur_h = w, h

        if state == "paper":
            self.canvas.configure(width=w, height=h, bg=PAPER_BG)
            self.canvas.configure(scrollregion=(0, 0, w, h))
            x, y = bcx - w / 2, bby - h
        elif state == "chibi":
            try:
                self.vbar.pack_forget()
            except Exception:
                pass
            self.zoom = 1.0
            self.canvas.configure(width=w, height=h, bg=KEY)
            x, y = bcx - w / 2, bby - h
        else:  # bookmark
            try:
                self.vbar.pack_forget()
            except Exception:
                pass
            self.zoom = 1.0
            self.canvas.configure(width=w, height=h, bg=KEY)
            x, y = self.root.winfo_screenwidth() - w, bby - h

        self.pos = list(self._clamp(x, y, w, h))
        # 纸窗用系统标题栏（能最小化/关闭/Alt+F4）；小人形态才无边框
        self._apply_window(state, w, h)
        try:
            self.canvas.configure(cursor="arrow" if state == "paper" else "hand2")
        except Exception:
            pass
        self.draw(force=True)
        self._make_icon()
        self.root.after(600, self._selfshot)
        self._log_run("set_state")

    def _selfshot(self):
        """把窗口自己抓一遍存成 selfshot.png，用来判断「窗口里到底有没有画东西」。"""
        try:
            import ctypes
            from ctypes import wintypes
            hwnd = int(self.root.winfo_id())
            w, h = self.cur_w, self.cur_h
            u = ctypes.windll.user32
            g = ctypes.windll.gdi32
            hdc = u.GetWindowDC(hwnd)
            mdc = g.CreateCompatibleDC(hdc)
            bmp = g.CreateCompatibleBitmap(hdc, w, h)
            g.SelectObject(mdc, bmp)
            ok = u.PrintWindow(hwnd, mdc, 2)
            class BMI(ctypes.Structure):
                _fields_ = [("biSize", wintypes.DWORD), ("biWidth", ctypes.c_long),
                            ("biHeight", ctypes.c_long), ("biPlanes", wintypes.WORD),
                            ("biBitCount", wintypes.WORD), ("biCompression", wintypes.DWORD),
                            ("biSizeImage", wintypes.DWORD), ("biXPelsPerMeter", ctypes.c_long),
                            ("biYPelsPerMeter", ctypes.c_long), ("biClrUsed", wintypes.DWORD),
                            ("biClrImportant", wintypes.DWORD)]
            bi = BMI(); bi.biSize = ctypes.sizeof(BMI); bi.biWidth = w
            bi.biHeight = -h; bi.biPlanes = 1; bi.biBitCount = 32; bi.biCompression = 0
            buf = ctypes.create_string_buffer(w * h * 4)
            g.GetDIBits(mdc, bmp, 0, h, buf, ctypes.byref(bi), 0)
            from PIL import Image
            im = Image.frombuffer("RGBA", (w, h), buf, "raw", "BGRA", 0, 1).convert("RGB")
            p = os.path.join(os.path.dirname(os.path.abspath(__file__)), "selfshot.png")
            im.save(p)
            g.DeleteObject(bmp); g.DeleteDC(mdc); u.ReleaseDC(hwnd, hdc)
            self._log_run("selfshot ok=%s -> %s" % (ok, os.path.basename(p)))
            return True
        except Exception as e:
            self._log_run("selfshot fail %r" % (e,))
            return False
    def _log_run(self, note=""):
        """把 pid/形态/实际几何写进 runtime.log，方便排查「启动了却看不见」。"""
        try:
            self.root.update_idletasks()
            p = os.path.join(os.path.dirname(os.path.abspath(__file__)), "runtime.log")
            with open(p, "a", encoding="utf-8") as f:
                f.write("[%s] pid=%d state=%s win=%s canvas=%sx%s items=%d pos=%s screen=%dx%d %s\n" % (
                    time.strftime("%H:%M:%S"), os.getpid(), self.state,
                    self.root.geometry(), self.canvas.winfo_width(), self.canvas.winfo_height(),
                    len(self.canvas.find_all()), self.pos,
                    self.root.winfo_screenwidth(), self.root.winfo_screenheight(), note))
        except Exception:
            pass

    def _apply_window(self, state, w, h):
        """无边框 / 有标题栏 的切换必须 withdraw 再 deiconify，否则不生效。"""
        try:
            self.root.withdraw()
        except Exception:
            pass
        try:
            self.root.overrideredirect(state != "paper")
        except Exception:
            pass
        try:
            self.root.attributes("-topmost", True)
            self.root.attributes("-transparentcolor", "" if state == "paper" else KEY)
        except Exception:
            pass
        if state == "paper":
            try:
                self.root.title("漫画桌宠 v3")
                # 关掉漫画窗 = 收起漫画，人回到桌面；不是退出程序
                self.root.protocol("WM_DELETE_WINDOW", self.collapse_to_chibi)
            except Exception:
                pass
        self.root.geometry("%dx%d+%d+%d" % (w, h, self.pos[0], self.pos[1]))
        try:
            self.root.deiconify()
        except Exception:
            pass
        self._ensure_taskbar(state)

    def _make_icon(self):
        """把当前形象缩成 ico，任务栏/Alt+Tab 里能认出是她。"""
        try:
            from PIL import Image
            src = art.avatar_file() if hasattr(art, "avatar_file") else None
            if not src or not os.path.exists(src):
                return
            im = Image.open(src).convert("RGBA")
            im.thumbnail((64, 64), Image.LANCZOS)
            canvas = Image.new("RGBA", (64, 64), (0, 0, 0, 0))
            canvas.paste(im, ((64 - im.width) // 2, (64 - im.height) // 2), im)
            p = os.path.join(os.path.dirname(os.path.abspath(__file__)), "pet.ico")
            canvas.save(p, sizes=[(64, 64), (32, 32), (16, 16)])
            self.root.iconbitmap(p)
        except Exception:
            pass

    def _ensure_taskbar(self, state):
        """小人态是无边框窗口，默认不会出现在任务栏——用户找不到它。

        去掉 WS_EX_TOOLWINDOW、加上 WS_EX_APPWINDOW，再 withdraw/deiconify 刷新一次。
        """
        self.root.title("漫画桌宠 v3" if state == "paper" else "漫画桌宠 v3 · 桌面小人")
        # Tk 在映射窗口后会把 WS_EX_TOOLWINDOW 盖回去，所以必须延迟再改一次
        for _ms in (120, 350, 800, 1600, 3000):
            self.root.after(_ms, self._fix_taskbar)

    def _fix_taskbar(self):
        try:
            import ctypes
            u = ctypes.windll.user32
            child = int(self.root.winfo_id())
            hwnd = u.GetParent(child) or child   # 顶层窗口才有任务栏身份
            GWL_EXSTYLE = -20
            WS_EX_TOOLWINDOW = 0x00000080
            WS_EX_APPWINDOW = 0x00040000
            ex = u.GetWindowLongW(hwnd, GWL_EXSTYLE)
            want = (ex & ~WS_EX_TOOLWINDOW) | WS_EX_APPWINDOW
            if want != ex:
                u.SetWindowLongW(hwnd, GWL_EXSTYLE, want)
                # 只在第一次需要刷新任务栏时才隐藏/显示，后面几档只改样式
                if not getattr(self, "_taskbar_shown", False):
                    self._taskbar_shown = True
                    u.ShowWindow(hwnd, 0)
                    u.ShowWindow(hwnd, 5)
            self._log_run("taskbar ex=%s" % hex(u.GetWindowLongW(hwnd, GWL_EXSTYLE)))
        except Exception as e:
            self._log_run("taskbar fix fail %r" % (e,))

    # ------------------------------------------------------------ 说话
    def start_edit(self):
        if self.state != "paper":
            self.set_state("paper")
        if self.entry:
            self.entry.focus_set()
            return
        self.editing = True
        has_prev = bool(self.your_text)
        ex0, ey0, ex1, ey1 = self._zoom_box(art.you_entry_box(has_prev))
        self.entry = tk.Entry(self.canvas, font=("Microsoft YaHei", max(9, int(13 * self.zoom))),
                              relief="flat",
                              bg="#ffffff", fg="#1a161c", insertbackground="#1a161c",
                              highlightthickness=0)
        self.canvas.create_window(ex0, ey0, window=self.entry, anchor="nw",
                                  width=ex1 - ex0, height=ey1 - ey0)
        self.entry.focus_force()
        self.entry.icursor("end")
        self.root.after(60, self._refocus)
        self.entry.bind("<Return>", lambda e: self.send())
        self.entry.bind("<Escape>", lambda e: self.cancel_edit())
        self.draw(force=True)

    def _refocus(self):
        """窗口刚从任务栏/窗体切换回来时，焦点会丢，补一次。"""
        if self.entry is not None and self.editing:
            try:
                self.entry.focus_force()
            except Exception:
                pass

    def cancel_edit(self):
        if self.entry:
            self.entry.destroy()
            self.entry = None
        self.editing = False
        self.draw(force=True)

    def after_idle_edit(self):
        """发完一条后自动把输入框交还给用户（清空 + 重新聚焦）。"""
        if self.state != "paper":
            return
        self.editing = False
        self.root.after(90, self._reopen_entry)

    def _reopen_entry(self):
        if self.state != "paper":
            return
        if self.entry:
            self.entry.focus_set()
            return
        self.start_edit()
        if self.entry:
            self.entry.delete(0, "end")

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
        self.inner = ""
        self.typing = True
        self.expr = "think"
        self.store.add_message("user", text)
        self.remember(text)
        self.draw(force=True)
        self.ask(text)
        # 发完立刻回到可输入状态，不用再点一次
        self.after_idle_edit()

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
        self.inner = ai.inner_thought(self.your_text, self.reply, self.expr)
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
        win.geometry("420x430+%d+%d" % (self.pos[0] - 60, self.pos[1] + 90))
        rows = [("你的名字", "name_user"), ("她的名字", "name_char"),
                ("服务商", "provider"), ("接口地址", "base_url"), ("模型", "model"),
                ("API Key", "api_key"), ("温度", "temperature")]
        ents = {}
        for i, (label, key) in enumerate(rows):
            tk.Label(win, text=label, bg="#fcf9fb", fg="#5c545e",
                     font=("Microsoft YaHei", 9)).place(x=18, y=16 + i * 46)
            e = tk.Entry(win, font=("Consolas", 10), relief="solid", bd=1)
            e.insert(0, str(self.cfg.get(key, "")))
            e.place(x=88, y=14 + i * 46, width=300, height=26)
            ents[key] = e
        tip = tk.Label(win, text="Key 只存在本机 config.json，不会上传。", bg="#fcf9fb",
                       fg="#928a9c", font=("Microsoft YaHei", 8))
        tip.place(x=18, y=344)

        def save():
            for key, e in ents.items():
                v = e.get().strip()
                self.cfg[key] = float(v) if key == "temperature" and v else v
            st.save_config(self.cfg)
            win.destroy()
            self.draw(force=True)
            messagebox.showinfo("漫画桌宠", "已保存。下一句就用新配置。", parent=self.root)

        tk.Button(win, text="保存", command=save, bg="#d61e7a", fg="white", relief="flat",
                  font=("Microsoft YaHei", 10)).place(x=270, y=378, width=120, height=30)
        tk.Button(win, text="取消", command=win.destroy, relief="flat",
                  font=("Microsoft YaHei", 10)).place(x=180, y=378, width=80, height=30)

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

    def _on_map(self, e=None):
        """从任务栏还原时，把「总在最前」重新打开，并回到最小化前的形态。"""
        if getattr(e, "widget", None) is not self.root:
            return
        try:
            self.root.attributes("-topmost", True)
        except Exception:
            pass
        back = getattr(self, "_minimized_from", None)
        if back and self.state != back:
            self._minimized_from = None
            self.root.after(30, lambda: self.set_state(back))

    def minimize(self):
        """最小化到任务栏（无边框的小人形态没有标题栏，先切回纸窗再最小化）。"""
        self._minimized_from = self.state
        if self.state != "paper":
            self.set_state("paper")
        try:
            self.root.attributes("-topmost", False)
            self.root.iconify()
        except Exception:
            pass

    def collapse_to_chibi(self):
        """漫画窗口被关掉：不退出，收起漫画，小人回到桌面。"""
        try:
            self.cfg["state"] = "chibi"
            st.save_config(self.cfg)
        except Exception:
            pass
        self.set_state("chibi")

    def confirm_quit(self):
        try:
            if not messagebox.askyesno("退出", "要关掉桌宠吗？关掉后桌面上就没有她了。"):
                return
        except Exception:
            pass
        self.quit()

    def quit(self):
        try:
            self.cfg["state"] = self.state
            st.save_config(self.cfg)
        except Exception:
            pass
        self.root.destroy()

    def run(self):
        self.root.mainloop()


def _boot_log(msg):
    try:
        p = os.path.join(os.path.dirname(os.path.abspath(__file__)), "runtime.log")
        with open(p, "a", encoding="utf-8") as f:
            f.write("[%s] pid=%d BOOT %s\n" % (time.strftime("%H:%M:%S"), os.getpid(), msg))
    except Exception:
        pass


_LOCK_SOCK = None


def _first_instance():
    """同一时间只允许一个桌宠。

    原来用 CreateMutexW + GetLastError 判断，但 ctypes 调用会清掉 last error，
    结果两个实例都能起来（叠在一起，看起来像「没打开」）。
    改成抢本地端口：抢到就是唯一实例，进程退出时系统自动释放。
    """
    global _LOCK_SOCK
    try:
        import socket
        s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 0)
        s.bind(("127.0.0.1", 49731))
        s.listen(1)
        _LOCK_SOCK = s
        return True
    except OSError:
        return False
    except Exception:
        return True


def main():
    _boot_log("main() entered")
    if not _first_instance():
        _boot_log("another instance is running -> exit")
        try:
            import tkinter.messagebox as mb
            mb.showinfo("漫画桌宠", "桌宠已经在运行了，看右下角～")
        except Exception:
            pass
        return
    try:
        Pet().run()
    except Exception:
        import traceback
        tb = traceback.format_exc()
        try:
            with open(os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                   "error.log"), "w", encoding="utf-8") as f:
                f.write(tb)
        except Exception:
            pass
        try:
            import tkinter.messagebox as mb
            mb.showerror("桌宠启动失败", tb[-1200:])
        except Exception:
            pass
        raise


if __name__ == "__main__":
    main()







