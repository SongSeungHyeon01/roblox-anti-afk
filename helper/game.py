"""로블록스 창 읽기(화면·핫바)와 키보드·마우스 입력. 화면은 로블록스 창만 읽는다."""
import ctypes
import ctypes.wintypes as wt
import time


import numpy as np
from PIL import Image

user32 = ctypes.WinDLL("user32", use_last_error=True)
kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
gdi32 = ctypes.WinDLL("gdi32", use_last_error=True)
try:
    ctypes.windll.shcore.SetProcessDpiAwareness(2)  # 화면 배율과 상관없이 실제 픽셀로 읽기
except Exception:
    user32.SetProcessDPIAware()
ROBLOX_EXE = "robloxplayerbeta.exe"

SLOT_KEYS = "1234567890"
SCAN = {"1": 0x02, "2": 0x03, "3": 0x04, "4": 0x05, "5": 0x06,
        "6": 0x07, "7": 0x08, "8": 0x09, "9": 0x0A, "0": 0x0B,
        "`": 0x29}  # ` = 로블록스 가방 열기/닫기
WM_HOTKEY = 0x0312
PM_REMOVE = 0x0001
MOD_NOREPEAT = 0x4000

INPUT_MOUSE = 0
INPUT_KEYBOARD = 1
MOUSEEVENTF_MOVE, MOUSEEVENTF_LEFTDOWN, MOUSEEVENTF_LEFTUP = 0x0001, 0x0002, 0x0004
MOUSEEVENTF_VIRTUALDESK, MOUSEEVENTF_ABSOLUTE = 0x4000, 0x8000
KEYEVENTF_KEYUP = 0x0002
KEYEVENTF_SCANCODE = 0x0008
PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
ULONG_PTR = ctypes.c_size_t

MATCH_LIMIT = 0.92  # 아이콘 차이가 이보다 작아야 같은 무기로 봄 (실측: 같은 무기 0.2~0.8, 다른 물건 1.05 이상)


class KEYBDINPUT(ctypes.Structure):
    _fields_ = [("wVk", wt.WORD), ("wScan", wt.WORD), ("dwFlags", wt.DWORD),
                ("time", wt.DWORD), ("dwExtraInfo", ULONG_PTR)]


class MOUSEINPUT(ctypes.Structure):
    _fields_ = [("dx", wt.LONG), ("dy", wt.LONG), ("mouseData", wt.DWORD),
                ("dwFlags", wt.DWORD), ("time", wt.DWORD), ("dwExtraInfo", ULONG_PTR)]


class _INPUTUNION(ctypes.Union):
    _fields_ = [("ki", KEYBDINPUT), ("mi", MOUSEINPUT)]


class INPUT(ctypes.Structure):
    _fields_ = [("type", wt.DWORD), ("u", _INPUTUNION)]


class BITMAPINFOHEADER(ctypes.Structure):
    _fields_ = [("biSize", wt.DWORD), ("biWidth", wt.LONG), ("biHeight", wt.LONG),
                ("biPlanes", wt.WORD), ("biBitCount", wt.WORD), ("biCompression", wt.DWORD),
                ("biSizeImage", wt.DWORD), ("biXPelsPerMeter", wt.LONG), ("biYPelsPerMeter", wt.LONG),
                ("biClrUsed", wt.DWORD), ("biClrImportant", wt.DWORD)]


