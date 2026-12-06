from .base import Ctx, Rect, fit_aspect, image_caption, place


def layout(ctx: Ctx, c: dict) -> None:
    a = ctx.area
    t = ctx.title(c.get("title", ""), size_max=38, size_min=28)
    top = t["y"] + t["h"] + 28
    caption = image_caption(ctx, c)
    cap_h = 40 if caption else 0
    asset = (c.get("image") or {}).get("asset_id", "")
    info = ctx.images.get(asset)
    box = Rect(a.x, top, a.w, a.bottom - top - cap_h)
    if info:
        aspect = max(4 / 3, min(2.4, info["width"] / max(1, info["height"])))
        box = fit_aspect(box, aspect)
        y = place(top, a.bottom, box.h + cap_h, 0.3)
        box = Rect(box.x, y, box.w, box.h)
        ctx.image_el(box.x, box.y, box.w, box.h, asset)
    if caption:
        ctx.text_el(a.x, box.bottom + 12, a.w, 28, [caption], role="caption", family=ctx.body_font, size_max=18, size_min=12,
                    color=ctx.muted, align="center", line_height=1.4)
