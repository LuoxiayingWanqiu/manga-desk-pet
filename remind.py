# -*- coding: utf-8 -*-
"""主动提醒：喝水、吃饭、久坐、睡觉、安慰。

不是推送，是她走过来冒一句话。规则照方案 3.6：

    提醒   触发                    时间窗              上限/天  冷却
    喝水   距上次 150 分钟         09:00–21:00         3       150 分钟
    吃饭   11:30 / 17:30           11:30–13:00         2       3 小时
                                  17:30–19:30
    久坐   距上次互动 50 分钟       09:00–21:00         2       90 分钟
    睡觉   23:10 之后              23:10–23:30         1       —
    安慰   22:00 后 90 分钟没说话   22:00–23:10         1       4 小时

三条边界：每天总共最多 8 条；一屏一条；不回应就降频（连着 3 次没理，当天冷却翻倍），
23:30–08:30 不打扰。
"""
import json
import os
import random
import time

BASE = os.path.dirname(os.path.abspath(__file__))
STATE_PATH = os.path.join(BASE, "remind_state.json")

QUIET = (23 * 60 + 30, 8 * 60 + 30)   # 静默时段（分钟）
DAILY_CAP = 8
WARMUP = 120                          # 刚启动两分钟内不打扰

LINES = {
    "water": [
        "我倒了杯水，你也来一口？",
        "杯子空了吧，去接一杯。",
        "喝口水。顺便把肩膀放下来。",
    ],
    "meal": [
        "到饭点了。先吃饭，别拖。",
        "该吃饭了。凉的也行，别不吃。",
    ],
    "sit": [
        "坐挺久了，站起来走两步？",
        "肩膀是不是又耸起来了。起来晃晃。",
    ],
    "sleep": [
        "很晚了。今天到这儿吧。",
        "该睡了。明天再弄。",
    ],
    "comfort": [
        "今天辛苦了。要说说吗？",
        "还在忙？我在这儿，不着急。",
    ],
}


def _day(ts):
    return time.strftime("%Y-%m-%d", time.localtime(ts))


def _minutes(ts):
    lt = time.localtime(ts)
    return lt.tm_hour * 60 + lt.tm_min


def _hm(ts):
    return time.strftime("%H:%M", time.localtime(ts))


