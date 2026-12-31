"""로블록스 도우미

  잠수 방지              몇 분마다 카메라 확대·축소 키를 눌러 잠수로 안 보이게
  무기 자동 교체 (F1)     고른 번호(1~0)를 순서대로 계속 눌러 바꿔 듦
  자동 낚시 (F7)          던지기 → 입질 → 연타를 반복하고, 낚은 공허의 진주를 더함

화면은 로블록스 창만 읽고, 설정과 낚싯대 아이콘만 이 프로그램 옆에 저장합니다.
인터넷 연결은 하지 않습니다.
"""

import json
import re
import os
import queue
import random
import sys
import threading
import time
import tkinter as tk
from datetime import datetime

if not getattr(sys, "frozen", False):
    ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    sys.path.insert(0, os.path.join(ROOT, "windows"))

import roblox_anti_afk as afk  # noqa: E402
import auto_fish               # noqa: E402
import game as ws              # noqa: E402
import widgets as ui           # noqa: E402

BASE = os.path.dirname(sys.executable if getattr(sys, "frozen", False) else os.path.abspath(__file__))
auto_fish.ROD_FILE = os.path.join(BASE, "rod.png")
SETTINGS = os.path.join(BASE, "settings.json")

ui_events = queue.Queue()   # 엔진 → 화면
commands = queue.Queue()    # 화면 → 엔진


def ui_log(msg):
    line = f"[{datetime.now():%H:%M:%S}] {msg}"
    ui_events.put(("log", line))
    if os.environ.get("HELPER_DEBUG"):
        print(line, flush=True)


afk.log = ui_log


