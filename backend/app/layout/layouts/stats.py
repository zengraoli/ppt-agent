"""stats: 2-4 big numbers in columns separated by thin vertical lines; label + one sentence under each."""
from ..measure import paragraphs_height
from .base import FS, LH_BODY, Ctx, column_height, fit_columns, page_frame, place, stack

PAD = 20


def layout(ctx: Ctx, c: dict) -> None:
    body = page_frame(ctx, c)
    stats = (c.get("stats") or [])[:4]
    n = max(1, len(stats))
    colw = body.w / n
    inner = colw - 2 * PAD
    vcols = [[{"key": "v", "paras": [s.get("value", "")]}] for s in stats]
    # the value must stay on one line: shrink until the widest fits in one line height
    vs = FS["stat"][0]
    while vs > FS["stat"][1] and any(paragraphs_height(col[0]["paras"], ctx.title_font, ctx.bold_ok(ctx.title_font), vs, 1.15, inner)[1] > 1
                                     for col in vcols):
        vs -= 4
    vs = max(vs, FS["stat"][1])
    value_h = vs * 1.15
    specs = {"l": {"family": ctx.body_font, "bold": True, "fs": (24, 19), "lh": 1.35, "gap": 8, "align": "center"},
             "t": {"family": ctx.body_font, "bold": False, "fs": FS["body"], "lh": LH_BODY, "gap": 0, "align": "center", "color": ctx.muted}}
    cols = [[{"key": "l", "paras": [s.get("label", "")], "role": "label"},
             {"key": "t", "paras": [s["text"]] if s.get("text") else [], "role": "item_text"}] for s in stats]
    sizes, hs, ok = fit_columns(ctx, cols, inner, body.h - value_h - 12, specs)
    if not ok:
        ctx.overflow = True
    below = max((column_height(col, h, specs) for col, h in zip(cols, hs)), default=0)
    total = value_h + 12 + below + 4
    y = place(body.y, body.bottom, total)
    for i, s in enumerate(stats):
        x = body.x + i * colw
        if i:
            ctx.line(x, y + 8, x, y + total - 8, ctx.rule, 1.5, role="rule")
        ctx.text_fixed(x + PAD, y, inner, value_h, [s.get("value", "")], role="stat_value", family=ctx.title_font, size=vs,
                       color=ctx.accent_at(i), bold=True, align="center", line_height=1.15)
        stack(ctx, x + PAD, y + value_h + 12, inner, cols[i], hs[i], sizes, specs)