WNDENUMPROC = ctypes.WINFUNCTYPE(wt.BOOL, wt.HWND, wt.LPARAM)
user32.EnumWindows.argtypes = [WNDENUMPROC, wt.LPARAM]
user32.GetWindowThreadProcessId.argtypes = [wt.HWND, ctypes.POINTER(wt.DWORD)]
user32.GetWindowThreadProcessId.restype = wt.DWORD
user32.SendInput.argtypes = [wt.UINT, ctypes.POINTER(INPUT), ctypes.c_int]
user32.GetDC.restype = wt.HDC
user32.GetDC.argtypes = [wt.HWND]
user32.ReleaseDC.argtypes = [wt.HWND, wt.HDC]
user32.PrintWindow.argtypes = [wt.HWND, wt.HDC, wt.UINT]
user32.ClientToScreen.argtypes = [wt.HWND, ctypes.POINTER(wt.POINT)]
user32.WindowFromPoint.argtypes = [wt.POINT]
user32.WindowFromPoint.restype = wt.HWND
user32.GetAncestor.argtypes = [wt.HWND, wt.UINT]
user32.GetAncestor.restype = wt.HWND
user32.RegisterHotKey.argtypes = [wt.HWND, ctypes.c_int, wt.UINT, wt.UINT]
user32.PeekMessageW.argtypes = [ctypes.POINTER(wt.MSG), wt.HWND, wt.UINT, wt.UINT, wt.UINT]
gdi32.CreateCompatibleDC.restype = wt.HDC
gdi32.CreateCompatibleDC.argtypes = [wt.HDC]
gdi32.CreateCompatibleBitmap.restype = wt.HBITMAP
gdi32.CreateCompatibleBitmap.argtypes = [wt.HDC, ctypes.c_int, ctypes.c_int]
gdi32.SelectObject.argtypes = [wt.HDC, wt.HGDIOBJ]
gdi32.SelectObject.restype = wt.HGDIOBJ
gdi32.GetDIBits.argtypes = [wt.HDC, wt.HBITMAP, wt.UINT, wt.UINT, ctypes.c_void_p, ctypes.c_void_p, wt.UINT]
gdi32.DeleteObject.argtypes = [wt.HGDIOBJ]
gdi32.DeleteDC.argtypes = [wt.HDC]
kernel32.OpenProcess.restype = wt.HANDLE
kernel32.QueryFullProcessImageNameW.argtypes = [wt.HANDLE, wt.DWORD, wt.LPWSTR, ctypes.POINTER(wt.DWORD)]


# ── 로블록스 창 ─────────────────────────────────────────────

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
        if title.value == "Roblox" and process_name(pid.value) == ROBLOX_EXE:
            found.append(hwnd)
        return True

    user32.EnumWindows(WNDENUMPROC(cb), 0)
    return found[0] if found else None


def is_front(hwnd):
    return hwnd and user32.GetForegroundWindow() == hwnd


def capture(hwnd):
    """로블록스 창 안쪽을 RGB 배열로 읽는다 (다른 창에 가려져 있어도 읽힘)."""
    r = wt.RECT()
    user32.GetClientRect(hwnd, ctypes.byref(r))
    w, h = r.right, r.bottom
    if w < 100 or h < 100:
        return None
    hdc = user32.GetDC(hwnd)
    mdc = gdi32.CreateCompatibleDC(hdc)
    bmp = gdi32.CreateCompatibleBitmap(hdc, w, h)
    old = gdi32.SelectObject(mdc, bmp)
    try:
        if not user32.PrintWindow(hwnd, mdc, 3):  # 창 안쪽만 + 게임 화면까지
            return None
        bi = BITMAPINFOHEADER(biSize=ctypes.sizeof(BITMAPINFOHEADER), biWidth=w, biHeight=-h,
                              biPlanes=1, biBitCount=32)
        buf = ctypes.create_string_buffer(w * h * 4)
        gdi32.GetDIBits(mdc, bmp, 0, h, buf, ctypes.byref(bi), 0)
        return np.frombuffer(buf, dtype=np.uint8).reshape(h, w, 4)[:, :, 2::-1]
    finally:
        gdi32.SelectObject(mdc, old)
        gdi32.DeleteObject(bmp)
        gdi32.DeleteDC(mdc)
        user32.ReleaseDC(hwnd, hdc)


def tap(key, hold=0.03):
    scan = SCAN[key]
    down = INPUT(type=INPUT_KEYBOARD, u=_INPUTUNION(ki=KEYBDINPUT(0, scan, KEYEVENTF_SCANCODE, 0, 0)))
    up = INPUT(type=INPUT_KEYBOARD, u=_INPUTUNION(ki=KEYBDINPUT(0, scan, KEYEVENTF_SCANCODE | KEYEVENTF_KEYUP, 0, 0)))
    user32.SendInput(1, ctypes.byref(down), ctypes.sizeof(INPUT))
    time.sleep(hold)
    user32.SendInput(1, ctypes.byref(up), ctypes.sizeof(INPUT))


