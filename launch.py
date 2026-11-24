# -*- coding: utf-8 -*-
"""启动器：把桌宠以「脱离父进程」的方式拉起来。

为什么不直接在 bat 里 start：路径里有空格、%~dp0 又带反斜杠结尾，
引号一嵌套就容易被 cmd 吃掉，start 静默失败——表现就是「点了没反应」。
这里改用 Python 自己起进程，绕开 cmd 的引号规则。
"""
import os
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
LOG = os.path.join(HERE, "start.log")

# DETACHED_PROCESS | CREATE_NEW_PROCESS_GROUP | CREATE_NO_WINDOW
FLAGS = 0x00000008 | 0x00000200 | 0x08000000


def log(msg):
    try:
        with open(LOG, "a", encoding="utf-8") as f:
            f.write("[%s] %s\n" % (time.strftime("%Y-%m-%d %H:%M:%S"), msg))
    except Exception:
        pass


def main():
    pyw = os.path.join(os.path.dirname(sys.executable), "pythonw.exe")
    if not os.path.exists(pyw):
        pyw = sys.executable
    log("launcher pid=%d pyw=%s" % (os.getpid(), pyw))
    try:
        p = subprocess.Popen([pyw, "app.py"], cwd=HERE, creationflags=FLAGS,
                             close_fds=True, stdin=subprocess.DEVNULL,
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        log("spawned pid=%d" % p.pid)
    except Exception as e:
        log("spawn failed: %r" % (e,))
        raise


if __name__ == "__main__":
    main()
