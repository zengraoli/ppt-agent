"""timeline: a horizontal axis with 3-5 numbered nodes; label above, title + text below."""
from .base import FS, LH_BODY, LH_TITLE, Ctx, column_height, fit_columns, page_frame, place, stack

NODE = 56


def layout(ctx: Ctx, c: dict) -> None:
    body = page_frame(ctx, c)
    steps = (c.get("steps") or [])[:5]
    n = max(1, len(steps))
    colw = body.w / n
    inner = colw - 20
    has_label = any(s.get("label") for s in steps)
    label_specs = {"l": {"family": ctx.title_font, "bold": True, "fs": FS["sub"], "lh": 1.25, "gap": 0, "align": "center"}}
    specs = {"t": {"family": ctx.title_font, "bold": True, "fs": FS["sub"], "lh": LH_TITLE, "gap": 8, "align": "center"},
             "b": {"family": ctx.body_font, "bold": False, "fs": FS["body"], "lh": LH_BODY, "gap": 0, "align": "center", "color": ctx.muted}}
    label_cols = [[{"key": "l", "paras": [s.get("label") or ""], "role": "label"}] for s in steps]
    lsizes, lhs, _ = fit_columns(ctx, label_cols, inner, 80, label_specs)
    label_h = max((h[0] for h in lhs), default=0) if has_label else 0
    cols = [[{"key": "t", "paras": [s.get("title", "")], "role": "step_title", "color": ctx.accent_at(i)},
             {"key": "b", "paras": [s.get("text", "")] if s.get("text") else list(s.get("points") or []), "role": "step_text",
              "bullet": not s.get("text") and bool(s.get("points"))}] for i, s in enumerate(steps)]
    fixed = (label_h + 10 if has_label else 0) + NODE + 18
    sizes, hs, ok = fit_columns(ctx, cols, inner, body.h - fixed, specs)
    if not ok:
        ctx.overflow = True
    below = max((column_height(col, h, specs) for col, h in zip(cols, hs)), default=0)
    total = fixed + below + 4
    y = place(body.y, body.bottom, total)
    axis_y = y + (label_h + 10 if has_label else 0) + NODE / 2
    ctx.line(body.x, axis_y, body.right, axis_y, ctx.rule, 3, role="axis")
    for i, s in enumerate(steps):
        cx = body.x + (i + 0.5) * colw
        if has_label and s.get("label"):
            ctx.text_fixed(cx - inner / 2, y, inner, label_h + 2, [s["label"]], role="label", family=ctx.title_font, size=lsizes["l"],
                           color=ctx.accent_at(i), bold=True, align="center", line_height=1.25)
        fill = ctx.accent_at(i)
        ctx.rect(cx - NODE / 2, axis_y - NODE / 2, NODE, NODE, fill, radius=0, kind="ellipse", role="node")
        ctx.text_fixed(cx - NODE / 2, axis_y - NODE / 2, NODE, NODE, [f"{i + 1:02d}"], role="number", family=ctx.title_font, size=20,
                       color=ctx.on(fill), bold=True, align="center", valign="middle", line_height=1.2)
        stack(ctx, cx - inner / 2, axis_y + NODE / 2 + 18, inner, cols[i], hs[i], sizes, specs)
