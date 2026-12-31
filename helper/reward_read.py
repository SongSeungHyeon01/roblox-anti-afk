"""낚시 보상 읽기: 보상 이름과 공허의 진주 개수.

글자는 윈도우에 들어 있는 글자 읽기 기능(OCR)으로 이 컴퓨터 안에서만 읽고, 저장하지 않는다.
"""

import asyncio
import re
from difflib import SequenceMatcher

import numpy as np
from PIL import Image

try:
    import winrt.windows.foundation               # noqa: F401  (글자 읽기가 안에서 쓴다)
    import winrt.windows.foundation.collections  # noqa: F401
    from winrt.windows.globalization import Language
    from winrt.windows.graphics.imaging import BitmapPixelFormat, SoftwareBitmap
    from winrt.windows.media.ocr import OcrEngine
    from winrt.windows.storage.streams import DataWriter
except ImportError:
    OcrEngine = None

def alike(a, b):
    return SequenceMatcher(None, a.lower(), b.lower()).ratio()


def make_reader(first="en-US"):
    """글자 읽기 엔진. 이 컴퓨터에서 쓸 수 없으면 None."""
    if OcrEngine is None:
        return None
    for tag in (first, "en-US", "ko"):
        lang = Language(tag)
        if OcrEngine.is_language_supported(lang):
            return OcrEngine.try_create_from_language(lang)
    return OcrEngine.try_create_from_user_profile_languages()


def read_text(reader, gray):
    """흑백 그림의 글자를 위에서 아래 순서의 줄 목록으로."""
    h, w = gray.shape
    writer = DataWriter()
    writer.write_bytes(np.dstack([gray, gray, gray, np.full_like(gray, 255)]).tobytes())
    bmp = SoftwareBitmap.create_copy_from_buffer(writer.detach_buffer(), BitmapPixelFormat.BGRA8, w, h)

    async def go():
        return await reader.recognize_async(bmp)

    words = [(b.y + b.height / 2, b.x, b.height, x.text)
             for line in asyncio.run(go()).lines for x in line.words for b in [x.bounding_rect]]
    words.sort()
    rows = []
    for y, x, hh, text in words:
        if rows and y - rows[-1][0] < max(6, hh * 0.6):
            rows[-1][1].append((x, text))
        else:
            rows.append([y, [(x, text)]])
    return [" ".join(t for _, t in sorted(r)) for _, r in rows]


def reward_mask(img):
    """낚시 보상 이름의 흰 글자만 남긴 그림. 글자가 없으면 None."""
    H, W, _ = img.shape
    c = img[int(H * 0.33):int(H * 0.44), int(W * 0.33):int(W * 0.67)]
    white = c.min(axis=2) >= 200          # 보상 이름은 검은 테두리의 흰 글자
    if not 0.01 < white.mean() < 0.4:
        return None
    return np.where(white, 0, 255).astype(np.uint8)


def read_reward(reader, img):
    """낚시 보상 이름 줄 (예: "7x 공허의 진주"). 없으면 빈 글자."""
    mask = reward_mask(img)
    return "" if mask is None else " ".join(read_text(reader, mask)).strip()


def is_pearl(text):
    return "진주" in text.replace(" ", "") or any(alike(w, "pearl") >= 0.7 for w in text.split())


def leading_count(text):
    """맨 앞의 "7x" 같은 개수. 숫자로 못 읽었으면 None."""
    m = re.match(r"\s*([0-9OoIl]{1,4})\s*[xX×)*]", text)
    n = int(re.sub("[Oo]", "0", re.sub("[Il]", "1", m.group(1)))) if m else 0
    return n or None


def count_votes(readers, img):
    """크기와 읽는 방식을 바꿔 가며 개수를 여러 번 읽은 결과들 (못 읽은 것은 뺀다)."""
    mask = reward_mask(img)
    if mask is None:
        return []
    out = []
    for k in (1.0, 1.5, 0.75):
        a = mask if k == 1.0 else np.asarray(Image.fromarray(mask).resize(
            (int(mask.shape[1] * k), int(mask.shape[0] * k)), Image.LANCZOS))
        out += [leading_count(" ".join(read_text(r, a))) for r in readers]
    return [n for n in out if n]
