from .base import Ctx
from .measure_helpers import centered_group


def layout(ctx: Ctx, c: dict) -> None:
    a = ctx.area
    main = c.get("statement") or c.get("title", "")
    sub = c.get("subtitle") or (c.get("title") if c.get("statement") and c.get("title") != main else None)
    centered_group(ctx, [
        dict(paras=[main], role="title", family=ctx.title_font, size_max=60, size_min=34, color=ctx.text, bold=True,
             line_height=1.4, max_h=a.h * 0.6, gap_after=32),
        *([dict(paras=[sub], role="subtitle", family=ctx.body_font, size_max=28, size_min=18, color=ctx.muted,
                line_height=1.5, max_h=a.h * 0.25)] if sub else []),
    ])
