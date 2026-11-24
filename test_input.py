# -*- coding: utf-8 -*-
"""验证两件事：输入框不再和画好的字重叠；发完一条能直接接着打字。"""
import sys
import os

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import app as A
import art

results = []


def main():
    pet = A.Pet()
    pet.root.withdraw()
    pet.set_state("paper")

    def step1():
        pet.start_edit()
        e = pet.entry
        ex0, ey0, ex1, ey1 = A._sc(art.YOU_ENTRY)
        results.append(("entry exists", e is not None))
        results.append(("entry box", (e.winfo_x(), e.winfo_y()) if e else None,
                        (ex0, ey0)))
        results.append(("editing flag", pet.editing))
        results.append(("focus", pet.root.focus_get() is e))
        e.insert(0, "我去上课了")
        pet.ask = lambda text: None      # 不联网
        pet.send()
        pet.root.after(400, step2)

    def step2():
        results.append(("auto entry after send", pet.entry is not None))
        results.append(("entry empty", pet.entry.get() == "" if pet.entry else None))
        results.append(("focus back", pet.root.focus_get() is pet.entry))
        results.append(("your_text shown", pet.your_text))
        pet.root.destroy()
        for r in results:
            print("  ", r)

    pet.root.after(200, step1)
    pet.root.after(4000, pet.root.destroy)
    pet.root.mainloop()


if __name__ == "__main__":
    main()
