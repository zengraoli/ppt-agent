"""Colour helpers: WCAG contrast, blending, and the real background colour of a template image."""
from functools import lru_cache
from pathlib import Path

from PIL import Image


def hex_rgb(c: str) -> tuple[int, int, int]:
    c = c.lstrip("#")
    return int(c[0:2], 16), int(c[2:4], 16), int(c[4:6], 16)


def rgb_hex(r: float, g: float, b: float) -> str:
    return "#{:02X}{:02X}{:02X}".format(*(max(0, min(255, round(v))) for v in (r, g, b)))


def blend(a: str, b: str, t: float) -> str:
    """t=0 -> a, t=1 -> b."""
    (r1, g1, b1), (r2, g2, b2) = hex_rgb(a), hex_rgb(b)
    return rgb_hex(r1 + (r2 - r1) * t, g1 + (g2 - g1) * t, b1 + (b2 - b1) * t)


def luminance(c: str) -> float:
    def ch(v: int) -> float:
        v = v / 255
        return v / 12.92 if v <= 0.03928 else ((v + 0.055) / 1.055) ** 2.4
    r, g, b = hex_rgb(c)
    return 0.2126 * ch(r) + 0.7152 * ch(g) + 0.0722 * ch(b)


def contrast(a: str, b: str) -> float:
    la, lb = sorted((luminance(a), luminance(b)), reverse=True)
    return (la + 0.05) / (lb + 0.05)


def ensure_contrast(color: str, bg: str, ratio: float) -> str:
    """Return color if it already contrasts enough with bg, otherwise move it towards white/black until it does."""
    if contrast(color, bg) >= ratio:
        return color
    target = "#FFFFFF" if luminance(bg) < 0.4 else "#000000"
    for i in range(1, 21):
        c = blend(color, target, i / 20)
        if contrast(c, bg) >= ratio:
            return c
    return target


def pick_accent(candidates: list[str], bg: str, ratio: float = 3.0) -> str:
    """First candidate that meets the ratio; else the first one adjusted until it does."""
    for c in candidates:
        if c and contrast(c, bg) >= ratio:
            return c
    return ensure_contrast(candidates[0], bg, ratio)


@lru_cache(maxsize=64)
def image_bg_color(path: str, x: float, y: float, w: float, h: float) -> str | None:
    """Average colour of the safe area of a background image (what text actually sits on)."""
    p = Path(path)
    if not p.exists():
        return None
    im = Image.open(p).convert("RGB")
    W, H = im.size
    box = (int(x * W), int(y * H), max(int(x * W) + 1, int((x + w) * W)), max(int(y * H) + 1, int((y + h) * H)))
    small = im.crop(box).resize((32, 18))
    px = list(small.getdata())
    n = len(px)
    return rgb_hex(sum(p[0] for p in px) / n, sum(p[1] for p in px) / n, sum(p[2] for p in px) / n)
