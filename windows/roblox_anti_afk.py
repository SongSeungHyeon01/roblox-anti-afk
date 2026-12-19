"""
로블록스 잠수(AFK) 방지 스크립트 - 계란 훔치기 런닝머신용

동작 방식
  - 몇 분마다 로블록스 창을 잠깐 앞으로 불러와서 카메라 줌 키(I -> O)를 한 번씩 누릅니다.
    줌인 한 칸 + 줌아웃 한 칸이라 화면은 그대로이고, 캐릭터는 움직이지 않습니다.
    (점프나 이동 키는 런닝머신에서 떨어질 수 있어서 쓰지 않습니다.)
  - 키를 누른 뒤에는 원래 쓰던 창으로 바로 돌아갑니다.
  - 내가 PC로 타자를 치는 중이면 손을 뗄 때까지(최대 5분) 기다렸다가 누릅니다.
    그래서 다른 작업 중에 입력이 로블록스로 새어 들어가는 일을 줄입니다.
  - 로블록스 창이 이미 맨 앞이고 내가 직접 조작 중이면 아무것도 하지 않습니다.

사용법
  python roblox_anti_afk.py              # 기본: 약 8분마다 (7~9분 사이 무작위)
  python roblox_anti_afk.py --interval 5 # 약 5분마다
  python roblox_anti_afk.py --once       # 한 번만 누르고 종료 (시험용)
  python roblox_anti_afk.py --test-key I # 키 하나만 누르고 종료 (전달 확인용)
  끄기: 이 창에서 Ctrl+C, 또는 창 닫기
"""

import argparse
import ctypes
import ctypes.wintypes as wt
import random
import sys
import time
from datetime import datetime

user32 = ctypes.WinDLL("user32", use_last_error=True)
kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

ROBLOX_EXE = "robloxplayerbeta.exe"

# 스캔코드 (로블록스는 스캔코드 입력을 안정적으로 받음)
SCAN = {"I": 0x17, "O": 0x18, "1": 0x02, "3": 0x04}

INPUT_KEYBOARD = 1
KEYEVENTF_KEYUP = 0x0002
KEYEVENTF_SCANCODE = 0x0008
SW_RESTORE = 9
SW_MINIMIZE = 6
PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
ULONG_PTR = ctypes.c_size_t


class KEYBDINPUT(ctypes.Structure):
    _fields_ = [("wVk", wt.WORD), ("wScan", wt.WORD), ("dwFlags", wt.DWORD),
                ("time", wt.DWORD), ("dwExtraInfo", ULONG_PTR)]


class MOUSEINPUT(ctypes.Structure):
    _fields_ = [("dx", wt.LONG), ("dy", wt.LONG), ("mouseData", wt.DWORD),
                ("dwFlags", wt.DWORD), ("time", wt.DWORD), ("dwExtraInfo", ULONG_PTR)]


class HARDWAREINPUT(ctypes.Structure):
    _fields_ = [("uMsg", wt.DWORD), ("wParamL", wt.WORD), ("wParamH", wt.WORD)]


class _INPUTUNION(ctypes.Union):
    _fields_ = [("ki", KEYBDINPUT), ("mi", MOUSEINPUT), ("hi", HARDWAREINPUT)]


class INPUT(ctypes.Structure):
    _fields_ = [("type", wt.DWORD), ("u", _INPUTUNION)]


class LASTINPUTINFO(ctypes.Structure):
    _fields_ = [("cbSize", wt.UINT), ("dwTime", wt.DWORD)]


WNDENUMPROC = ctypes.WINFUNCTYPE(wt.BOOL, wt.HWND, wt.LPARAM)
user32.EnumWindows.argtypes = [WNDENUMPROC, wt.LPARAM]
user32.GetWindowThreadProcessId.argtypes = [wt.HWND, ctypes.POINTER(wt.DWORD)]
user32.GetWindowThreadProcessId.restype = wt.DWORD
user32.SendInput.argtypes = [wt.UINT, ctypes.POINTER(INPUT), ctypes.c_int]
kernel32.OpenProcess.restype = wt.HANDLE
kernel32.QueryFullProcessImageNameW.argtypes = [wt.HANDLE, wt.DWORD, wt.LPWSTR, ctypes.POINTER(wt.DWORD)]


def log(msg):
    print(f"[{datetime.now():%H:%M:%S}] {msg}", flush=True)


def process_name(pid):
    h = kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
    if not h:
        return ""
    try:
        buf = ctypes.create_unicode_buffer(1024)
        size = wt.DWORD(len(buf))
        if kernel32.QueryFullProcessImageNameW(h, 0, buf, ctypes.byref(size)):
            return buf.value.rsplit("\\", 1)[-1].lower()
        return ""
    finally:
        kernel32.CloseHandle(h)


