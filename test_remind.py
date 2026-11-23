# -*- coding: utf-8 -*-
"""提醒规则自测：把一整天按分钟走一遍，检查时间窗、上限、静默与降频。"""
import os
import sys
import tempfile
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import remind  # noqa: E402


def ts(day, hh, mm):
    return time.mktime(time.strptime("%s %02d:%02d" % (day, hh, mm), "%Y-%m-%d %H:%M"))


def run_day(day, ack=True, start_h=8):
    path = os.path.join(tempfile.gettempdir(), "remind_test_%s.json" % day)
    if os.path.exists(path):
        os.remove(path)
    r = remind.Reminder(path=path, clock=lambda: 0)
    r.started = ts(day, start_h, 0)
    fired = []
    t = ts(day, start_h, 0)
    end = ts(day, 23, 59)
    while t < end:
        hit = r.poll(last_active=t - 20 * 60, now=t)
        if hit:
            fired.append((time.strftime("%H:%M", time.localtime(t)), hit[0]))
            if ack:
                r.ack(hit[0])
        t += 60
    r._save()
    return fired, path


def main():
    fired, path = run_day("2026-11-24", ack=True)
    print("ack=True :", fired)
    kinds = [k for _, k in fired]
    times = [h for h, _ in fired]
    # 1) 每天最多 8 条
    assert len(fired) <= 8, "超过每日上限: %d" % len(fired)
    # 2) 静默时段没有
    for h in times:
        assert not ("23:30" <= h or h < "08:30"), "静默时段响了: " + h
    # 3) 喝水不超过 3 次、吃饭不超过 2 次
    assert kinds.count("water") <= 3
    assert kinds.count("meal") <= 2
    # 4) 吃饭落在饭点
    for h, k in fired:
        if k == "meal":
            assert ("11:30" <= h < "13:00") or ("17:30" <= h < "19:30"), "吃饭时间不对: " + h
    # 5) 睡觉只在 23:10 以后
    for h, k in fired:
        if k == "sleep":
            assert "23:10" <= h, "睡觉太早: " + h

    # 6) 完全不理：连着 3 次之后冷却翻倍，总量应该更少或相等
    fired2, path2 = run_day("2026-11-25", ack=False)
    print("ack=False:", fired2)
    assert len(fired2) <= 8

    # 7) 关闭开关就一条都不发
    r = remind.Reminder(path=path2, clock=lambda: 0, enabled=False)
    r.started = ts("2026-11-26", 8, 0)
    assert r.poll(last_active=ts("2026-11-26", 8, 0), now=ts("2026-11-26", 12, 0)) is None

    for p in (path, path2):
        try:
            os.remove(p)
        except OSError:
            pass
    print("REMIND OK")


if __name__ == "__main__":
    main()
