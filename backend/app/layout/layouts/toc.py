from .base import Ctx, place


def layout(ctx: Ctx, c: dict) -> None:
    a = ctx.area
    t = ctx.title(c.get("title") or "目录")
    items = (c.get("points") or [])[:8]
    cols = 2 if len(items) > 4 else 1
    rows = -(-len(items) // cols) or 1
    top = t["y"] + t["h"] + 40
    row_h = int(min(112, (a.bottom - top) / rows))
    y0 = round(place(top, a.bottom, rows * row_h))
    gap = 56
    col_w = (a.w - (gap if cols == 2 else 0)) / cols
    for i, text in enumerate(items):
        col, row = divmod(i, rows)
        x = a.x + col * (col_w + gap)
        y = y0 + row * row_h
        ctx.text_el(x, y, 76, row_h, [f"{i + 1:02d}"], role="number", family=ctx.title_font, size_max=38, size_min=26,
                    color=ctx.primary, bold=True, valign="middle", line_height=1.2)
        ctx.text_el(x + 84, y, col_w - 84, row_h, [text], role="item_title", family=ctx.body_font, size_max=28, size_min=18,
                    color=ctx.text, valign="middle", line_height=1.4)
