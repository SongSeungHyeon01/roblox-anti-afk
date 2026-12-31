"""자동 낚시: 던지기 → 입질 기다리기 → 연타 → 다시 던지기를 반복한다.

화면에서 보는 것 (글자는 읽지 않으므로 게임 언어와 상관없다. 보상 이름만 예외)
- 핫바가 보이면 던질 수 있는 상태 (줄이 나가 있거나 보상이 뜨는 동안에는 핫바가 숨는다)
- 누르고 있는 동안 나오는 세로 게이지: 액체가 금색 띠에 닿을 때 놓는다
- 입질하면 아래쪽에 나오는 연두색 막대 + 빨간 중지 버튼: 보이는 동안 빠르게 클릭한다
로블록스 창이 맨 앞이 아니면 누르고 있던 버튼을 바로 뗀다.
"""

import os
import threading
import time
from collections import Counter

import numpy as np
from PIL import Image

import game as ws
import reward_read

ROD_FILE = "rod.png"     # 낚싯대 아이콘을 기억해 둘 파일 (app.py가 프로그램 옆으로 정해 준다)
MOVE_SCAN = {"W": 0x11, "A": 0x1E, "S": 0x1F, "D": 0x20}


def _near(a, rgb, tol):
    return (np.abs(a - np.array(rgb, np.int16)) <= tol).all(axis=2)


def find_bite(img):
    """연타 막대가 떠 있는지: 같은 줄에 연두색 막대가 있고 그 오른쪽에 빨간 버튼이 있다."""
    H, W, _ = img.shape
    y0, x0 = int(H * 0.80), int(W * 0.12)
    a = img[y0:int(H * 0.98), x0:int(W * 0.90)].astype(np.int16)
    lime = _near(a, (209, 253, 110), 18) | _near(a, (121, 229, 73), 18)
    red = _near(a, (250, 115, 115), 20) | _near(a, (217, 52, 56), 18)
    rows = (lime.sum(axis=1) >= 0.012 * H) & (red.sum(axis=1) >= 0.015 * H)
    if rows.sum() < 0.008 * H:
        return False
    lx = np.nonzero(lime[rows].any(axis=0))[0]
    rx = np.nonzero(red[rows].sum(axis=0) >= 3)[0]
    return len(rx) > 0 and np.median(rx) > lx.max()


def find_gauge(img):
    """던지기 게이지의 (안쪽 왼쪽 x, 오른쪽 x, 금색 띠 위 y, 아래 y). 없으면 None."""
    H, W, _ = img.shape
    y0, x0 = int(H * 0.15), int(W * 0.40)
    a = img[y0:int(H * 0.75), x0:int(W * 0.85)].astype(np.int16)
    gold = _near(a, (165, 129, 78), 22)
    cols = gold.sum(axis=0) >= 0.008 * H
    runs = [r for r in ws._runs(cols) if r[1] - r[0] >= 0.025 * H]
    if not runs:
        return None
    xa, xb = max(runs, key=lambda r: r[1] - r[0])
    rows = np.nonzero(gold[:, xa:xb + 1].mean(axis=1) > 0.5)[0]
    if len(rows) < 0.006 * H or rows[-1] - rows[0] > 0.08 * H:
        return None
    yt, yb = rows[0], rows[-1]
    h = max(3, int((yb - yt) * 0.35))        # 띠 가장자리의 밝은 줄까지 포함
    yt, yb = yt - h, yb + h
    below = a[yb + 4:yb + 4 + int(0.02 * H), xa:xb + 1]
    dark = (below[..., 0] < 75) & (below[..., 1] < 50) & (below[..., 2] > 60)
    if below.size == 0 or dark.mean() < 0.5:
        return None                          # 금색 띠 바로 아래는 비어 있는(남색) 관이어야 한다
    return x0 + xa, x0 + xb, y0 + yt, y0 + yb


def fill_top(img, gauge):
    """게이지 액체의 윗면 y. 금색 띠에 닿았으면 띠 아래쪽 y를 돌려준다."""
    xa, xb, _, yb = gauge
    w = xb - xa
    a = img[yb + 2:yb + 2 + int(w * 4), xa + int(w * 0.1):xa + int(w * 0.6)].astype(np.int16)
    navy = ((a[..., 0] < 75) & (a[..., 1] < 50) & (a[..., 2] > 60)).mean(axis=1) > 0.5
    start = np.nonzero(navy[:max(6, int(w * 0.15))])[0]
    if not len(start):
        return yb                            # 띠 바로 아래까지 액체가 찼다
    stop = np.nonzero(~navy[start[0]:])[0]   # 띠의 흰 가장자리를 지나서부터 본다
    return yb + 2 + int(start[0]) + (int(stop[0]) if len(stop) else len(navy))


