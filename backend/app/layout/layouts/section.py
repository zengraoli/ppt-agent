from .base import Ctx
from .measure_helpers import centered_group


def layout(ctx: Ctx, c: dict) -> None:
    a = ctx.area
    bl = [dict(paras=[f"{ctx.section_index:02d}"], role="number", family=ctx.title_font, size_max=80, size_min=64,
               color=ctx.primary, bold=True, line_height=1.2, max_h=100, gap_after=16),
          dict(paras=[c.get("title", "")], role="title", family=ctx.title_font, size_max=52, size_min=32, color=ctx.text,
               bold=True, line_height=1.3, max_h=a.h * 0.4, gap_after=24)]
    if c.get("subtitle"):
        bl.append(dict(paras=[c["subtitle"]], role="subtitle", family=ctx.body_font, size_max=26, size_min=18,
                       color=ctx.muted, line_height=1.5, max_h=a.h * 0.25))
    centered_group(ctx, bl, align=ctx.align)