def _mouse(flags, x=0, y=0):
    i = INPUT(type=INPUT_MOUSE, u=_INPUTUNION(mi=MOUSEINPUT(x, y, 0, flags, 0, 0)))
    user32.SendInput(1, ctypes.byref(i), ctypes.sizeof(INPUT))


def mouse_to(hwnd, x, y):
    """로블록스 창 안쪽 좌표 (x, y)로 마우스를 옮긴다."""
    pt = wt.POINT(int(x), int(y))
    user32.ClientToScreen(hwnd, ctypes.byref(pt))
    vx, vy = user32.GetSystemMetrics(76), user32.GetSystemMetrics(77)
    vw, vh = user32.GetSystemMetrics(78), user32.GetSystemMetrics(79)
    nx = int((pt.x - vx) * 65535 / max(1, vw - 1))
    ny = int((pt.y - vy) * 65535 / max(1, vh - 1))
    _mouse(MOUSEEVENTF_MOVE | MOUSEEVENTF_ABSOLUTE | MOUSEEVENTF_VIRTUALDESK, nx, ny)


# ── 핫바 읽기 ───────────────────────────────────────────────

def _runs(mask_1d):
    """True가 이어지는 구간들을 (시작, 끝) 목록으로."""
    m = np.concatenate(([False], mask_1d, [False]))
    d = np.diff(m.astype(np.int8))
    return list(zip(np.nonzero(d == 1)[0], np.nonzero(d == -1)[0] - 1))


def _edge_lines(white, min_len, axis):
    """흰 픽셀이 min_len 이상 곧게 이어진 선을 찾아, 붙어 있는 줄끼리 묶는다.
    axis=0: 가로선(행 단위)  → (y0, y1, x0, x1)
    axis=1: 세로선(열 단위)  → (x0, x1, y0, y1)"""
    m = white if axis == 0 else white.T
    lines = []
    for i in np.nonzero(m.sum(axis=1) >= min_len)[0]:
        for a, b in _runs(m[i]):
            if b - a + 1 < min_len:
                continue
            for k, (i0, i1, a0, b0) in enumerate(lines):
                if i - i1 <= 1 and abs(a - a0) <= 8 and abs(b - b0) <= 8:
                    lines[k] = (i0, i, min(a0, a), max(b0, b))
                    break
            else:
                lines.append((i, i, a, b))
    return lines


def find_frame(img):
    """손에 든 칸의 흰 테두리를 찾아 (x0, y0, x1, y1)을 돌려준다. 없으면 None.
    위·아래 가로선 짝과 왼쪽·오른쪽 세로선 짝을 둘 다 찾아 보므로,
    글자나 그림이 테두리 한쪽을 가려도 찾을 수 있다."""
    if img is None:
        return None
    h, w, _ = img.shape
    top = int(h * 0.70)
    band = img[top:]
    white = band.min(axis=2) >= 245
    min_len = max(20, int(h * 0.035))

    cands = []
    rows = _edge_lines(white, min_len, 0)
    for i, (ty0, ty1, tx0, tx1) in enumerate(rows):
        for by0, by1, bx0, bx1 in rows[i + 1:]:
            if abs(tx0 - bx0) <= 8 and abs(tx1 - bx1) <= 8:
                cands.append((min(tx0, bx0), ty0, max(tx1, bx1), by1, ty1 - ty0 + 1))
    cols = _edge_lines(white, min_len, 1)
    for i, (lx0, lx1, ly0, ly1) in enumerate(cols):
        for rx0, rx1, ry0, ry1 in cols[i + 1:]:
            if abs(ly0 - ry0) <= 8 and abs(ly1 - ry1) <= 8:
                cands.append((lx0, min(ly0, ry0), rx1, max(ly1, ry1), lx1 - lx0 + 1))

    best = None
    for x0, y0, x1, y1, thick in cands:
        width, height = x1 - x0 + 1, y1 - y0 + 1
        if height < min_len or abs(width - height) > max(6, height * 0.12):
            continue  # 정사각형이 아님
        t = max(2, thick)
        inner = band[y0 + t * 2: y1 - t * 2, x0 + t * 2: x1 - t * 2]
        if inner.size == 0 or (inner.min(axis=2) >= 245).mean() > 0.35:
            continue  # 안쪽까지 하얗면 테두리가 아니라 눈밭 같은 배경
        if best is None or height > best[3] - best[1]:
            best = (int(x0), int(y0 + top), int(x1), int(y1 + top))
    return best