class Fisher(threading.Thread):
    STEP = 0.06          # 벽에서 비켜설 때 이동 키를 누르는 시간(초). 캐릭터가 아주 빨라서 톡 건드리기만 한다
    PRESSES = 6          # 게이지가 나올 때까지 다시 눌러 보는 횟수
    MAX_FAILS = 8        # 연달아 이만큼 못 던지면 멈춘다
    WAIT_MAX = 45.0      # 이만큼 입질이 없으면 줄을 거둔다(초)

    def __init__(self, log, on_pearls=None):
        super().__init__(daemon=True)
        self.on = False
        self.log = log
        self.on_pearls = on_pearls   # 공허의 진주를 낚으면 개수를 알려 줄 함수
        self.readers = None
        self.pressed = False
        self.warned = 0.0
        self.debug = None      # 시험용: 상태를 기록할 함수
        self.reset()

    def reset(self):
        self.cast_at = None    # 줄을 던진 시각 (None = 던질 차례)
        self.idle = 0
        self.fails = 0         # 연달아 실패한 던지기 (게이지가 안 나옴 / 입질 전에 줄이 끊김)
        self.unheld = 0
        self.catches = 0
        self.rod_new = None
        self.home = None       # 커서를 빌리기 전에 있던 자리 (None = 커서가 게임 안에 있었음)

    # ── 마우스 ──
    def _button(self, down):
        if down != self.pressed:
            ws._mouse(ws.MOUSEEVENTF_LEFTDOWN if down else ws.MOUSEEVENTF_LEFTUP)
            self.pressed = down

    def ready(self, hwnd):
        return self.on and ws.is_front(hwnd)

    def aim(self, hwnd, img):
        """버튼이 없는 화면 가운데로 마우스를 둔다 (빨간 중지 버튼을 누르지 않게).
        커서가 게임 밖에 있었으면 그 자리를 기억해 두고, give_back()이 되돌린다."""
        at = ws.cursor()
        if self.home is None and not ws.owns_point(hwnd, *at):
            self.home = at
        H, W, _ = img.shape
        ws.mouse_to(hwnd, W * 0.5, H * 0.62)
        self.size = img.shape

    def on_game(self, hwnd):
        """클릭하면 게임이 눌리는 자리에 커서가 있는지. 밖으로 나갔으면 다시 데려온다."""
        if ws.owns_point(hwnd, *ws.cursor()):
            return True
        H, W, _ = self.size
        ws.mouse_to(hwnd, W * 0.5, H * 0.62)
        time.sleep(0.02)
        return ws.owns_point(hwnd, *ws.cursor())     # 다른 창이 가리고 있으면 클릭하지 않는다

    def give_back(self):
        """빌린 커서를 원래 자리로 돌려놓는다. 게임 안에 있던 커서는 그대로 둔다."""
        if self.home is not None:
            time.sleep(0.05)                          # 마지막 클릭이 게임에 전해질 틈
            ws.user32.SetCursorPos(*self.home)
            self.home = None

    # ── 낚싯대 ──
    def load_rod(self):
        try:
            with Image.open(ROD_FILE) as im:
                return ws.icon_feature(np.asarray(im.convert("RGB")).astype(float))
        except OSError:
            return None

    def hotbar_shown(self, img, slots):
        """핫바가 보이는지. 들고 있는 칸은 번호가 안 읽혀 slots에서 빠지므로, 물건이 한두 개뿐이면
        흰 테두리나 낚싯대 그림까지 보고 판단한다 (배경을 번호로 잘못 읽은 것과 구별)."""
        if len(slots) >= 2:
            return True
        frame = ws.find_frame(img)
        if frame and any(abs(b[1] - frame[1]) <= 8 and abs(b[3] - frame[3]) <= 8 for b in slots.values()):
            return True
        rod = self.load_rod()
        boxes = list(slots.values()) + ([frame] if frame else [])
        return rod is not None and any(
            ws.icon_distance(ws.icon_feature(ws.crop_icon(img, b)), rod) < ws.MATCH_LIMIT for b in boxes)

    def hold_rod(self, img, slots):
        """낚싯대를 들고 있으면 True. 아니면 핫바에서 찾아 든다."""
        frame = ws.find_frame(img)
        icon = ws.crop_icon(img, frame) if frame else None
        rod = self.load_rod()
        if rod is None:
            if icon is None:
                return self.give_up("낚싯대를 손에 든 채로 자동 낚시를 켜 주세요.")
            self.rod_new = icon            # 던지기에 성공하면 낚싯대로 기억한다
            return True
        if icon is not None and ws.icon_distance(ws.icon_feature(icon), rod) < ws.MATCH_LIMIT:
            self.unheld = 0
            return True
        self.unheld += 1
        if icon is None and self.unheld < 3:     # 테두리를 잠깐 못 읽은 것일 수 있다 (든 채로 번호를 누르면 내려놓게 됨)
            return False
        self.unheld = 0
        d, key = min((ws.icon_distance(ws.icon_feature(ws.crop_icon(img, b)), rod), k) for k, b in slots.items()) if slots else (9.0, "")
        if d >= ws.MATCH_LIMIT:
            return self.give_up("핫바에서 낚싯대를 못 찾았어요. 낚싯대를 핫바에 두고 다시 켜 주세요.")
        self.log(f"낚싯대를 다시 들었어요 ({key}번).")
        ws.tap(key)
        time.sleep(0.5)
        return False

    def save_rod(self):
        if self.rod_new is not None:
            os.makedirs(os.path.dirname(os.path.abspath(ROD_FILE)), exist_ok=True)
            Image.fromarray(self.rod_new.astype(np.uint8)).save(ROD_FILE)
            self.rod_new = None
            self.log("낚싯대를 기억했어요.")

    def give_up(self, why):
        self.on = False
        self.log("■ 자동 낚시 꺼짐")
        self.log(why)   # 창에는 마지막 기록만 보이므로 이유를 나중에 쓴다
        return False

    # ── 한 단계씩 ──
    def run(self):
        while True:
            try:
                self.step()
            except Exception as e:   # 한 번 실패해도 계속 돈다
                self.log(f"자동 낚시 오류: {e}")
                time.sleep(1)
            finally:
                self._button(False)
                self.give_back()

    def step(self):
        hwnd = ws.find_roblox_window()
        if not hwnd or not self.ready(hwnd):
            self.idle = 0
            time.sleep(0.1)
            return
        img = ws.capture(hwnd)
        if img is None:
            time.sleep(0.2)
            return
        if find_bite(img):
            self.reel(hwnd, img)
            return
        slots = ws.read_slots(img)
        self.idle = self.idle + 1 if self.hotbar_shown(img, slots) else 0
        if self.idle >= 3:                       # 핫바가 계속 보임 = 던질 차례
            self.idle = 0
            if self.cast_at:                     # 던졌는데 입질 없이 돌아옴 = 벽 등에 걸림
                self.cast_at = None
                self.failed(hwnd, "줄이 바로 돌아왔어요")
            elif self.hold_rod(img, slots):      # 던지기 직전마다 낚싯대를 들고 있는지 확인
                self.cast(hwnd, img)
            return
        if self.cast_at and time.time() - self.cast_at > self.WAIT_MAX:
            self.log("입질이 없어 줄을 거두고 다시 던집니다.")
            self.cast_at = time.time()
            self.aim(hwnd, img)
            time.sleep(0.05)
            if self.on_game(hwnd):
                self.click()
        time.sleep(0.06)

    def covered(self):
        """다른 창이 낚시할 자리를 가리고 있을 때: 한 번만 알리고 기다린다."""
        if time.time() - self.warned > 30:
            self.log("다른 창이 게임 가운데를 가리고 있어 못 던져요. 창을 옆으로 옮겨 주세요.")
            self.warned = time.time()
        time.sleep(1)

    def click(self):
        self._button(True)
        time.sleep(0.03)
        self._button(False)

    def cast(self, hwnd, img):
        """길게 눌러 게이지를 채우고, 액체가 금색 띠에 들어갈 때 놓는다."""
        self.aim(hwnd, img)
        time.sleep(0.08)
        if not self.ready(hwnd):
            return
        if not self.on_game(hwnd):
            self.covered()
            return
        self._button(True)
        t0 = time.time()
        gauge, pts, how, tries = None, [], "timeout", 1
        while self.ready(hwnd) and time.time() - t0 < (5.0 if gauge else 0.4):
            t = time.time()
            img = ws.capture(hwnd)
            if img is None:
                continue
            t = (t + time.time()) / 2            # 화면을 찍은 시각
            if gauge is None:
                gauge = find_gauge(img)
                if gauge is None:
                    if time.time() - t0 > 0.35 and tries < self.PRESSES:
                        self._button(False)      # 보상 직후 첫 누르기는 게임이 무시하므로 바로 다시 누른다
                        time.sleep(0.12)
                        if not self.ready(hwnd) or not self.on_game(hwnd):
                            return
                        self._button(True)
                        t0, tries = time.time(), tries + 1
                    time.sleep(0.01)
                    continue
            _, _, yt, yb = gauge
            goal = yb - 0.35 * (yb - yt)         # 띠의 아래쪽 1/3 지점
            y = fill_top(img, gauge)
            pts = (pts + [(t, y)])[-6:]
            if y <= yb + 2:                      # 벌써 띠에 닿음
                how = "touch"
                break
            if len(pts) >= 4:
                ts = np.array([p[0] - t for p in pts])
                c = np.polyfit(ts, [p[1] for p in pts], 2 if len(pts) >= 5 else 1)
                look = np.arange(0, 0.15, 0.002)
                hit = np.nonzero(np.polyval(c, look) <= goal)[0]
                if len(hit):
                    eta = t + look[hit[0]] - time.time()
                    if eta < 0.05:               # 다음 화면을 볼 틈이 없으니 때맞춰 놓는다
                        time.sleep(max(0.0, eta))
                        how = "timed"
                        break
        self._button(False)
        if self.debug:
            self.debug(f"cast {how} press={tries} {time.time() - t0:.2f}s gauge={gauge} pts={[(round(a - t0, 2), b) for a, b in pts]}")
        if gauge is None:
            if self.ready(hwnd):
                self.failed(hwnd, "던지기 게이지가 안 나와요")
            return
        self.give_back()
        self.save_rod()
        self.cast_at = time.time()
        time.sleep(0.6)

    def failed(self, hwnd, why):
        """못 던졌을 때: 한 번은 그대로 다시 해 보고, 또 안 되면 벽에서 살짝 비켜선다."""
        self.fails += 1
        if self.fails >= self.MAX_FAILS:
            self.give_up("벽에 막힌 것 같아요. 벽에서 떨어져 낚싯대를 들고 다시 켜 주세요.")
            return
        time.sleep(0.6)
        if self.fails >= 2 and self.ready(hwnd):
            key = "SDWA"[(self.fails - 2) % 4]   # 뒤 → 오른쪽 → 앞 → 왼쪽
            self.log(f"{why}. 벽에서 살짝 비켜서 다시 던집니다.")
            ws.key(MOVE_SCAN[key], False)
            time.sleep(self.STEP)
            ws.key(MOVE_SCAN[key], True)
            time.sleep(0.5)

    def reel(self, hwnd, img):
        """연타 막대가 사라질 때까지 빠르게 클릭한다."""
        self.aim(hwnd, img)
        t0, seen, n = time.time(), time.time(), 0
        while self.ready(hwnd) and time.time() - seen < 0.25 and time.time() - t0 < 40:
            if self.on_game(hwnd):
                self.click()
                n += 1
            img = ws.capture(hwnd)
            if img is not None and find_bite(img):
                seen = time.time()
            time.sleep(0.02)
        self.give_back()
        if self.ready(hwnd):
            self.catches += 1
            self.fails = 0
            self.count_reward(hwnd)
        if self.debug:
            self.debug(f"reel {time.time() - t0:.2f}s clicks={n}")
        self.cast_at, self.idle = None, 0

    def count_reward(self, hwnd):
        """보상 이름을 읽어 기록하고, 공허의 진주면 개수를 알린다.
        이름은 같은 글자를 두 번 읽어야 인정하고, 개수는 여러 번 읽어 가장 많이 나온 숫자를 쓴다."""
        if self.readers is None:
            self.readers = [r for r in (reward_read.make_reader("ko"), reward_read.make_reader()) if r]
        t0, last, text, votes = time.time(), "", "", []
        while self.readers and self.ready(hwnd) and time.time() - t0 < 2.3:
            img = ws.capture(hwnd)
            now = reward_read.read_reward(self.readers[0], img) if img is not None else ""
            if now and reward_read.is_pearl(now):
                text = now
                votes += reward_read.count_votes(self.readers, img)
                if len(votes) >= 10:
                    break
            elif now and now == last:
                text = now
                break
            last = now
            time.sleep(0.08)
        n = Counter(votes).most_common(1)[0][0] if votes else 0
        if text and reward_read.is_pearl(text):
            text = f"{n}x 공허의 진주" if n else "공허의 진주 (개수를 못 읽어 더하지 않았어요)"
        self.log(f"낚시 {self.catches}번째: {text or '보상을 못 읽었어요'}")
        if n and self.on_pearls:
            self.on_pearls(n)

    def start_fishing(self):
        self.reset()
        self.on = True

    def stop(self):
        self.on = False   # 누르던 버튼은 이 스레드가 바로 뗀다
