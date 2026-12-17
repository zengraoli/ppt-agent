import re

from ..measure import Fit, fit_text, paragraphs_height, wrap
from .base import Ctx, Rect, place


SHORT_LAST = 2     # a title whose last line has at most this many characters ...
SHRINK_MIN = 0.8   # ... gets a smaller size (down to 80% of the fitted one, never below size_min) when that saves the line


def avoid_short_last_line(b: dict, bold: bool, w: float, f: Fit) -> Fit:
    """v0.3.2 F5: "社区共享工具图书馆试点提 / 案" -> one line less, if a size >= 80% of the fitted one (and >= size_min) does it.
    Titles on one line, or whose last line has 3+ characters, are left exactly as they were."""
    if not f.fits or f.lines < 2 or len(b["paras"]) != 1:
        return f
    last = wrap(b["paras"][0], b["family"], bold, f.size, w)[-1]
    if len(re.sub(r"\s", "", last)) > SHORT_LAST:
        return f
    size = f.size - 2
    floor = max(b["size_min"], int(f.size * SHRINK_MIN))
    while size >= floor:
        h, n = paragraphs_height(b["paras"], b["family"], bold, size, b["line_height"], w)
        if n < f.lines and h <= b["max_h"]:
            return Fit(size, h, n, True)
        size -= 2
    return f


def centered_group(ctx: Ctx, blocks: list[dict], gap: float = 24, area: Rect | None = None, align: str = "center",
                   bias: float = 0.45) -> None:
    """Stack text blocks (each fitted to its own max height) and place the group in the area's optical centre."""
    a = area or ctx.area
    fits = []
    for b in blocks:
        bold = b.get("bold", False) and ctx.bold_ok(b["family"])
        f = fit_text(b["paras"], b["family"], bold, a.w, b["max_h"], b["size_max"], b["size_min"], b["line_height"])
        fits.append(avoid_short_last_line(b, bold, a.w, f) if b.get("role") == "title" else f)
    heights = [f.height + 4 if f.fits else b["max_h"] for b, f in zip(blocks, fits)]
    total = sum(heights) + sum(b.get("gap_after", gap) for b in blocks[:-1])
    y = place(a.y, a.bottom, total, bias)
    for b, f, h in zip(blocks, fits, heights):
        ctx.text_el(a.x, y, a.w, h, b["paras"], role=b["role"], family=b["family"], size_max=f.size, size_min=b["size_min"],
                    color=b["color"], bold=b.get("bold", False), align=align, line_height=b["line_height"])
        y += h + b.get("gap_after", gap)