# 칸 왼쪽 위 숫자(1 2 3 4 5 6 7 8 9 0) 모양 견본. 숫자마다 8x12 흑백 칸을 한 줄로 이어 붙임.
DIGIT_BITS = (
    "111111111111111100011111000011110000011100000111000001110000011100000111000001110000011100000111"
    "001110001111111011001111000001110000011100001110000011100001110000111000011100001111111111111111"
    "011111110111111100001110000011000001111000011111000111110000011100000111011011111111111000011000"
    "000011000001110000011000001100000010000001100100111001101110111111111111111111110000010000000100"
    "011111110111111101100000011000001111111011111111111111110000011100000011110001111111111000111000"
    "000011000011111001110000111000001111110011111111111111111110001111100011111001110111111000011000"
    "111111111111111111001110110011100000111000001100000011000001110000011000000110000011000000110000"
    "000110000111111011100111111001110111111001111110111111111100011111000111111001110111111000011000"
    "001100001111110011000110110001111111111111111111011101110000011100001110010111101111110001110000"
    "000110000111111001111111111001111110001111100011111000111110001111100111011111110111111000011000"
)
DIGITS = {d: np.array([c == "1" for c in DIGIT_BITS[i * 96:(i + 1) * 96]]).reshape(12, 8)
          for i, d in enumerate(SLOT_KEYS)}
LABEL_PITCH = 8.86      # 칸 간격 ÷ 숫자 높이 (로블록스 기본 핫바 비율, 실측)
LABEL_TO_CENTER = 0.39  # 숫자 왼쪽 위 → 칸 가운데까지 거리 ÷ 칸 간격 (실측)


def _components(mask):
    """붙어 있는 흰 점 덩어리들의 (x0, y0, x1, y1)."""
    ys, xs = np.nonzero(mask)
    pts = set(zip(ys.tolist(), xs.tolist()))
    out = []
    while pts:
        stack = [pts.pop()]
        ys_, xs_ = [stack[0][0]], [stack[0][1]]
        while stack:
            y, x = stack.pop()
            for dy in (-1, 0, 1):
                for dx in (-1, 0, 1):
                    p = (y + dy, x + dx)
                    if p in pts:
                        pts.remove(p)
                        stack.append(p)
                        ys_.append(p[0])
                        xs_.append(p[1])
        out.append((min(xs_), min(ys_), max(xs_), max(ys_)))
    return out


def _run_lengths(m):
    """각 흰 점이 속한 가로 연속 구간의 길이."""
    h, w = m.shape
    starts = m & np.concatenate([np.ones((h, 1), bool), ~m[:, :-1]], axis=1)
    ids = np.where(m, np.cumsum(starts.ravel()).reshape(h, w), 0)
    lengths = np.bincount(ids.ravel())[ids]
    lengths[~m] = 0
    return lengths


def _short_runs(mask, maxlen):
    """가로·세로로 maxlen보다 길게 이어진 흰 부분(눈밭 같은 배경)을 지운다."""
    keep = mask & (_run_lengths(mask) <= maxlen)
    return keep & (_run_lengths(keep.T).T <= maxlen)


