from ..measure import fit_text
from .base import Ctx, Rect, place


def centered_group(ctx: Ctx, blocks: list[dict], gap: float = 24, area: Rect | None = None, align: str = "center",
                   bias: float = 0.45) -> None:
    """Stack text blocks (each fitted to its own max height) and place the group in the area's optical centre."""
    a = area or ctx.area
    fits = []
    for b in blocks:
        bold = b.get("bold", False) and ctx.bold_ok(b["family"])
        fits.append(fit_text(b["paras"], b["family"], bold, a.w, b["max_h"], b["size_max"], b["size_min"], b["line_height"]))
    heights = [f.height + 4 if f.fits else b["max_h"] for b, f in zip(blocks, fits)]
    total = sum(heights) + sum(b.get("gap_after", gap) for b in blocks[:-1])
    y = place(a.y, a.bottom, total, bias)
    for b, f, h in zip(blocks, fits, heights):
        ctx.text_el(a.x, y, a.w, h, b["paras"], role=b["role"], family=b["family"], size_max=f.size, size_min=b["size_min"],
                    color=b["color"], bold=b.get("bold", False), align=align, line_height=b["line_height"])
        y += h + b.get("gap_after", gap)
