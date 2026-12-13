from .base import FS, Ctx, Rect, fit_aspect, image_caption, page_frame, place


def layout(ctx: Ctx, c: dict) -> None:
    body = page_frame(ctx, c)  # title (template slot aware); big_image has no page number
    caption = image_caption(ctx, c)
    cap_h = 40 if caption else 0
    asset = (c.get("image") or {}).get("asset_id", "")
    info = ctx.images.get(asset)
    box = Rect(body.x, body.y, body.w, body.h - cap_h)
    if info:
        aspect = max(4 / 3, min(2.4, info["width"] / max(1, info["height"])))
        box = fit_aspect(box, aspect)
        y = place(body.y, body.bottom, box.h + cap_h, 0.3)
        box = Rect(box.x, y, box.w, box.h)
        ctx.image_el(box.x, box.y, box.w, box.h, asset)
    if caption:
        ctx.text_el(body.x, box.bottom + 12, body.w, 28, [caption], role="caption", family=ctx.body_font, size_max=FS["small"][0] + 3,
                    size_min=12, color=ctx.muted, align="center", line_height=1.4)