class Reminder:
    """按规则决定「现在该不该说话」。状态存在 remind_state.json。"""

    def __init__(self, path=STATE_PATH, clock=time.time, enabled=True):
        self.path = path
        self.clock = clock
        self.enabled = enabled
        self.started = clock()
        self.state = self._load()

    # ------------------------------------------------------------ 状态
    def _load(self):
        st = {"last": {}, "count": {}, "ignored": {}, "pending": None, "total_day": {}}
        if os.path.exists(self.path):
            try:
                with open(self.path, "r", encoding="utf-8") as f:
                    st.update(json.load(f) or {})
            except Exception:
                pass
        return st

    def _save(self):
        try:
            with open(self.path, "w", encoding="utf-8") as f:
                json.dump(self.state, f, ensure_ascii=False, indent=2)
        except Exception:
            pass

    def _count(self, key, now):
        d = _day(now)
        got = self.state["count"].get(key, [None, 0])
        if got[0] != d:
            return 0
        return got[1]

    def _bump(self, key, now):
        d = _day(now)
        self.state["count"][key] = [d, self._count(key, now) + 1]
        self.state["total_day"] = [d, self._total(now) + 1]

    def _total(self, now):
        got = self.state["total_day"]
        if isinstance(got, dict):
            return got.get(_day(now), 0)
        if got and got[0] == _day(now):
            return got[1]
        return 0

    def _last(self, key, default=0.0):
        return float(self.state["last"].get(key, default))

    def _ign(self, key, now):
        """今天这条被她忽略了几次。"""
        got = self.state["ignored"].get(key)
        if isinstance(got, list):
            return got[1] if got[0] == _day(now) else 0
        return int(got or 0)

    def _cool(self, key, base, now):
        """连着没理，冷却翻倍。"""
        return base * (2 if self._ign(key, now) >= 1 else 1)

    # ------------------------------------------------------------ 规则
    def _water(self, now):
        m = _minutes(now)
        if not (9 * 60 <= m < 21 * 60):
            return None
        if self._count("water", now) >= 3:
            return None
        gap = now - max(self.started, self._last("water", 0))
        if gap < self._cool("water", 150 * 60, now):
            return None
        return "water"

    def _meal(self, now):
        m = _minutes(now)
        lunch = 11 * 60 + 30 <= m < 13 * 60
        dinner = 17 * 60 + 30 <= m < 19 * 60
        if not (lunch or dinner):
            return None
        if self._count("meal", now) >= 2:
            return None
        if now - self._last("meal", 0) < self._cool("meal", 3 * 3600, now):
            return None
        return "meal"

    def _sit(self, now, last_active):
        m = _minutes(now)
        if not (9 * 60 <= m < 21 * 60):
            return None
        if now - last_active < 50 * 60:
            return None
        if self._count("sit", now) >= 2:
            return None
        if now - self._last("sit", 0) < self._cool("sit", 90 * 60, now):
            return None
        return "sit"

    def _sleep(self, now):
        m = _minutes(now)
        if not (23 * 60 + 10 <= m < 23 * 60 + 30):
            return None
        if self._count("sleep", now) >= 1:
            return None
        return "sleep"

    def _comfort(self, now, last_active):
        m = _minutes(now)
        if not (22 * 60 <= m < 23 * 60 + 10):
            return None
        if now - last_active < 90 * 60:
            return None
        if self._count("comfort", now) >= 1:
            return None
        if now - self._last("comfort", 0) < self._cool("comfort", 4 * 3600, now):
            return None
        return "comfort"

    # ------------------------------------------------------------ 对外的口
    def poll(self, last_active=None, now=None):
        """返回 (key, text) 或 None。每次触发都会记账。"""
        if not self.enabled:
            return None
        now = self.clock() if now is None else now
        last_active = self.started if last_active is None else last_active

        if now - self.started < WARMUP:
            return None

        m = _minutes(now)
        q0, q1 = QUIET
        if q0 <= m or m < q1:
            return None

        if self._total(now) >= DAILY_CAP:
            return None

        # 上一条还没人理，先记一笔「被忽略」
        pend = self.state.get("pending")
        if pend and now - pend.get("ts", 0) > 8 * 60:
            k = pend["key"]
            self.state["ignored"][k] = [_day(now), self._ign(k, now) + 1]
            self.state["pending"] = None
            pend = None
        if pend:
            return None

        for key in ("meal", "water", "sit", "sleep", "comfort"):
            if self._ign(key, now) >= 3:
                continue          # 连着三次没理，今天不说了
            if key == "sit":
                hit = self._sit(now, last_active)
            elif key == "comfort":
                hit = self._comfort(now, last_active)
            else:
                hit = getattr(self, "_" + key)(now)
            if not hit:
                continue
            text = random.choice(LINES[key])
            self.state["last"][key] = now
            self._bump(key, now)
            self.state["pending"] = {"key": key, "ts": now, "text": text}
            self._save()
            return key, text
        return None

    def ack(self, key=None):
        """用户理了这条（点了、说了话）。"""
        pend = self.state.get("pending")
        if not pend:
            return
        if key and pend.get("key") != key:
            return
        self.state["ignored"][pend["key"]] = [_day(time.time()), 0]
        self.state["pending"] = None
        self._save()

    def summary(self, now=None):
        now = self.clock() if now is None else now
        return {
            "今日已提醒": self._total(now),
            "喝水": self._count("water", now),
            "吃饭": self._count("meal", now),
            "久坐": self._count("sit", now),
            "睡觉": self._count("sleep", now),
            "安慰": self._count("comfort", now),
            "静默": "%s–次日 %s" % (_hm(_at(QUIET[0])), _hm(_at(QUIET[1]))),
        }


def _at(minutes):
    """把「当天第几分钟」换成一个今天的 ts，只用来格式化。"""
    return time.time() - _minutes(time.time()) * 60 + minutes * 60
