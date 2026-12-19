"""
로블록스 잠수(AFK) 방지 스크립트 - 맥(macOS)용

윈도우판과 같은 방식입니다.
  - 몇 분마다 로블록스를 잠깐 맨 앞으로 가져와서 카메라 줌 키(I -> O)를 한 번씩 누릅니다.
  - 점프나 이동 키는 런닝머신에서 떨어질 수 있어서 쓰지 않습니다.
  - 키를 누른 뒤에는 원래 쓰던 앱으로 바로 돌아갑니다.
  - 내가 타자를 치는 중이면 손을 뗄 때까지(최대 5분) 기다렸다가 누릅니다.
  - 로블록스가 이미 맨 앞이고 내가 직접 조작 중이면 건너뜁니다.

처음 한 번 필요한 권한 (시스템 설정 → 개인정보 보호 및 보안)
  - 손쉬운 사용: 터미널 켜기   (키를 대신 누르기 위해)
  - 자동화: 터미널 → System Events 켜기 (첫 실행 때 묻는 창에서 '허용')

사용법
  python3 roblox_anti_afk_mac.py              # 기본: 약 8분마다
  python3 roblox_anti_afk_mac.py --interval 5 # 약 5분마다
  python3 roblox_anti_afk_mac.py --once       # 한 번만 누르고 종료 (시험용)
  끄기: 터미널에서 Ctrl+C, 또는 터미널 창 닫기
"""

import argparse
import ctypes
import ctypes.util
import random
import subprocess
import sys
import time
from datetime import datetime

ROBLOX_PROCESS = "RobloxPlayer"

# 맥 가상 키코드 (자판 위치 기준이라 한/영 상태와 상관없음)
KEY_CODE = {"I": 34, "O": 31}


def log(msg):
    print(f"[{datetime.now():%H:%M:%S}] {msg}", flush=True)


def osascript(script):
    r = subprocess.run(["osascript", "-e", script], capture_output=True, text=True)
    if r.returncode != 0:
        raise RuntimeError(r.stderr.strip())
    return r.stdout.strip()


def roblox_running():
    return subprocess.run(["pgrep", "-x", ROBLOX_PROCESS], capture_output=True).returncode == 0


def frontmost_process():
    return osascript('tell application "System Events" to get name of first process whose frontmost is true')


def set_frontmost(name):
    safe = name.replace('"', '\\"')
    osascript(f'tell application "System Events" to set frontmost of process "{safe}" to true')


def press(key):
    osascript(f'tell application "System Events" to key code {KEY_CODE[key]}')


_cg = None


def seconds_since_user_input():
    """마지막 키보드·마우스 입력 뒤로 지난 초. 못 읽으면 충분히 쉰 것으로 본다."""
    global _cg
    try:
        if _cg is None:
            _cg = ctypes.cdll.LoadLibrary(ctypes.util.find_library("CoreGraphics")
                                          or "/System/Library/Frameworks/CoreGraphics.framework/CoreGraphics")
            _cg.CGEventSourceSecondsSinceLastEventType.restype = ctypes.c_double
            _cg.CGEventSourceSecondsSinceLastEventType.argtypes = [ctypes.c_int, ctypes.c_uint32]
        # kCGEventSourceStateHIDSystemState = 1, kCGAnyInputEventType = 0xFFFFFFFF
        return _cg.CGEventSourceSecondsSinceLastEventType(1, 0xFFFFFFFF)
    except Exception:
        return 1e9


def wait_for_user_pause(min_idle=2.0, max_wait=300):
    start = time.time()
    while seconds_since_user_input() < min_idle:
        if time.time() - start > max_wait:
            log("사용자가 계속 입력 중이라 그냥 진행합니다.")
            return
        time.sleep(0.5)


def nudge(keys=("I", "O"), force=False):
    if not roblox_running():
        log("로블록스가 실행 중이 아닙니다. 게임을 켜고 다시 시도하세요.")
        return False

    try:
        prev = frontmost_process()
        if not force and prev == ROBLOX_PROCESS and seconds_since_user_input() < 60:
            log("직접 플레이 중이라 이번엔 건너뜁니다.")
            return True

        if not force:
            wait_for_user_pause()
            prev = frontmost_process()

        if prev != ROBLOX_PROCESS:
            try:
                set_frontmost(ROBLOX_PROCESS)
            except RuntimeError:
                osascript('tell application "Roblox" to activate')
            time.sleep(0.3)

        for k in keys:
            press(k)
            time.sleep(0.12)

        if prev and prev != ROBLOX_PROCESS:
            set_frontmost(prev)
    except RuntimeError as e:
        msg = str(e)
        log(f"키를 누르지 못했습니다: {msg}")
        if "1002" in msg or "not allowed" in msg.lower() or "1743" in msg:
            log("→ 시스템 설정 → 개인정보 보호 및 보안 → '손쉬운 사용'과 '자동화'에서 터미널을 허용하세요.")
        return False

    log(f"키 입력 완료 ({' -> '.join(keys)})")
    return True


def main():
    p = argparse.ArgumentParser(description="로블록스 잠수 방지 (맥)")
    p.add_argument("--interval", type=float, default=8.0, help="누르는 간격(분), 기본 8")
    p.add_argument("--once", action="store_true", help="한 번만 실행하고 종료")
    a = p.parse_args()

    if sys.platform != "darwin":
        print("이 스크립트는 맥 전용입니다. 윈도우에서는 windows 폴더의 파일을 쓰세요.")
        sys.exit(1)

    if a.once:
        sys.exit(0 if nudge(force=True) else 1)

    log(f"잠수 방지 시작: 약 {a.interval:g}분마다 줌 키를 누릅니다. 끄려면 Ctrl+C")
    nudge()
    try:
        while True:
            wait = max(60, a.interval * 60 + random.uniform(-60, 60))
            log(f"다음 입력까지 {wait / 60:.1f}분")
            time.sleep(wait)
            nudge()
    except KeyboardInterrupt:
        log("종료합니다.")


if __name__ == "__main__":
    main()
