"""table: header band + rows of text cells separated by thin lines (every cell is its own text element)."""
from .base import FS, LH_BODY, Ctx, page_frame, place, text_h

PX, PY = 16, 12
HEAD_MIN = 56


def col_widths(columns: list[str], rows: list[list[str]], total: float) -> list[float]:
    weights = []
    for j, head in enumerate(columns):
        longest = max([len(head)] + [len(r[j]) for r in rows if j < len(r)])
        weights.append(max(8, min(22, longest)))
    s = sum(weights)
    return [total * w / s for w in weights]


def layout(ctx: Ctx, c: dict) -> None:
    body = page_frame(ctx, c)
    t = c.get("table") or {}
    columns = list(t.get("columns") or [])[:4]
    nc = len(columns)
    rows = [(list(r) + [""] * nc)[:nc] for r in (t.get("rows") or [])[:5]]
    if not nc:
        return
    widths = col_widths(columns, rows, body.w)
    bold_ok = ctx.bold_ok(ctx.body_font)
    th_max, th_min = FS["th"]
    td_max, td_min = FS["td"]
    for k in range(max(th_max - th_min, td_max - td_min) + 1):  # one size for the whole table, shrink 1 px at a time
        ths, tds = max(th_min, th_max - k), max(td_min, td_max - k)
        head_h = max(HEAD_MIN, max(text_h([h], ctx.body_font, bold_ok, w - 2 * PX, ths, 1.35) for h, w in zip(columns, widths)) + 2 * PY)
        row_hs = [max(text_h([cell], ctx.body_font, bold_ok and j == 0, w - 2 * PX, tds, LH_BODY) for j, (cell, w) in enumerate(zip(r, widths))) + 2 * PY
                  for r in rows]
        total = head_h + sum(row_hs)
        if total <= body.h:
            break
    else:
        ctx.overflow = True
    y = place(body.y, body.bottom, total)
    ctx.rect(body.x, y, body.w, head_h, ctx.band, radius=min(10, ctx.card_radius), role="header_band")
    x = body.x
    for h, w in zip(columns, widths):
        ctx.text_fixed(x + PX, y, w - 2 * PX, head_h, [h], role="header", family=ctx.body_font, size=ths, color=ctx.band_text,
                       bold=True, valign="middle", line_height=1.35)
        x += w
    y += head_h
    for r, rh in zip(rows, row_hs):
        x = body.x
        for j, (cell, w) in enumerate(zip(r, widths)):
            ctx.text_fixed(x + PX, y + PY, w - 2 * PX, rh - 2 * PY, [cell], role="cell", family=ctx.body_font, size=tds,
                           color=ctx.text, bold=j == 0, valign="middle")
            x += w
        y += rh
        ctx.line(body.x, y, body.right, y, ctx.rule, 1.5, role="rule")