def read_slots(img):
    """칸 번호를 읽어 {키: 칸 상자(x0, y0, x1, y1)}를 돌려준다.
    빈 칸이 숨겨져 있든, 가방이 열려 10칸이 다 보이든 번호로 정확한 위치를 안다."""
    if img is None:
        return {}
    h = img.shape[0]
    top = int(h * 0.80)
    band = img[top:]
    white = _short_runs(band.min(axis=2) >= 225, int(h * 0.02 * 1.3))
    # 칸 번호는 어두운 칸 바탕 위에 있다 → 가까이에 어두운 점이 없는 흰 점(눈밭 무늬 등)은 뺀다
    dark = band.max(axis=2) < 130
    near = dark.copy()
    for d in range(1, max(5, int(h * 0.008))):
        near[:, d:] |= dark[:, :-d]
        near[:, :-d] |= dark[:, d:]
    white &= near
    found = []
    for x0, y0, x1, y1 in _components(white):
        gh, gw = y1 - y0 + 1, x1 - x0 + 1
        if not (h * 0.006 <= gh <= h * 0.02) or gw > gh * 1.2:
            continue
        g = np.asarray(Image.fromarray(white[y0:y1 + 1, x0:x1 + 1].astype(np.uint8) * 255)
                       .resize((8, 12), Image.BILINEAR)) > 127
        score, digit = min((float(np.mean(g != t)), d) for d, t in DIGITS.items())
        if score < 0.12:
            found.append((digit, x0, y0 + top, gh))
    # 한 줄에 같은 높이로, 칸 간격의 정수배로 늘어선 숫자만 진짜 칸 번호
    best = []
    for _, ax, ay, ah in found:
        pitch = ah * LABEL_PITCH
        row = [f for f in found if abs(f[2] - ay) <= 3 and abs(f[3] - ah) <= 1.5
               and abs((f[1] - ax) / pitch - round((f[1] - ax) / pitch)) < 0.08]
        if len(row) > len(best):
            best = row
    best.sort(key=lambda f: f[1])
    keys = [f[0] for f in best]
    if len(set(keys)) != len(keys) or keys != sorted(keys, key=SLOT_KEYS.index):
        return {}  # 번호가 겹치거나 순서가 이상하면 잘못 읽은 것
    slots = {}
    for digit, x0, y0, gh in best:
        pitch = gh * LABEL_PITCH
        cx, cy = x0 + pitch * LABEL_TO_CENTER, y0 + pitch * (LABEL_TO_CENTER + 0.005)
        half = pitch * 0.49
        slots[digit] = (int(cx - half), int(cy - half), int(cx + half), int(cy + half))
    return slots


def crop_icon(img, frame):
    """테두리 안쪽 아이콘을 40x40 그림으로 잘라낸다."""
    x0, y0, x1, y1 = frame
    s = x1 - x0
    pad = int(s * 0.10)
    c = img[y0 + pad: y1 - pad, x0 + pad: x1 - pad]
    return np.asarray(Image.fromarray(np.ascontiguousarray(c)).resize((40, 40), Image.BILINEAR)).astype(float)


def icon_feature(icon):
    """배경색이 바뀌어도 비교할 수 있게, 아이콘의 '윤곽선 세기' 지도로 바꾼다."""
    g = icon.mean(axis=2)
    gx = np.zeros_like(g)
    gy = np.zeros_like(g)
    gx[:, 1:-1] = g[:, 2:] - g[:, :-2]
    gy[1:-1] = g[2:] - g[:-2]
    m = np.hypot(gx, gy)
    m[:12, :13] = 0  # 왼쪽 위 칸 번호는 무기가 아니라 자리 표시라 뺀다
    return m / (m.mean() + 1e-6)


def icon_distance(fa, fb):
    best = 1e9
    a = fa[4:36, 4:36]
    for dy in range(-3, 4):
        for dx in range(-3, 4):
            best = min(best, float(np.abs(a - fb[4 + dy:36 + dy, 4 + dx:36 + dx]).mean()))
    return best


# ── 실행 ───────────────────────────────────────────────────

def cursor():
    """마우스 커서의 화면 좌표."""
    pt = wt.POINT()
    user32.GetCursorPos(ctypes.byref(pt))
    return pt.x, pt.y


def owns_point(hwnd, x, y):
    """화면 좌표 (x, y)를 클릭하면 이 창이 눌리는지 (다른 창에 가려져 있으면 False)."""
    top = user32.WindowFromPoint(wt.POINT(int(x), int(y)))
    return bool(top) and user32.GetAncestor(top, 2) == hwnd


def poll_hotkey():
    msg = wt.MSG()
    if user32.PeekMessageW(ctypes.byref(msg), None, WM_HOTKEY, WM_HOTKEY, PM_REMOVE):
        return msg.wParam
    return None


def key(scan, up):
    """키 하나를 누르거나(up=False) 뗀다(up=True)."""
    flags = KEYEVENTF_SCANCODE | (KEYEVENTF_KEYUP if up else 0)
    i = INPUT(type=INPUT_KEYBOARD, u=_INPUTUNION(ki=KEYBDINPUT(0, scan, flags, 0, 0)))
    user32.SendInput(1, ctypes.byref(i), ctypes.sizeof(INPUT))