def load_settings():
    try:
        with open(SETTINGS, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def save_settings(d):
    try:
        with open(SETTINGS, "w", encoding="utf-8") as f:
            json.dump(d, f, ensure_ascii=False, indent=1)
    except OSError:
        pass


# ── 언어·단축키 ─────────────────────────────────────────────────

ACTIONS = ("swap", "fish")
DEFAULT_KEYS = {"swap": "F1", "fish": "F7"}
FKEYS = [f"F{i}" for i in range(1, 13)]

MINUTES = (2, 3, 5, 8, 10, 12, 15)
SECONDS = (0.05, 0.1, 0.15, 0.2, 0.3, 0.5, 1.0)

TEXT = {
    "ko": {
        "other": "English", "title": "로블록스 도우미", "off_on": ("꺼짐", "켜짐"),
        "found": "로블록스 켜져 있음", "notfound": "로블록스가 안 켜져 있어요",
        "afk": "잠수 방지", "afk_line": "{v}마다 카메라 키를 눌러요", "minutes": "{v:g}분",
        "fish": "자동 낚시", "fish_line": "낚싯대를 들고 {k} 키를 눌러도 켜져요",
        "pearls": "공허의 진주 {n}개", "pearls_new": "이번에 {n}개 낚음",
        "swap": "무기 자동 교체", "swap_line": "{v}마다 고른 번호를 눌러요. {k} 키로도 켜져요", "seconds": "{v:g}초",
    },
    "en": {
        "other": "한국어", "title": "Roblox Helper", "off_on": ("Off", "On"),
        "found": "Roblox is running", "notfound": "Roblox is not running",
        "afk": "Anti-AFK", "afk_line": "Taps a camera key every {v}", "minutes": "{v:g} min",
        "fish": "Auto fishing", "fish_line": "Hold the rod, then press {k} or turn it on here",
        "pearls": "{n} Void Pearls", "pearls_new": "{n} caught this time",
        "swap": "Auto weapon swap", "swap_line": "Presses the picked numbers every {v}, or press {k}", "seconds": "{v:g} sec",
    },
}

# 기록(로그) 영어 번역: (한국어 정규식, 영어). 엔진·매크로 쪽은 한국어로 기록하고 보여 줄 때 바꾼다.
LOG_EN = [
    (r"준비 완료\.", "Ready."),
    (r"▶ 무기 자동 교체 켜짐.*", "▶ Auto weapon swap ON (while Roblox is in front)"),
    (r"■ 무기 자동 교체 꺼짐", "■ Auto weapon swap OFF"),
    (r"▶ 잠수 방지 켜짐 \(약 ([\d.]+)분마다\)", "▶ Anti-AFK ON (about every {0} min)"),
    (r"■ 잠수 방지 꺼짐", "■ Anti-AFK OFF"),
    (r"▶ 자동 낚시 켜짐.*", "▶ Auto fishing ON (while Roblox is in front)"),
    (r"■ 자동 낚시 꺼짐", "■ Auto fishing OFF"),
    (r"자동 낚시 오류: (.*)", "Auto fishing error: {0}"),
    (r"낚싯대를 손에 든 채로 자동 낚시를 켜 주세요\.", "Hold the fishing rod, then turn on auto fishing."),
    (r"핫바에서 낚싯대를 못 찾았어요\..*", "Couldn't find the rod on the hotbar. Put it there and turn this on again."),
    (r"낚싯대를 기억했어요\.", "Remembered the fishing rod."),
    (r"다른 창이 게임 가운데를.*", "Another window covers the middle of the game. Move it aside."),
    (r"입질이 없어 줄을.*", "No bite; reeling in and casting again."),
    (r"(?:던지기 게이지가 안 나와요|줄이 바로 돌아왔어요)\. 벽에서.*", "The cast failed; stepping away from the wall and trying again."),
    (r"벽에 막힌 것 같아요\..*", "Looks blocked by a wall. Move away from it, hold the rod and turn this on again."),
    (r"낚싯대를 다시 들었어요 \((.)번\)\.", "Re-equipped the fishing rod (slot {0})."),
    (r"낚시 (\d+)번째: 보상을 못 읽었어요", "Fishing round {0}: couldn't read the reward"),
    (r"낚시 (\d+)번째: (\d+)x 공허의 진주", "Fishing round {0}: {1}x Void Pearl"),
    (r"낚시 (\d+)번째: 공허의 진주 \(.*", "Fishing round {0}: Void Pearl (couldn't read how many; not added)"),
    (r"낚시 (\d+)번째: (.*)", "Fishing round {0}: {1}"),
    (r"교체할 번호를 2개 이상 골라 주세요\.", "Pick at least 2 slots to swap."),
    (r"로블록스 창을 찾지 못했습니다.*", "Roblox window not found. Is the game running?"),
    (r"교체 순서: (.*)", "Swap order: {0}"),
    (r"(.*) 키를 다른 프로그램이 쓰고 있어.*", "{0}: used by another program, so the hotkey won't work. The buttons still do."),
    (r"직접 플레이 중이라 이번엔 건너뜁니다\.", "You're playing right now; skipping this time."),
    (r"사용자가 계속 입력 중이라 그냥 진행합니다\.", "You kept typing; going ahead anyway."),
    (r"로블록스 창을 앞으로 가져오지 못했습니다\..*", "Couldn't bring Roblox to the front; will retry next time."),
    (r"키 입력 완료 \((.*)\)", "Keys pressed ({0})"),
]


def translate(line, lang):
    """기록 한 줄을 고른 언어로 바꾼다."""
    stamp, _, msg = line.partition("] ")
    if lang == "en":
        for pat, en in LOG_EN:
            m = re.fullmatch(pat, msg)
            if m:
                msg = en.format(*m.groups())
                break
    return f"{stamp}] {msg}" if _ else msg


# ── 엔진: 단축키를 받고 실제 동작을 하는 쪽 (따로 도는 스레드) ──────────────

class Engine(threading.Thread):
    def __init__(self, swap_interval, afk_minutes, slots=()):
        super().__init__(daemon=True)
        self.swap_on = False
        self.afk_on = False
        self.swap_interval = swap_interval
        self.afk_minutes = afk_minutes
        self.slots = list(slots)   # 창에서 고른 교체 번호
        self.idx = 0
        self.next_afk = 0.0
        self.afk_busy = False
        self.keys = dict(DEFAULT_KEYS)
        self.fisher = auto_fish.Fisher(ui_log, lambda n: ui_events.put(("pearls", n)))

    # 화면에 상태 알리기
    def report(self):
        ui_events.put(("state", {
            "swap": self.swap_on, "afk": self.afk_on, "fish": self.fisher.on,
            "roblox": bool(ws.find_roblox_window()),
        }))

    def set_swap(self, on):
        if on and len(self.slots) < 2:
            ui_log("교체할 번호를 2개 이상 골라 주세요.")
            on = False
        elif on:
            self.stop_fishing()
            ui_log("▶ 무기 자동 교체 켜짐 (로블록스가 맨 앞일 때만)")
            ui_log("교체 순서: " + " → ".join(self.slots))
        elif self.swap_on:
            ui_log("■ 무기 자동 교체 꺼짐")
        self.swap_on, self.idx = on, 0

    def stop_fishing(self):
        """낚시는 마우스와 핫바를 쓰므로 무기 교체와 같이 돌 수 없다."""
        if self.fisher.on:
            self.fisher.stop()
            ui_log("■ 자동 낚시 꺼짐")
            time.sleep(0.3)

    def set_fish(self, on):
        if not on:
            self.stop_fishing()
            return
        if self.swap_on:
            self.set_swap(False)
        self.fisher.start_fishing()
        ui_log("▶ 자동 낚시 켜짐 (로블록스가 맨 앞일 때만)")

    def set_afk(self, on):
        self.afk_on = on
        if on:
            self.next_afk = time.time() + 5
            ui_log(f"▶ 잠수 방지 켜짐 (약 {self.afk_minutes:g}분마다)")
        else:
            ui_log("■ 잠수 방지 꺼짐")

    def handle(self, cmd, arg=None):
        if cmd == "swap":
            self.set_swap(not self.swap_on if arg is None else arg)
        elif cmd == "afk":
            self.set_afk(arg)
        elif cmd == "fish":
            self.set_fish(not self.fisher.on if arg is None else arg)
        elif cmd == "slots":
            self.slots, self.idx = arg, 0
            if self.swap_on and len(arg) >= 2:
                ui_log("교체 순서: " + " → ".join(arg))
        elif cmd == "interval":
            self.swap_interval, self.afk_minutes = arg
        self.report()

    def afk_tick(self):
        if not self.afk_on or self.afk_busy or time.time() < self.next_afk:
            return
        self.next_afk = time.time() + self.afk_minutes * 60 + random.uniform(-60, 60)
        if (self.swap_on and len(self.slots) >= 2) or self.fisher.on:
            return  # 무기 교체·낚시 중이면 이미 계속 입력이 들어가고 있어 필요 없음

        def run():
            self.afk_busy = True
            try:
                afk.nudge()
            finally:
                self.afk_busy = False
        threading.Thread(target=run, daemon=True).start()

    def swap_tick(self):
        if not self.swap_on or len(self.slots) < 2:   # 번호를 다시 고르는 중이면 쉰다
            return False
        if not ws.is_front(ws.find_roblox_window()):
            return False
        ws.tap(self.slots[self.idx % len(self.slots)])
        self.idx += 1
        time.sleep(self.swap_interval)
        return True

    def rebind(self, keys):
        """단축키를 다시 등록한다 (keys: {동작: "F1"...}). 단축키는 이 스레드에서만 받을 수 있다."""
        for hk in self.hk_map:
            ws.user32.UnregisterHotKey(None, hk)
        self.hk_map = {}
        busy = []
        for i, action in enumerate(ACTIONS, start=1):
            name = keys[action]
            if ws.user32.RegisterHotKey(None, i, ws.MOD_NOREPEAT, 0x6F + int(name[1:])):
                self.hk_map[i] = action
            else:
                busy.append(name)
        if busy:
            ui_log(f"{', '.join(busy)} 키를 다른 프로그램이 쓰고 있어 단축키로는 못 써요. 창의 버튼은 동작합니다.")

    def run(self):
        self.fisher.start()
        self.hk_map = {}
        self.rebind(self.keys)
        last_report = 0
        while True:
            hk = ws.poll_hotkey()
            if hk in self.hk_map:
                self.handle(self.hk_map[hk])
            try:
                while True:
                    cmd = commands.get_nowait()
                    if cmd[0] == "keys":
                        self.keys = cmd[1]
                        self.rebind(self.keys)
                    else:
                        self.handle(*cmd)
            except queue.Empty:
                pass
            self.afk_tick()
            if not self.swap_tick():
                time.sleep(0.03)
            if time.time() - last_report > 2:
                last_report = time.time()
                self.report()


# ── 화면 ────────────────────────────────────────────────────────

class App:
    def __init__(self, root):
        self.root = root
        root.resizable(False, False)
        st = load_settings()
        self.lang = st.get("lang", "ko") if st.get("lang") in TEXT else "ko"
        self.keys = {a: st.get("keys", {}).get(a, DEFAULT_KEYS[a]) for a in ACTIONS}
        if len(set(self.keys.values())) != len(ACTIONS) or not all(k in FKEYS for k in self.keys.values()):
            self.keys = dict(DEFAULT_KEYS)
        self.swap_iv = tk.DoubleVar(value=st.get("swap_interval", 0.1))
        self.afk_min = tk.DoubleVar(value=st.get("afk_minutes", 8))
        self.swap_var = tk.BooleanVar(value=False)
        self.afk_var = tk.BooleanVar(value=False)
        self.fish_var = tk.BooleanVar(value=False)
        pearls = st.get("pearls", 0)
        self.pearls = tk.StringVar(value=str(pearls if isinstance(pearls, int) and pearls >= 0 else 0))
        self.pearls_new = 0     # 도우미를 켠 뒤로 낚은 개수
        saved = st.get("slots")
        saved = saved if isinstance(saved, list) else []
        self.slot_vars = {s: tk.BooleanVar(value=s in saved) for s in ws.SLOT_KEYS}
        self.logs = []          # 원래(한국어) 기록. 언어를 바꾸면 다시 번역해서 보여 줌
        self.last_state = None

        self.engine = Engine(self.swap_iv.get(), self.afk_min.get(), self.picked())
        self.engine.keys = dict(self.keys)
        self.build()
        self.engine.start()
        ui_log("준비 완료.")
        root.protocol("WM_DELETE_WINDOW", self.close)
        root.after(100, self.pump)

    def t(self, key, **kw):
        return TEXT[self.lang][key].format(**kw)

    def build(self):
        for w in self.root.winfo_children():
            w.destroy()
        t, root = self.t, self.root
        words = TEXT[self.lang]
        scale = root.winfo_fpixels("1i") / 96

        def px(n):
            return round(n * scale)

        root.title(t("title"))
        root.configure(bg=ui.PAPER)

        def part(name, var):
            """기능 하나: 이름과 켜짐/꺼짐, 그 아래 설명 문장이 들어갈 자리."""
            box = tk.Frame(root, bg=ui.PAPER)
            box.pack(fill="x", padx=px(20), pady=(px(16), px(12)))
            row = tk.Frame(box, bg=ui.PAPER)
            row.pack(fill="x")
            tk.Label(row, text=t(name), bg=ui.PAPER, fg=ui.INK, font=ui.font(12, "bold"), bd=0, padx=0).pack(side="left")
            ui.OnOff(row, var, words["off_on"], lambda: commands.put((name, var.get())), px).pack(side="right")
            return box

        def rule():
            tk.Frame(root, bg=ui.LINE, height=1).pack(fill="x", padx=px(20))

        def value(var, choices, unit):
            def choose(v):
                var.set(v)
                self.push_settings()
                self.build()
            return lambda row: ui.Choice(row, t(unit, v=var.get()), [(t(unit, v=c), c) for c in choices], choose)

        def key(action):
            return lambda row: ui.Choice(row, self.keys[action], [(k, k) for k in FKEYS],
                                         lambda k: self.set_key(action, k))

        def pearls(row):
            digits = root.register(lambda s: s == "" or (s.isascii() and s.isdigit() and len(s) <= 9))
            e = tk.Entry(row, textvariable=self.pearls, justify="center", bg=ui.PAPER, fg=ui.INK, relief="flat", bd=0,
                         insertbackground=ui.INK, font=ui.font(10, "bold", "underline"), highlightthickness=1,
                         highlightbackground=ui.PAPER, highlightcolor=ui.INK,
                         validate="key", validatecommand=(digits, "%P"))
            self.pearl_entry = e
            e.bind("<FocusOut>", lambda _: self.push_settings())
            e.bind("<Return>", lambda _: root.focus_set())   # 엔터를 누르면 입력을 마치고 저장
            e.bind("<KeyRelease>", lambda _: self.show_pearls())
            return e

        box = part("afk", self.afk_var)
        ui.sentence(box, words["afk_line"], {"v": value(self.afk_min, MINUTES, "minutes")}).pack(anchor="w", pady=(px(4), 0))
        rule()

        box = part("fish", self.fish_var)
        ui.sentence(box, words["fish_line"], {"k": key("fish")}).pack(anchor="w", pady=(px(4), 0))
        line = ui.sentence(box, words["pearls"], {"n": pearls})
        line.pack(anchor="w", pady=(px(4), 0))
        self.pearl_note = tk.Label(line, bg=ui.PAPER, fg=ui.GREEN, font=ui.font(10), bd=0)
        self.pearl_note.pack(side="left", padx=(px(12), 0))
        self.show_pearls()
        rule()

        box = part("swap", self.swap_var)
        ui.sentence(box, words["swap_line"], {"v": value(self.swap_iv, SECONDS, "seconds"), "k": key("swap")}).pack(
            anchor="w", pady=(px(4), 0))
        row = tk.Frame(box, bg=ui.PAPER)
        row.pack(fill="x", pady=(px(8), 0))
        for i, s in enumerate(ws.SLOT_KEYS):
            ui.Slot(row, s, self.slot_vars[s], self.slots_changed, px).pack(side="left", padx=(0, px(4)))
        rule()

        self.logbox = tk.Text(root, height=4, width=52, state="disabled", bg=ui.PAPER, fg=ui.SOFT, relief="flat", bd=0,
                              highlightthickness=0, font=ui.font(9), cursor="arrow", takefocus=0)
        self.logbox.pack(fill="x", padx=px(20), pady=px(12))
        foot = tk.Frame(root, bg=ui.PAPER)
        foot.pack(fill="x", padx=px(20), pady=(0, px(12)))
        self.status = tk.Label(foot, bg=ui.PAPER, font=ui.font(9), bd=0, padx=0)
        self.status.pack(side="left")
        ui.Press(foot, self.other_lang, text=t("other"), fg=ui.SOFT, font=ui.font(9, "underline")).pack(side="right")
        self.redraw_logs()
        self.show_state(self.last_state or {"swap": False, "afk": False, "fish": False, "roblox": False})

    def picked(self):
        return [s for s in ws.SLOT_KEYS if self.slot_vars[s].get()]

    def slots_changed(self):
        commands.put(("slots", self.picked()))
        self.push_settings()

    def pearl_total(self):
        return int(self.pearls.get() or 0)

    def show_pearls(self):
        self.pearl_entry.configure(width=max(3, len(self.pearls.get()) + 1))
        self.pearl_note.configure(text=self.t("pearls_new", n=self.pearls_new) if self.pearls_new else "")

    def add_pearls(self, n):
        self.pearls.set(str(self.pearl_total() + n))
        self.pearls_new += n
        self.show_pearls()
        self.push_settings()

    def other_lang(self):
        self.lang = "en" if self.lang == "ko" else "ko"
        self.push_settings()
        self.build()

    def set_key(self, action, new):
        other = next((a for a in ACTIONS if a != action and self.keys[a] == new), None)
        if other:   # 이미 다른 동작에 쓰는 키면 서로 바꾼다
            self.keys[other] = self.keys[action]
        self.keys[action] = new
        commands.put(("keys", dict(self.keys)))
        self.push_settings()
        self.build()

    def push_settings(self):
        try:
            iv = max(0.03, float(self.swap_iv.get()))
            mins = max(1.0, float(self.afk_min.get()))
        except (tk.TclError, ValueError):
            return
        commands.put(("interval", (iv, mins)))
        save_settings({"swap_interval": iv, "afk_minutes": mins, "lang": self.lang, "keys": self.keys,
                       "slots": self.picked(), "pearls": self.pearl_total()})

    def show_line(self, raw):
        self.logbox.configure(state="normal")
        first = self.logbox.index("end-1c") == "1.0"
        self.logbox.insert("end", ("" if first else "\n") + translate(raw, self.lang))
        if int(self.logbox.index("end-1c").split(".")[0]) > 300:   # 오래 켜 두어도 창이 무거워지지 않게
            self.logbox.delete("1.0", "101.0")
        self.logbox.see("end")
        self.logbox.configure(state="disabled")

    def redraw_logs(self):
        self.logbox.configure(state="normal")
        self.logbox.delete("1.0", "end")
        self.logbox.configure(state="disabled")
        for raw in self.logs:
            self.show_line(raw)

    def show_state(self, data):
        self.swap_var.set(data["swap"])
        self.afk_var.set(data["afk"])
        self.fish_var.set(data["fish"])
        self.status.configure(text=self.t("found" if data["roblox"] else "notfound"),
                              fg=ui.SOFT if data["roblox"] else ui.RED)

    def pump(self):
        try:
            while True:
                kind, data = ui_events.get_nowait()
                if kind == "log":
                    self.logs = (self.logs + [data])[-200:]
                    self.show_line(data)
                elif kind == "state":
                    self.last_state = data
                    self.show_state(data)
                elif kind == "pearls":
                    self.add_pearls(data)
        except queue.Empty:
            pass
        self.root.after(100, self.pump)

    def close(self):
        self.push_settings()
        self.engine.fisher.on = False
        self.engine.fisher._button(False)   # 누르던 마우스 버튼도 뗀다
        self.root.destroy()


def main():
    root = tk.Tk()
    App(root)
    root.mainloop()


if __name__ == "__main__":
    main()
