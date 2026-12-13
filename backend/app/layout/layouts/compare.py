"""compare: two cards side by side, each with a coloured title band and bold-title + text items."""
from .base import FS, LH_BODY, Ctx, column_height, fit_columns, page_frame, place, stack

GAP = 40
PAD = 24
BAND_PY = 14


def layout(ctx: Ctx, c: dict) -> None:
    body = page_frame(ctx, c)
    cols_in = (c.get("columns") or [])[:2]
    n = max(1, len(cols_in))
    w = (body.w - GAP * (n - 1)) / n
    inner = w - 2 * PAD
    bands = [ctx.accent_at(i) for i in range(n)]
    head_specs = {"h": {"family": ctx.title_font, "bold": True, "fs": FS["sub"], "lh": 1.3, "gap": 0}}
    heads = [[{"key": "h", "paras": [col.get("title", "")]}] for col in cols_in]
    hsz, hhs, _ = fit_columns(ctx, heads, inner, 90, head_specs)
    band_h = max((h[0] for h in hhs), default=30) + 2 * BAND_PY
    specs = {"t": {"family": ctx.body_font, "bold": True, "fs": (21, 17), "lh": 1.4, "gap": 4, "color": ctx.text_on(ctx.card)},
             "b": {"family": ctx.body_font, "bold": False, "fs": FS["body"], "lh": LH_BODY, "gap": 16, "color": ctx.text_on(ctx.card, True)}}
    cols = []
    for col in cols_in:
        blocks = []
        for it in (col.get("items") or [])[:4]:
            blocks.append({"key": "t", "paras": [it.get("title", "")], "role": "item_title"})
            blocks.append({"key": "b", "paras": [it["text"]] if it.get("text") else [], "role": "item_text"})
        cols.append(blocks)
    sizes, hs, ok = fit_columns(ctx, cols, inner, body.h, specs, extra_h=band_h + 2 * PAD)
    if not ok:
        ctx.overflow = True
    card_h = min(body.h, max((column_height(col, h, specs) for col, h in zip(cols, hs)), default=0) + band_h + 2 * PAD + 4)
    y = place(body.y, body.bottom, card_h)
    for i, col in enumerate(cols_in):
        x = body.x + i * (w + GAP)
        ctx.card_box(x, y, w, card_h)
        r = ctx.card_radius
        ctx.rect(x, y, w, band_h, bands[i], radius=r, role="band")
        if r:
            ctx.rect(x, y + band_h / 2, w, band_h / 2, bands[i], radius=0, role="band")
        ctx.text_fixed(x + PAD, y, inner, band_h, [col.get("title", "")], role="header", family=ctx.title_font, size=hsz["h"],
                       color=ctx.on(bands[i]), bold=True, valign="middle", line_height=1.3)
        stack(ctx, x + PAD, y + band_h + PAD, inner, cols[i], hs[i], sizes, specs)
