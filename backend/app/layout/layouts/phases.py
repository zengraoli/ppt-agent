"""phases: 2-4 cards, each with a big number, "label | title" and bullet points."""
from .base import FS, LH_BODY, LH_TITLE, Ctx, column_height, fit_columns, page_frame, place, stack

GAP = 28
PAD = 20
NUM = 36


def layout(ctx: Ctx, c: dict) -> None:
    body = page_frame(ctx, c)
    steps = (c.get("steps") or [])[:4]
    n = max(1, len(steps))
    w = (body.w - GAP * (n - 1)) / n
    inner = w - 2 * PAD
    specs = {"t": {"family": ctx.title_font, "bold": True, "fs": FS["sub"], "lh": LH_TITLE, "gap": 12, "color": ctx.text_on(ctx.card)},
             "b": {"family": ctx.body_font, "bold": False, "fs": FS["body"], "lh": LH_BODY, "gap": 0, "color": ctx.text_on(ctx.card, True)}}
    cols = []
    for st in steps:
        head = "｜".join(p for p in (st.get("label"), st.get("title")) if p)
        pts = list(st.get("points") or ([st["text"]] if st.get("text") else []))
        cols.append([{"key": "t", "paras": [head], "role": "step_title"},
                     {"key": "b", "paras": pts, "bullet": bool(st.get("points")), "role": "step_text"}])
    num_h = NUM * 1.2 + 6
    sizes, hs, ok = fit_columns(ctx, cols, inner, body.h, specs, extra_h=2 * PAD + num_h)
    if not ok:
        ctx.overflow = True
    card_h = min(body.h, max((column_height(col, h, specs) for col, h in zip(cols, hs)), default=0) + 2 * PAD + num_h + 4)
    y = place(body.y, body.bottom, card_h)
    for i, col in enumerate(cols):
        x = body.x + i * (w + GAP)
        ctx.card_box(x, y, w, card_h)
        ctx.text_fixed(x + PAD, y + PAD, inner, NUM * 1.2, [f"{i + 1:02d}"], role="number", family=ctx.title_font, size=NUM,
                       color=ctx.accent_at(i), bold=True, line_height=1.2)
        stack(ctx, x + PAD, y + PAD + num_h, inner, col, hs[i], sizes, specs)
