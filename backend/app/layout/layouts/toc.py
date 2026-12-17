from ..tocnum import strip_toc
from .base import Ctx, place


def layout(ctx: Ctx, c: dict) -> None:
    c = strip_toc(c)
    a = ctx.area
    t = ctx.title(c.get("title") or "目录")
    items = [{"title": p, "text": ""} for p in (c.get("points") or [])] or [
        {"title": it.get("title", ""), "text": it.get("text", "")} for it in (c.get("items") or [])]
    items = items[:8]
    with_text = any(it["text"] for it in items)
    cols = 2 if len(items) > 4 and not ctx.one_col else 1
    rows = -(-len(items) // cols) or 1
    top = t["y"] + t["h"] + 40
    row_h = int(min(128 if with_text else 112, (a.bottom - top) / rows))
    y0 = round(place(top, a.bottom, rows * row_h))
    gap = 56
    col_w = (a.w - (gap if cols == 2 else 0)) / cols
    for i, it in enumerate(items):
        col, row = divmod(i, rows)
        x = a.x + col * (col_w + gap)
        y = y0 + row * row_h
        ctx.text_el(x, y, 76, row_h, [f"{i + 1:02d}"], role="number", family=ctx.title_font, size_max=38, size_min=26,
                    color=ctx.primary, bold=True, valign="middle", line_height=1.2)
        if it["text"]:
            th = row_h * 0.45
            ctx.text_el(x + 84, y + row_h * 0.08, col_w - 84, th, [it["title"]], role="item_title", family=ctx.body_font, size_max=26,
                        size_min=18, color=ctx.text, bold=True, valign="bottom", line_height=1.3, max_lines=1)
            ctx.text_el(x + 84, y + row_h * 0.08 + th + 4, col_w - 84, row_h * 0.84 - th - 4, [it["text"]], role="item_text",
                        family=ctx.body_font, size_max=18, size_min=14, color=ctx.muted, line_height=1.4, max_lines=2)
        else:
            ctx.text_el(x + 84, y, col_w - 84, row_h, [it["title"]], role="item_title", family=ctx.body_font, size_max=28, size_min=18,
                        color=ctx.text, valign="middle", line_height=1.4)