def find_roblox_window():
    """실행 중인 로블록스 게임 창(RobloxPlayerBeta.exe)을 찾는다."""
    found = []

    def cb(hwnd, _):
        if not user32.IsWindowVisible(hwnd):
            return True
        length = user32.GetWindowTextLengthW(hwnd)
        if length == 0:
            return True
        title = ctypes.create_unicode_buffer(length + 1)
        user32.GetWindowTextW(hwnd, title, length + 1)
        pid = wt.DWORD()
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        if process_name(pid.value) == ROBLOX_EXE and title.value == "Roblox":
            found.append(hwnd)
        return True

    user32.EnumWindows(WNDENUMPROC(cb), 0)
    return found[0] if found else None


def seconds_since_user_input():
    info = LASTINPUTINFO(cbSize=ctypes.sizeof(LASTINPUTINFO))
    user32.GetLastInputInfo(ctypes.byref(info))
    return (kernel32.GetTickCount() - info.dwTime) / 1000.0


def bring_to_front(hwnd):
    """윈도우는 백그라운드 프로그램이 창을 앞으로 가져오는 걸 막기 때문에,
    지금 맨 앞 창의 입력 스레드에 잠깐 붙었다가 떼는 방식으로 우회한다."""
    fg = user32.GetForegroundWindow()
    if fg == hwnd:
        return True
    this_tid = kernel32.GetCurrentThreadId()
    fg_tid = user32.GetWindowThreadProcessId(fg, None) if fg else 0
    attached = False
    if fg_tid and fg_tid != this_tid:
        attached = bool(user32.AttachThreadInput(this_tid, fg_tid, True))
    try:
        user32.BringWindowToTop(hwnd)
        user32.SetForegroundWindow(hwnd)
        user32.SetFocus(hwnd)
    finally:
        if attached:
            user32.AttachThreadInput(this_tid, fg_tid, False)
    time.sleep(0.15)
    return user32.GetForegroundWindow() == hwnd


def tap(key, hold=0.08):
    scan = SCAN[key]
    down = INPUT(type=INPUT_KEYBOARD, u=_INPUTUNION(ki=KEYBDINPUT(0, scan, KEYEVENTF_SCANCODE, 0, 0)))
    up = INPUT(type=INPUT_KEYBOARD, u=_INPUTUNION(ki=KEYBDINPUT(0, scan, KEYEVENTF_SCANCODE | KEYEVENTF_KEYUP, 0, 0)))
    user32.SendInput(1, ctypes.byref(down), ctypes.sizeof(INPUT))
    time.sleep(hold)
    user32.SendInput(1, ctypes.byref(up), ctypes.sizeof(INPUT))


def wait_for_user_pause(min_idle=2.0, max_wait=300):
    """사용자가 키보드/마우스에서 손을 뗄 때까지 기다린다 (입력이 섞이지 않게)."""
    start = time.time()
    while seconds_since_user_input() < min_idle:
        if time.time() - start > max_wait:
            log("사용자가 계속 입력 중이라 그냥 진행합니다.")
            return
        time.sleep(0.5)


def nudge(keys=("I", "O"), force=False):
    hwnd = find_roblox_window()
    if not hwnd:
        log("로블록스 창을 찾지 못했습니다. 게임이 켜져 있는지 확인하세요.")
        return False

    prev = user32.GetForegroundWindow()
    if not force and prev == hwnd and seconds_since_user_input() < 60:
        log("직접 플레이 중이라 이번엔 건너뜁니다.")
        return True

    if not force:
        wait_for_user_pause()
    prev = user32.GetForegroundWindow()
    was_minimized = bool(user32.IsIconic(hwnd))
    if was_minimized:
        user32.ShowWindow(hwnd, SW_RESTORE)
        time.sleep(0.5)

    if not bring_to_front(hwnd):
        log("로블록스 창을 앞으로 가져오지 못했습니다. 다음 차례에 다시 시도합니다.")
        return False

    for k in keys:
        tap(k)
        time.sleep(0.12)

    if was_minimized:
        user32.ShowWindow(hwnd, SW_MINIMIZE)
    elif prev and prev != hwnd:
        bring_to_front(prev)

    log(f"키 입력 완료 ({' -> '.join(keys)})")
    return True


def main():
    p = argparse.ArgumentParser(description="로블록스 잠수 방지")
    p.add_argument("--interval", type=float, default=8.0, help="누르는 간격(분), 기본 8")
    p.add_argument("--once", action="store_true", help="한 번만 실행하고 종료")
    p.add_argument("--test-key", choices=sorted(SCAN), help="키 하나만 눌러 보고 종료")
    a = p.parse_args()

    if a.test_key:
        sys.exit(0 if nudge((a.test_key,), force=True) else 1)
    if a.once:
        sys.exit(0 if nudge(force=True) else 1)

    log(f"잠수 방지 시작: 약 {a.interval:g}분마다 줌 키를 누릅니다. 끄려면 Ctrl+C")
    nudge()
    try:
        while True:
            wait = a.interval * 60 + random.uniform(-60, 60)
            wait = max(60, wait)
            log(f"다음 입력까지 {wait / 60:.1f}분")
            time.sleep(wait)
            nudge()
    except KeyboardInterrupt:
        log("종료합니다.")


if __name__ == "__main__":
    main()
