"""Noto Sans KR 의 실제 글자 폭과 줄 높이. 구글 슬라이드가 기본으로 제공하는 글꼴이라 모든 덱이 이것을 쓴다."""
from pathlib import Path

from PIL import ImageFont

FONT = "Noto Sans KR"
_DIR = Path(__file__).resolve().parent / "fonts"
SPACING = .9            # 문단 줄 간격(배수). 이 글꼴의 기본 줄 높이가 1.448 이라 줄여 쓴다
LINE = 1.448 * SPACING  # 줄 높이 = 글자 크기 × LINE
_f = {}


def pil(px, bold=False):
    k = (px, bold)
    if k not in _f:
        _f[k] = ImageFont.truetype(str(_DIR / f"NotoSansKR-{'Bold' if bold else 'Regular'}.ttf"), px)
    return _f[k]


def width(s, pt, bold=False):
    """글의 폭(인치). 글꼴에 없는 화살표 같은 기호는 한 칸으로 센다. 3% 여유를 둔다."""
    f = pil(200, bold)
    return sum(1.0 if ord(c) in _MISSING or 0x2190 <= ord(c) < 0x2E80 and c not in "·" else f.getlength(c) / 200 for c in s) * pt / 72 * 1.03


_MISSING = {ord(c) for c in "→←↑↓≥≤─✓●○≈≠"}


def wrap(text, pt, w, bold=False):
    """어절 단위 줄바꿈. (줄 목록, 상자보다 넓은 어절 목록)"""
    out, wide = [], []
    for para in text.split("\n"):
        cur = ""
        for word in para.split(" "):
            t = f"{cur} {word}" if cur else word
            if width(t, pt, bold) <= w:
                cur = t
                continue
            if cur:
                out.append(cur)
            cur = word
            if width(word, pt, bold) > w:
                wide.append(word)
        out.append(cur)
    return out, wide
