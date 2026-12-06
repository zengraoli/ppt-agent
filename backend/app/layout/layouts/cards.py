from ..measure import fit_text
from .base import Ctx, place

PAD = 28
INNER_GAP = 14


def layout(ctx: Ctx, c: dict) -> None:
    a = ctx.area
    t = ctx.title(c.get("title", ""))
    items = (c.get("items") or [])[:4]
    n = max(1, len(items))
    gap = 24 if n > 2 else 32
    top = t["y"] + t["h"] + 40
    region_h = a.bottom - top
    w = (a.w - gap * (n - 1)) / n
    inner = w - 2 * PAD
    tb = ctx.bold_ok(ctx.title_font)
    # one title size and one body size across all cards so they look uniform
    t_size = min(fit_text([it["title"]], ctx.title_font, tb, inner, 2 * 1.3 * 30, 30, 18, 1.3, max_lines=2).size for it in items) if items else 26
    t_h = max(fit_text([it["title"]], ctx.title_font, tb, inner, 999, t_size, t_size, 1.3).height for it in items) if items else 0
    body_max_h = region_h - 2 * PAD - t_h - INNER_GAP
    b_size = min(fit_text([it["text"]], ctx.body_font, False, inner, body_max_h, 24, 14, 1.6).size for it in items) if items else 20
    b_h = max(fit_text([it["text"]], ctx.body_font, False, inner, 999, b_size, b_size, 1.6).height for it in items) if items else 0
    card_h = min(region_h, 2 * PAD + t_h + INNER_GAP + b_h + 4)  # shrink to content
    y = place(top, a.bottom, card_h)
    for i, it in enumerate(items):
        x = a.x + i * (w + gap)
        ctx.rect(x, y, w, card_h, ctx.card, radius=14)
        ctx.text_el(x + PAD, y + PAD, inner, t_h + 2, [it["title"]], role="item_title", family=ctx.title_font,
                    size_max=t_size, size_min=t_size, color=ctx.text, bold=True, line_height=1.3)
        ctx.text_el(x + PAD, y + PAD + t_h + INNER_GAP, inner, card_h - 2 * PAD - t_h - INNER_GAP, [it["text"]], role="item_text",
                    family=ctx.body_font, size_max=b_size, size_min=14, color=ctx.muted, line_height=1.6)
