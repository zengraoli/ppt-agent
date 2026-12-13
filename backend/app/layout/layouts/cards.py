from .base import FS, LH_BODY, LH_TITLE, Ctx, column_height, fit_columns, page_frame, place, stack

PAD = 24


def layout(ctx: Ctx, c: dict) -> None:
    body = page_frame(ctx, c)
    items = (c.get("items") or [])[:4]
    n = max(1, len(items))
    gap = 24 if n > 2 else 32
    w = (body.w - gap * (n - 1)) / n
    inner = w - 2 * PAD
    tf, tb = ctx.title_font, True
    specs = {"t": {"family": tf, "bold": tb, "fs": FS["sub"], "lh": LH_TITLE, "gap": 12, "color": ctx.text_on(ctx.card)},
             "b": {"family": ctx.body_font, "bold": False, "fs": FS["body"], "lh": LH_BODY, "gap": 0, "color": ctx.text_on(ctx.card, True)}}
    cols = [[{"key": "t", "paras": [it.get("title", "")], "role": "item_title"},
             {"key": "b", "paras": [it.get("text", "")], "role": "item_text"}] for it in items]
    sizes, hs, ok = fit_columns(ctx, cols, inner, body.h, specs, extra_h=2 * PAD)
    if not ok:
        ctx.overflow = True
    card_h = min(body.h, max(column_height(col, h, specs) for col, h in zip(cols, hs)) + 2 * PAD + 4) if hs else 0
    y = place(body.y, body.bottom, card_h)
    for i, col in enumerate(cols):
        x = body.x + i * (w + gap)
        ctx.card_box(x, y, w, card_h)
        stack(ctx, x + PAD, y + PAD, inner, col, hs[i], sizes, specs)
