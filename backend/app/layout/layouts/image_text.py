from ..measure import fit_text
from .base import Ctx, Rect, fit_aspect, image_caption, place

GAP = 48


def layout(ctx: Ctx, c: dict) -> None:
    a = ctx.area
    t = ctx.title(c.get("title", ""))
    top = t["y"] + t["h"] + 40
    region = Rect(a.x, top, a.w, a.bottom - top)
    asset = (c.get("image") or {}).get("asset_id", "")
    info = ctx.images.get(asset)
    side = c.get("image_side") or "right"
    img_w = region.w * 0.5
    caption = image_caption(ctx, c)
    cap_h = 30 if caption else 0
    text_w = region.w - img_w - GAP
    points = c.get("points") or []
    f = fit_text(points, ctx.body_font, False, text_w, region.h, 28, 18, 1.6, bullet=True)
    text_h = f.height + 4 if f.fits else region.h
    img_x = region.right - img_w if side == "right" else region.x
    if info:
        aspect = max(1.0, min(16 / 9, info["width"] / max(1, info["height"])))
        box = fit_aspect(Rect(img_x, region.y, img_w, region.h - cap_h), aspect)
        block_h = max(box.h + cap_h, text_h)
        y0 = place(region.y, region.bottom, block_h)
        iy = y0 + (block_h - box.h - cap_h) / 2
        ctx.image_el(box.x, iy, box.w, box.h, asset)
        if caption:
            ctx.text_el(box.x, iy + box.h + 8, box.w, 22, [caption], role="caption", family=ctx.body_font, size_max=14,
                        size_min=12, color=ctx.muted, line_height=1.4)
        ty = y0 + (block_h - text_h) / 2
    else:
        ty = place(region.y, region.bottom, text_h)
    text_x = region.x if side == "right" else region.x + img_w + GAP
    ctx.text_el(text_x, ty, text_w, text_h, points, role="body", family=ctx.body_font, size_max=f.size, size_min=16,
                color=ctx.text, bullet=True, line_height=1.6)
