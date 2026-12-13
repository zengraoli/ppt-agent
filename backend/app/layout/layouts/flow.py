"""flow: 3-5 steps in a row joined by arrows."""
from ...services import icons
from .base import FS, LH_BODY, LH_TITLE, Ctx, column_height, fit_columns, page_frame, place, stack

PAD = 20
ICON = 44


def step_text(st: dict) -> tuple[list[str], bool]:
    if st.get("text"):
        return [st["text"]], False
    return list(st.get("points") or []), True


def layout(ctx: Ctx, c: dict) -> None:
    body = page_frame(ctx, c)
    steps = (c.get("steps") or [])[:5]
    n = max(1, len(steps))
    gap = 44 if n >= 5 else 56
    w = (body.w - gap * (n - 1)) / n
    inner = w - 2 * PAD
    has_icon = any(icons.exists(s.get("icon")) for s in steps)
    has_label = any(s.get("label") for s in steps)
    fill = ctx.card
    specs = {"l": {"family": ctx.body_font, "bold": True, "fs": FS["small"], "lh": 1.3, "gap": 6, "align": "center", "color": ctx.accent_at(0)},
             "t": {"family": ctx.title_font, "bold": True, "fs": FS["sub"], "lh": LH_TITLE, "gap": 10, "align": "center", "color": ctx.text_on(fill)},
             "b": {"family": ctx.body_font, "bold": False, "fs": FS["body"], "lh": LH_BODY, "gap": 0, "align": "center", "color": ctx.text_on(fill, True)}}
    cols = []
    for st in steps:
        paras, bullet = step_text(st)
        col = [{"key": "l", "paras": [st["label"]] if st.get("label") else [], "role": "label"}] if has_label else []
        col += [{"key": "t", "paras": [st.get("title", "")], "role": "step_title"},
                {"key": "b", "paras": paras, "bullet": bullet, "role": "step_text"}]
        cols.append(col)
    top_extra = ICON + 14 if has_icon else 0
    sizes, hs, ok = fit_columns(ctx, cols, inner, body.h, specs, extra_h=2 * PAD + top_extra)
    if not ok:
        ctx.overflow = True
    box_h = min(body.h, max(column_height(col, h, specs) for col, h in zip(cols, hs)) + 2 * PAD + top_extra + 4) if cols else 0
    y = place(body.y, body.bottom, box_h)
    arrow = ctx.accent_at(0)
    for i, (st, col) in enumerate(zip(steps, cols)):
        x = body.x + i * (w + gap)
        ctx.card_box(x, y, w, box_h)
        cy = y + PAD
        if has_icon:
            ctx.icon_el(x + (w - ICON) / 2, cy, ICON, st.get("icon"), ctx.accent_at(i))
            cy += ICON + 14
        content_h = column_height(col, hs[i], specs)
        cy += (box_h - 2 * PAD - top_extra - content_h - 4) / 2  # centre shorter steps vertically
        stack(ctx, x + PAD, cy, inner, col, hs[i], sizes, specs)
        if i < n - 1:
            mid = y + box_h / 2
            ctx.line(x + w + 10, mid, x + w + gap - 10, mid, arrow, 3, arrow=True, role="arrow")
