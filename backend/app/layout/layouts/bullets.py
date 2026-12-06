from ..measure import fit_text
from .base import Ctx, place

GAP = 40


def layout(ctx: Ctx, c: dict) -> None:
    a = ctx.area
    t = ctx.title(c.get("title", ""))
    top = t["y"] + t["h"] + GAP
    points = c.get("points") or []
    region_h = a.bottom - top
    f = fit_text(points, ctx.body_font, False, a.w, region_h, 30, 18, 1.6, bullet=True)
    h = f.height + 4 if f.fits else region_h
    ctx.text_el(a.x, place(top, a.bottom, h), a.w, h, points, role="body", family=ctx.body_font, size_max=f.size,
                size_min=16, color=ctx.text, bullet=True, line_height=1.6)
