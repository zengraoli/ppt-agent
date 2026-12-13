"""icon_cards: 2-3 cards in a row (4 -> 2x2); icon on the left, title + text on the right."""
from .base import FS, LH_BODY, LH_TITLE, Ctx, column_height, fit_columns, page_frame, place, stack

PAD = 24
ICON = 44
GAP = 24


def layout(ctx: Ctx, c: dict) -> None:
    body = page_frame(ctx, c)
    items = (c.get("items") or [])[:4]
    n = max(1, len(items))
    per_row = 2 if n == 4 else n
    rows = -(-n // per_row)
    w = (body.w - GAP * (per_row - 1)) / per_row
    inner = w - 2 * PAD - ICON - 18
    specs = {"t": {"family": ctx.title_font, "bold": True, "fs": FS["sub"], "lh": LH_TITLE, "gap": 8, "color": ctx.text_on(ctx.card)},
             "b": {"family": ctx.body_font, "bold": False, "fs": FS["body"], "lh": LH_BODY, "gap": 0, "color": ctx.text_on(ctx.card, True)}}
    cols = [[{"key": "t", "paras": [it.get("title", "")], "role": "item_title"},
             {"key": "b", "paras": [it.get("text", "")], "role": "item_text"}] for it in items]
    avail = (body.h - GAP * (rows - 1)) / rows
    sizes, hs, ok = fit_columns(ctx, cols, inner, avail, specs, extra_h=2 * PAD)
    if not ok:
        ctx.overflow = True
    card_h = min(avail, max(max((column_height(col, h, specs) for col, h in zip(cols, hs)), default=0), ICON) + 2 * PAD + 4)
    total = rows * card_h + GAP * (rows - 1)
    y0 = place(body.y, body.bottom, total)
    for i, (it, col) in enumerate(zip(items, cols)):
        r, k = divmod(i, per_row)
        x, y = body.x + k * (w + GAP), y0 + r * (card_h + GAP)
        ctx.card_box(x, y, w, card_h)
        color = ctx.accent_at(i)
        if not ctx.icon_el(x + PAD, y + PAD, ICON, it.get("icon"), color):
            ctx.rect(x + PAD, y + PAD, ICON, ICON, color, radius=0, kind="ellipse", role="node")
            ctx.text_fixed(x + PAD, y + PAD, ICON, ICON, [str(i + 1)], role="number", family=ctx.title_font, size=20, color=ctx.on(color),
                           bold=True, align="center", valign="middle", line_height=1.2)
        stack(ctx, x + PAD + ICON + 18, y + PAD, inner, col, hs[i], sizes, specs)


