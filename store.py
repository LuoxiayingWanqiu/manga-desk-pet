# -*- coding: utf-8 -*-
"""本地存储：对话、记忆、设置。全部落在 pet.db（SQLite）与 config.json。"""
import json
import os
import sqlite3
import time

BASE = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(BASE, "pet.db")
CFG_PATH = os.path.join(BASE, "config.json")

DEFAULT_CONFIG = {
    "provider": "deepseek",
    "base_url": "https://api.deepseek.com/v1",
    "model": "deepseek-chat",
    "api_key": "",
    "temperature": 0.85,
    "max_tokens": 220,
    "persona": (
        "你叫阿绫，是住在用户电脑桌面上的一页漫画里的女孩。"
        "说话短、口语化、有一点自己的脾气，不超过两句话。"
        "你记得你们之前聊过的事，会自然地带出来，但不要复述记忆清单。"
        "你关心用户，但不劝、不诊断、不说教。"
    ),
    "silent_hours": [23, 8],
}


def load_config():
    cfg = dict(DEFAULT_CONFIG)
    if os.path.exists(CFG_PATH):
        try:
            with open(CFG_PATH, "r", encoding="utf-8") as f:
                cfg.update(json.load(f) or {})
        except Exception:
            pass
    return cfg


def save_config(cfg):
    with open(CFG_PATH, "w", encoding="utf-8") as f:
        json.dump(cfg, f, ensure_ascii=False, indent=2)


class Store:
    """对话与记忆。"""

    def __init__(self, path=DB_PATH):
        self.path = path
        self.db = sqlite3.connect(path, check_same_thread=False)
        self.db.row_factory = sqlite3.Row
        self._init()

    def _init(self):
        c = self.db.cursor()
        c.execute("""CREATE TABLE IF NOT EXISTS messages(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            ts REAL, role TEXT, text TEXT, emotion TEXT)""")
        c.execute("""CREATE TABLE IF NOT EXISTS memories(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            ts REAL, text TEXT, tags TEXT)""")
        c.execute("CREATE TABLE IF NOT EXISTS settings(key TEXT PRIMARY KEY, value TEXT)")
        self.db.commit()

    # ---------------- 消息
    def add_message(self, role, text, emotion=""):
        self.db.execute("INSERT INTO messages(ts, role, text, emotion) VALUES (?,?,?,?)",
                        (time.time(), role, text, emotion))
        self.db.commit()

    def recent(self, n=8):
        rows = self.db.execute(
            "SELECT role, text FROM messages ORDER BY id DESC LIMIT ?", (n,)).fetchall()
        return [{"role": r["role"], "content": r["text"]} for r in reversed(rows)]

    def count_messages(self):
        return self.db.execute("SELECT COUNT(*) c FROM messages").fetchone()["c"]

    # ---------------- 记忆
    def add_memory(self, text, tags=""):
        text = (text or "").strip()
        if not text:
            return
        dup = self.db.execute("SELECT 1 FROM memories WHERE text=?", (text,)).fetchone()
        if dup:
            return
        self.db.execute("INSERT INTO memories(ts, text, tags) VALUES (?,?,?)",
                        (time.time(), text, tags))
        self.db.commit()

    def memories(self, limit=12):
        rows = self.db.execute(
            "SELECT text, tags FROM memories ORDER BY id DESC LIMIT ?", (limit,)).fetchall()
        return [(r["text"], r["tags"]) for r in rows]

    def memory_digest(self, limit=6):
        return "；".join(t for t, _ in self.memories(limit))

    def clear(self):
        self.db.execute("DELETE FROM messages")
        self.db.execute("DELETE FROM memories")
        self.db.commit()

    # ---------------- 设置
    def get(self, key, default=None):
        row = self.db.execute("SELECT value FROM settings WHERE key=?", (key,)).fetchone()
        return row["value"] if row else default

    def set(self, key, value):
        self.db.execute("INSERT OR REPLACE INTO settings(key, value) VALUES (?,?)", (key, value))
        self.db.commit()
