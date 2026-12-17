from .base import Ctx
from .measure_helpers import centered_group


def layout(ctx: Ctx, c: dict) -> None:
    a = ctx.area
    bl = [dict(paras=[c.get("title") or c.get("statement") or "谢谢"], role="title", family=ctx.title_font, size_max=68,
               size_min=40, color=ctx.text, bold=True, line_height=1.3, max_h=a.h * 0.5, gap_after=28)]
    if c.get("subtitle"):
        bl.append(dict(paras=[c["subtitle"]], role="subtitle", family=ctx.body_font, size_max=28, size_min=18,
                       color=ctx.muted, line_height=1.5, max_h=a.h * 0.3))
    centered_group(ctx, bl, align=ctx.align)
