from .base import Ctx, Rect, fit_aspect
from .measure_helpers import centered_group


def blocks(ctx: Ctx, c: dict, h: float, big: int) -> list[dict]:
    out = [dict(paras=[c.get("title", "")], role="title", family=ctx.title_font, size_max=big, size_min=36, color=ctx.text,
                bold=True, line_height=1.3, max_h=h * 0.5, gap_after=28)]
    if c.get("subtitle"):
        out.append(dict(paras=[c["subtitle"]], role="subtitle", family=ctx.body_font, size_max=28, size_min=18,
                        color=ctx.muted, line_height=1.5, max_h=h * 0.3))
    return out


def layout(ctx: Ctx, c: dict) -> None:
    a = ctx.area
    img = (c.get("image") or {}).get("asset_id")
    if img and img in ctx.images:
        iw = a.w * 0.44
        info = ctx.images[img]
        box = fit_aspect(Rect(a.right - iw, a.y, iw, a.h), max(0.75, min(1.6, info["width"] / max(1, info["height"]))))
        ctx.image_el(box.x, box.y, box.w, box.h, img)
        left = Rect(a.x, a.y, a.w - iw - 48, a.h)
        centered_group(ctx, blocks(ctx, c, a.h, 54), area=left, align="left")
        return
    centered_group(ctx, blocks(ctx, c, a.h, 60), align=ctx.align)
