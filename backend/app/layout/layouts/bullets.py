from ..measure import fit_text
from .base import FS, Ctx, page_frame, place

LH = 1.55


def layout(ctx: Ctx, c: dict) -> None:
    body = page_frame(ctx, c)
    points = c.get("points") or []
    f = fit_text(points, ctx.body_font, False, body.w, body.h, *FS["point"], LH, bullet=True)
    h = f.height + 4 if f.fits else body.h
    ctx.text_el(body.x, place(body.y, body.bottom, h), body.w, h, points, role="body", family=ctx.body_font, size_max=f.size,
                size_min=FS["point"][1], color=ctx.text, bullet=True, line_height=LH)
