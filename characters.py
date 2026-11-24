# -*- coding: utf-8 -*-
"""形象库：每张生成好的 Q 版立绘存一份，桌宠随时切换。

目录结构：
  characters/
    <id>/
      avatar.png    透明背景立绘（桌宠就用这张）
      raw.png       模型原始输出（带背景，留着重新抠图）
      meta.json     {name, created, source, ratio}
"""
import json
import os
import re
import shutil
import time

BASE = os.path.dirname(os.path.abspath(__file__))
CHAR_DIR = os.path.join(BASE, "characters")
DEFAULT_AVATAR = os.path.join(BASE, "sprites", "body.png")


def ensure():
    os.makedirs(CHAR_DIR, exist_ok=True)


def _slug(name):
    s = re.sub(r"[^\w\u4e00-\u9fa5]+", "-", (name or "").strip()).strip("-").lower()
    return s[:24] or "char"


def list_all():
    """返回所有形象，新的排在前面。"""
    ensure()
    out = []
    for d in os.listdir(CHAR_DIR):
        p = os.path.join(CHAR_DIR, d)
        av = os.path.join(p, "avatar.png")
        if not os.path.isdir(p) or not os.path.exists(av):
            continue
        meta = {"name": d}
        mp = os.path.join(p, "meta.json")
        if os.path.exists(mp):
            try:
                with open(mp, encoding="utf-8") as f:
                    meta.update(json.load(f))
            except Exception:
                pass
        out.append({"id": d, "name": meta.get("name") or d, "meta": meta,
                    "avatar": av, "dir": p})
    out.sort(key=lambda x: x["meta"].get("created", 0), reverse=True)
    return out


def create(name, avatar_bytes, raw_bytes=None, meta=None, portrait_bytes=None):
    """新建一个形象，返回 id。portrait 是漫画页用的原比例立绘（可选）。"""
    ensure()
    cid = "%s-%s" % (_slug(name), time.strftime("%Y%m%d%H%M%S"))
    d = os.path.join(CHAR_DIR, cid)
    os.makedirs(d, exist_ok=True)
    with open(os.path.join(d, "avatar.png"), "wb") as f:
        f.write(avatar_bytes)
    if raw_bytes:
        with open(os.path.join(d, "raw.png"), "wb") as f:
            f.write(raw_bytes)
    if portrait_bytes:
        with open(os.path.join(d, "portrait.png"), "wb") as f:
            f.write(portrait_bytes)
        meta = dict(meta or {})
        meta["has_portrait"] = True
    m = {"name": name or cid, "created": time.time()}
    m.update(meta or {})
    with open(os.path.join(d, "meta.json"), "w", encoding="utf-8") as f:
        json.dump(m, f, ensure_ascii=False, indent=2)
    return cid


def avatar_path(cid):
    if not cid:
        return None
    p = os.path.join(CHAR_DIR, cid, "avatar.png")
    return p if os.path.exists(p) else None


def portrait_path(cid):
    """漫画页用的原比例立绘；没设置过就返回 None（调用方会退回 Q 版）。"""
    if not cid:
        return None
    p = os.path.join(CHAR_DIR, cid, "portrait.png")
    return p if os.path.exists(p) else None


def set_portrait(cid, data_bytes):
    """给已有形象补一张原比例立绘。"""
    d = os.path.join(CHAR_DIR, cid)
    if not os.path.isdir(d):
        return None
    p = os.path.join(d, "portrait.png")
    with open(p, "wb") as f:
        f.write(data_bytes)
    return p


def delete(cid):
    p = os.path.join(CHAR_DIR, cid)
    if os.path.isdir(p):
        shutil.rmtree(p, ignore_errors=True)


def current(cfg):
    """当前选中的形象 id；没选过就返回 None。"""
    cid = cfg.get("character")
    return cid if avatar_path(cid) else None


def set_current(cfg, cid):
    cfg["character"] = cid
    return cfg
