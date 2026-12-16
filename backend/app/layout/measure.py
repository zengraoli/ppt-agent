"""Text measurement with Pillow using the same TTF files the browser and PPTX use.

Line breaking: CJK may break between any characters, Latin breaks between words, no forbidden punctuation at the
start of a line (kinsoku, like CSS `line-break: strict`). Width is measured against 96% of the box to leave room
for renderer differences (task doc section 5).
"""
import re
from dataclasses import dataclass
from functools import lru_cache

from PIL import ImageFont

from ..services.fonts import ttf_for

WIDTH_FACTOR = 0.96
BULLET_INDENT_EM = 1.1
BULLET_GAP_EM = 0.5
NO_LINE_START = set("，。、；：？！）》」』】〉〕…—·％%,.;:?!)]}”’'\"～")
NO_LINE_END = set("（《「『【〈〔“‘([{")
TOKEN = re.compile(r"[A-Za-z0-9][A-Za-z0-9_\-.'’/+#@&]*\s*|\s+|.", re.S)


@lru_cache(maxsize=256)
def font(family: str, bold: bool, size: int) -> ImageFont.FreeTypeFont:
    path = ttf_for(family, bold)
    if path is None:
        raise RuntimeError("字体库为空：请先运行 python scripts/fetch_fonts.py")
    return ImageFont.truetype(str(path), size)


@lru_cache(maxsize=65536)
def _w(family: str, bold: bool, size: int, s: str) -> float:
    return font(family, bold, size).getlength(s)


def width(text: str, family: str, bold: bool, size: float) -> float:
    return _w(family, bold, round(size), text)


def wrap(text: str, family: str, bold: bool, size: float, max_w: float) -> list[str]:
    """Greedy line breaking; returns the lines (at least one)."""
    limit = max_w * WIDTH_FACTOR
    lines: list[str] = []
    cur = ""
    for tok in TOKEN.findall(text):
        cand = cur + tok
        if width(cand.rstrip(), family, bold, size) <= limit or not cur.strip():
            if width(cand.rstrip(), family, bold, size) > limit and len(tok) > 1:
                # a single word longer than the line: break it by characters
                for ch in tok:
                    if width((cur + ch).rstrip(), family, bold, size) > limit and cur.strip():
                        lines.append(cur.rstrip())
                        cur = ch.lstrip()
                    else:
                        cur += ch
                continue
            cur = cand
            continue
        # tok doesn't fit: move it to the next line, respecting kinsoku
        if tok[0] in NO_LINE_START and len(cur.rstrip()) > 1:
            carry = cur.rstrip()[-1]
            lines.append(cur.rstrip()[:-1])
            cur = carry + tok
        elif cur.rstrip() and cur.rstrip()[-1] in NO_LINE_END:
            carry = cur.rstrip()[-1]
            lines.append(cur.rstrip()[:-1])
            cur = carry + tok.lstrip()
        else:
            lines.append(cur.rstrip())
            cur = tok.lstrip()
    lines.append(cur.rstrip())
    return lines or [""]


@dataclass
class Fit:
    size: int
    height: float
    lines: int
    fits: bool


def paragraphs_height(paras: list[str], family: str, bold: bool, size: float, line_height: float, max_w: float,
                      bullet: bool = False) -> tuple[float, int]:
    total_lines = 0
    for p in paras:
        w = max_w - (BULLET_INDENT_EM * size if bullet else 0)
        total_lines += len(wrap(p, family, bold, size, w))
    gaps = (len(paras) - 1) * BULLET_GAP_EM * size if bullet and len(paras) > 1 else 0
    return total_lines * line_height * size + gaps, total_lines


def fit_text(paras: list[str], family: str, bold: bool, max_w: float, max_h: float, size_max: int, size_min: int,
             line_height: float, bullet: bool = False, max_lines: int | None = None) -> Fit:
    """Largest size in [size_min, size_max] (step 2px) whose wrapped text fits the box."""
    size = size_max
    while True:
        h, n = paragraphs_height(paras, family, bold, size, line_height, max_w, bullet)
        ok = h <= max_h and (max_lines is None or n <= max_lines)
        if ok or size <= size_min:
            return Fit(size, h, n, ok)
        size = max(size_min, size - 2)


def text_height(t: dict, max_w: float) -> tuple[float, int]:
    """Height and line count of a whole text box (a TextStyle dict with its paragraphs), paragraph by paragraph
    (v0.3.1 task doc 5.1): each paragraph may override size / font / bold / line_height and set space_before.
    A paragraph with any bold run is measured as bold (can only over-estimate). Without the new fields the result
    equals paragraphs_height()."""
    total, lines = 0.0, 0
    for i, p in enumerate(t["paragraphs"]):
        size = p.get("size", t["size"])
        bold = bool(p.get("bold", t.get("bold", False)) or any(r.get("bold") for r in p.get("runs") or []))
        w = max_w - (BULLET_INDENT_EM * size if p.get("bullet") else 0)
        n = len(wrap(p["text"], p.get("font", t["font"]), bold, size, w))
        gap = 0.0 if i == 0 else p["space_before"] if "space_before" in p else (BULLET_GAP_EM * size if p.get("bullet") else 0.0)
        total += n * p.get("line_height", t["line_height"]) * size + gap
        lines += n
    return total, lines
