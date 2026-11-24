# -*- coding: utf-8 -*-
"""「形象库」窗口：上传一张图 → 调千问生成 Q 版 → 抠图 → 存本地 → 立刻换成桌宠。

入口：桌宠右键菜单 →「形象库…」
"""
import os
import queue
import threading
import tkinter as tk
from tkinter import filedialog, messagebox

from PIL import Image, ImageDraw, ImageTk

import characters
import proportions
import qwen

BG = "#1b1a20"
CARD = "#26242e"
TXT = "#f2eef5"
DIM = "#9a94a8"
ACCENT = "#ff4fa3"
OK = "#42d392"
BAD = "#ff6b6b"

PREV_W, PREV_H = 300, 400


def checker(w, h, s=12):
    img = Image.new("RGB", (w, h), (58, 56, 66))
    d = ImageDraw.Draw(img)
    for y in range(0, h, s):
        for x in range(0, w, s):
            if (x // s + y // s) % 2 == 0:
                d.rectangle([x, y, x + s - 1, y + s - 1], fill=(72, 70, 82))
    return img


class CharacterWindow(tk.Toplevel):
    def __init__(self, pet):
        super().__init__(pet.root)
        self.pet = pet
        self.title("形象库 · 上传一张图，生成你的桌宠")
        self.geometry("820x600")
        self.minsize(760, 560)
        self.configure(bg=BG)
        self.attributes("-topmost", True)

        self.src_path = None
        self.preview_pil = None      # 当前预览（RGBA）
        self.raw_bytes = None
        self.last_saved = None
        self.busy = False
        self.q = queue.Queue()

        self._build()
        self._refresh_list()
        self.after(120, self._poll)

    # ------------------------------------------------------------ UI
    def _build(self):
        left = tk.Frame(self, bg=BG)
        left.pack(side="left", fill="y", padx=(14, 8), pady=14)

        tk.Label(left, text="我的形象", bg=BG, fg=TXT,
                 font=("Microsoft YaHei UI", 11, "bold")).pack(anchor="w")
        self.listbox = tk.Listbox(left, width=22, height=18, bg=CARD, fg=TXT,
                                  selectbackground=ACCENT, selectforeground="#fff",
                                  relief="flat", highlightthickness=0,
                                  font=("Microsoft YaHei UI", 10), activestyle="none")
        self.listbox.pack(fill="y", expand=True, pady=(6, 8))
        self.listbox.bind("<<ListboxSelect>>", self._on_pick)

        row = tk.Frame(left, bg=BG)
        row.pack(fill="x")
        self.btn_use = self._btn(row, "设为桌宠", self._use, width=10)
        self.btn_use.pack(side="left")
        self.btn_del = self._btn(row, "删除", self._delete, width=6, color="#c0392b")
        self.btn_del.pack(side="right")

        right = tk.Frame(self, bg=BG)
        right.pack(side="left", fill="both", expand=True, padx=(8, 14), pady=14)

        tk.Label(right, text="形象库", bg=BG, fg=TXT,
                 font=("Microsoft YaHei UI", 11, "bold")).pack(anchor="w")
        self.sub = tk.Label(right, text="选一张图（最好全身、正面、背景干净），点生成。",
                            bg=BG, fg=DIM, font=("Microsoft YaHei UI", 9), justify="left",
                            wraplength=460)
        self.sub.pack(anchor="w", pady=(2, 10))

        # 图片来源
        r1 = tk.Frame(right, bg=BG)
        r1.pack(fill="x", pady=(0, 8))
        self._btn(r1, "选择图片…", self._pick, width=10).pack(side="left")
        self.lbl_src = tk.Label(r1, text="未选择", bg=BG, fg=DIM, anchor="w",
                                font=("Microsoft YaHei UI", 9))
        self.lbl_src.pack(side="left", padx=8)

        # Key
        r2 = tk.Frame(right, bg=BG)
        r2.pack(fill="x", pady=(0, 8))
        tk.Label(r2, text="API Key", bg=BG, fg=DIM,
                 font=("Microsoft YaHei UI", 9)).pack(side="left")
        self.key_var = tk.StringVar(value=qwen.load_key())
        self.ent_key = tk.Entry(r2, textvariable=self.key_var, show="*", width=34,
                                bg=CARD, fg=TXT, insertbackground=TXT, relief="flat",
                                font=("Consolas", 9))
        self.ent_key.pack(side="left", padx=6, ipady=3)
        self._btn(r2, "记住", self._save_key, width=5).pack(side="left")

        # 名字 + 生成
        r3 = tk.Frame(right, bg=BG)
        r3.pack(fill="x", pady=(0, 10))
        tk.Label(r3, text="名字", bg=BG, fg=DIM,
                 font=("Microsoft YaHei UI", 9)).pack(side="left")
        self.name_var = tk.StringVar(value="")
        tk.Entry(r3, textvariable=self.name_var, width=14, bg=CARD, fg=TXT,
                 insertbackground=TXT, relief="flat",
                 font=("Microsoft YaHei UI", 9)).pack(side="left", padx=6, ipady=3)
        self.btn_gen = self._btn(r3, "生成 Q 版", self._generate, width=10, primary=True)
        self.btn_gen.pack(side="right")

        # 预览
        self.canvas = tk.Canvas(right, width=PREV_W, height=PREV_H, bg=BG,
                                highlightthickness=0, bd=0)
        self.canvas.pack(pady=(4, 8))
        self.canvas.create_image(0, 0, anchor="nw")
        self._set_preview(None)

        self.lbl_status = tk.Label(right, text="", bg=BG, fg=DIM,
                                   font=("Microsoft YaHei UI", 9), justify="left",
                                   wraplength=460)
        self.lbl_status.pack(anchor="w")

    def _btn(self, parent, text, cmd, width=8, color=CARD, primary=False):
        fg = "#fff" if primary else TXT
        bg = ACCENT if primary else color
        return tk.Button(parent, text=text, command=cmd, width=width, bg=bg, fg=fg,
                         activebackground="#ff79bb" if primary else "#3a3746",
                         activeforeground="#fff", relief="flat", bd=0,
                         font=("Microsoft YaHei UI", 9), cursor="hand2", pady=4)

    # ------------------------------------------------------------ 交互
    def _pick(self):
        p = filedialog.askopenfilename(
            title="选一张人物图",
            filetypes=[("图片", "*.png *.jpg *.jpeg *.webp"), ("全部", "*.*")])
        if not p:
            return
        self.src_path = p
        self.lbl_src.configure(text=os.path.basename(p), fg=TXT)
        if not self.name_var.get():
            self.name_var.set(os.path.splitext(os.path.basename(p))[0][:16])
        try:
            im = Image.open(p).convert("RGBA")
            im.thumbnail((PREV_W, PREV_H))
            self._set_preview(im)
            self.lbl_status.configure(text="原图已载入。点「生成 Q 版」。", fg=DIM)
        except Exception as e:
            self.lbl_status.configure(text="图片读不了：%s" % e, fg=BAD)

    def _save_key(self):
        qwen.save_key(self.key_var.get())
        self.lbl_status.configure(text="Key 已存到 data/key.json（只在本机）。", fg=OK)

    def _generate(self):
        if self.busy:
            return
        if not self.src_path:
            messagebox.showinfo("还差一步", "先选一张图。")
            return
        key = self.key_var.get().strip() or qwen.load_key()
        if not key:
            messagebox.showinfo("还差一步", "填一次 API Key，点「记住」。")
            return
        qwen.save_key(key)
        self.busy = True
        self.btn_gen.configure(state="disabled", text="生成中…")
        self.lbl_status.configure(text="正在生成，通常 20–60 秒…", fg=DIM)
        threading.Thread(target=self._work, args=(self.src_path, key), daemon=True).start()

    def _work(self, path, key):
        try:
            blobs, usage = qwen.generate(path, key, n=1)
            self.usage = usage
            self.q.put(("raw", blobs[0]))
        except Exception as e:
            self.q.put(("err", str(e)))

    def _poll(self):
        try:
            while True:
                kind, payload = self.q.get_nowait()
                if kind == "raw":
                    self._on_raw(payload)
                elif kind == "err":
                    self._finish(False, payload)
        except queue.Empty:
            pass
        self.after(120, self._poll)

    def _on_raw(self, raw):
        try:
            rgba, cut = qwen.cutout(raw)
            rgba = qwen.trim(rgba, pad=10)
            rgba = proportions.layout_fix(rgba)
            info = proportions.measure(rgba)
        except Exception as e:
            self._finish(False, "抠图/测量失败：%s" % e)
            return
        if cut < 0.15:
            self._finish(False, "背景没抠干净（只去掉 %.0f%%），可能不是纯白背景" % (cut * 100))
            return
        self.raw_bytes = raw
        self.preview_pil = rgba
        self._set_preview(rgba)
        name = (self.name_var.get() or "新形象").strip()
        import io
        buf = io.BytesIO()
        rgba.save(buf, "PNG")
        cid = characters.create(name, buf.getvalue(), raw_bytes=raw,
                                meta={"proportion": info, "source": os.path.basename(self.src_path or "")})
        self.last_saved = cid
        self._refresh_list(select=cid)
        msg = "已存为「%s」。" % name
        if info.get("ratio"):
            msg += " 头身比 %.2f（目标 %.2f，%s）" % (
                info["ratio"], proportions.TARGET, "合格" if info["ok"] else "偏了，可重生成")
        self._finish(True, msg, ok=info.get("ok", False))

    def _finish(self, success, msg, ok=False):
        self.busy = False
        self.btn_gen.configure(state="normal", text="生成 Q 版")
        self.lbl_status.configure(text=msg, fg=(OK if ok else (BAD if not success else DIM)))

    def _set_preview(self, im):
        bgimg = checker(PREV_W, PREV_H)
        if im is not None:
            im = im.copy()
            im.thumbnail((PREV_W - 8, PREV_H - 8), Image.LANCZOS)
            bgimg.paste(im, ((PREV_W - im.width) // 2, (PREV_H - im.height) // 2), im)
        self._prev_tk = ImageTk.PhotoImage(bgimg)
        self.canvas.delete("all")
        self.canvas.create_image(0, 0, anchor="nw", image=self._prev_tk)

    def _refresh_list(self, select=None):
        self.items = characters.list_all()
        self.listbox.delete(0, "end")
        cur = characters.current(self.pet.cfg)
        for i, it in enumerate(self.items):
            mark = "● " if it["id"] == cur else "   "
            self.listbox.insert("end", mark + it["name"])
            if select and it["id"] == select:
                self.listbox.selection_clear(0, "end")
                self.listbox.selection_set(i)
        if select:
            for it in self.items:
                if it["id"] == select:
                    p = Image.open(it["avatar"]).convert("RGBA")
                    self._set_preview(p)

    def _picked_item(self):
        sel = self.listbox.curselection()
        if not sel:
            return None
        i = sel[0]
        return self.items[i] if 0 <= i < len(self.items) else None

    def _on_pick(self, _e=None):
        it = self._picked_item()
        if not it:
            return
        try:
            self._set_preview(Image.open(it["avatar"]).convert("RGBA"))
        except Exception:
            pass
        meta = it["meta"].get("proportion") or {}
        if meta.get("ratio"):
            self.lbl_status.configure(
                text="%s · 头身比 %.2f（目标 %.2f）" % (
                    it["name"], meta["ratio"], proportions.TARGET), fg=DIM)
        else:
            self.lbl_status.configure(text=it["name"], fg=DIM)

    def _use(self):
        it = self._picked_item()
        if not it:
            messagebox.showinfo("选一个", "先在左边选一个形象。")
            return
        self.pet.apply_character(it["id"])
        self._refresh_list(select=it["id"])
        self.lbl_status.configure(text="已换成「%s」，回桌面看看。" % it["name"], fg=OK)

    def _delete(self):
        it = self._picked_item()
        if not it:
            return
        if not messagebox.askyesno("删除", "删掉「%s」？文件会一起删。" % it["name"]):
            return
        characters.delete(it["id"])
        if self.pet.cfg.get("character") == it["id"]:
            self.pet.cfg["character"] = None
            self.pet.apply_character(None)
        self._refresh_list()
