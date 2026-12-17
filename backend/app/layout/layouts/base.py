"""Shared helpers for layout functions."""
import uuid
from dataclasses import dataclass, field

from ..color import contrast, ensure_contrast
from ..measure import fit_text, paragraphs_height, width as text_width
from ...services import icons
from ...services.fonts import font_files

W, H = 1280, 720

# Font sizes in canvas px (1 px = 0.75 pt), (max, min). Task doc v0.2 section 6.6; body text stays within 12-16 pt and
# content titles within 26-30 pt (acceptance in section 11).
FS = {
    "title": (40, 36),        # content page title
    "lead": (20, 18),
    "point": (21, 17),        # bullets / image_text
    "sub": (24, 20),          # card / step / phase titles
    "body": (20, 16),         # card / step / compare / phase text
    "th": (20, 17),           # table header
    "td": (19, 16),           # table cells
    "takeaway": (19, 16),
    "small": (15, 13),        # source, page number, caption
    "stat": (96, 56),         # stats value
}
LH_BODY = 1.5
LH_TITLE = 1.3
CONTENT_GAP = 22             # space between the title/lead block or takeaway/source and the body area


def eid() -> str:
    return uuid.uuid4().hex[:10]


@dataclass
class Rect:
    x: float
    y: float
    w: float
    h: float

    @property
    def bottom(self) -> float:
        return self.y + self.h

    @property
    def right(self) -> float:
        return self.x + self.w


@dataclass
class Ctx:
    area: Rect
    title_font: str
    body_font: str
    text: str
    muted: str
    primary: str
    accent: str
    card: str
    dark: bool
    images: dict  # asset_id -> {url, width, height, source?}
    bg: str = "#FFFFFF"  # colour the text sits on
    section_index: int = 1
    page_index: int | None = None  # 1-based page number (renumbered after edits)
    overflow: bool = False
    elements: list = field(default_factory=list)
    # derived colours (engine fills them from the palette or template components)
    accents: list = field(default_factory=list)
    band: str = "#333333"
    band_text: str = "#FFFFFF"
    card_stroke: str | None = None
    card_stroke_width: float = 0
    card_radius: int = 14
    callout: str = "#EEEEEE"
    callout_radius: int = 12
    rule: str = "#CCCCCC"  # thin lines: table rows, timeline axis, stats separators
    slots: dict = field(default_factory=dict)  # template v2 slots for this page kind (title / page_number / body)
    body: Rect | None = None  # set by page_frame
    cut: dict = field(default_factory=dict)  # body limits that keep content off template corner art: top / bottom / left / right
    align: str = "center"  # cover / section / end text group alignment (template check text_area.align)
    one_col: bool = False  # toc: narrow text_area -> one column

    def bold_ok(self, family: str) -> bool:
        return "bold" in font_files(family)

    def accent_at(self, i: int) -> str:
        return self.accents[i % len(self.accents)] if self.accents else self.primary

    def on(self, fill: str) -> str:
        """White or dark text, whichever contrasts more with fill."""
        dark = "#1F2328"
        return "#FFFFFF" if contrast("#FFFFFF", fill) >= contrast(dark, fill) else dark

    def text_on(self, fill: str, muted: bool = False) -> str:
        return ensure_contrast(self.muted if muted else self.text, fill, 4.5)

    def text_el(self, x, y, w, h, paras: list[str], *, role: str, family: str, size_max: int, size_min: int,
                color: str, bold: bool = False, align: str = "left", valign: str = "top", line_height: float = 1.4,
                bullet: bool = False, max_lines: int | None = None, snug: bool = False) -> dict:
        """Create a text element whose font size is fitted to the box. snug=True shrinks h to the text height."""
        bold = bold and self.bold_ok(family)
        f = fit_text(paras, family, bold, w, h, size_max, size_min, line_height, bullet, max_lines)
        if not f.fits:
            self.overflow = True
        height = min(h, f.height + 2) if snug and f.fits else h
        el = {"id": eid(), "type": "text", "x": round(x), "y": round(y), "w": round(w), "h": round(max(height, f.size * line_height)),
              "role": role,
              "text": {"paragraphs": [{"text": p, "bullet": bullet} for p in paras], "font": family, "size": f.size,
                       "color": color, "bold": bold, "align": align, "valign": valign, "line_height": line_height}}
        self.elements.append(el)
        return el

    def text_fixed(self, x, y, w, h, paras: list[str], *, role: str, family: str, size: int, color: str, bold: bool = False,
                   align: str = "left", valign: str = "top", line_height: float = LH_BODY, bullet: bool = False) -> dict:
        """Text element with a size already chosen by the caller (box height from measurement)."""
        return self.text_el(x, y, w, h, paras, role=role, family=family, size_max=size, size_min=size, color=color, bold=bold,
                            align=align, valign=valign, line_height=line_height, bullet=bullet)

    def title(self, text: str, y: float | None = None, size_max: int = 44, size_min: int = 30, w: float | None = None) -> dict:
        a = self.area
        return self.text_el(a.x, a.y if y is None else y, w or a.w, 2 * LH_TITLE * size_max, [text], role="title", family=self.title_font,
                            size_max=size_max, size_min=size_min, color=self.text, bold=True, line_height=LH_TITLE, max_lines=2, snug=True)

    def image_el(self, x, y, w, h, asset_id: str, fit: str = "cover", radius: int = 8) -> dict | None:
        img = self.images.get(asset_id)
        if not img:
            return None
        el = {"id": eid(), "type": "image", "x": round(x), "y": round(y), "w": round(w), "h": round(h),
              "image": {"src": img["url"], "fit": fit, "radius": radius, "asset_id": asset_id,
                        **({"source": img["source"]} if img.get("source") else {})}}
        self.elements.append(el)
        return el

    def rect(self, x, y, w, h, fill: str | None, radius: int = 12, opacity: float | None = None, stroke: str | None = None,
             stroke_width: float | None = None, role: str | None = None, kind: str = "rect") -> dict:
        shape = {"kind": kind, "fill": fill, "radius": radius}
        if opacity is not None:
            shape["opacity"] = opacity
        if stroke and stroke_width:
            shape.update(stroke=stroke, stroke_width=stroke_width)
        el = {"id": eid(), "type": "shape", "x": round(x), "y": round(y), "w": round(w), "h": round(h), "shape": shape,
              **({"role": role} if role else {})}
        self.elements.append(el)
        return el

    def card_box(self, x, y, w, h, role: str = "card") -> dict:
        return self.rect(x, y, w, h, self.card, radius=self.card_radius, stroke=self.card_stroke, stroke_width=self.card_stroke_width, role=role)

    def line(self, x1, y1, x2, y2, color: str, width: float = 2, arrow: bool = False, role: str | None = None) -> dict:
        shape = {"kind": "line", "stroke": color, "stroke_width": width, **({"arrow": "end"} if arrow else {})}
        el = {"id": eid(), "type": "shape", "x": round(x1), "y": round(y1), "w": round(x2 - x1), "h": round(y2 - y1), "shape": shape,
              **({"role": role} if role else {})}
        self.elements.append(el)
        return el

    def icon_el(self, x, y, size, name: str | None, color: str, role: str = "icon") -> dict | None:
        """Lucide icon; unknown names are dropped silently (returns None)."""
        if not icons.exists(name):
            return None
        el = {"id": eid(), "type": "icon", "x": round(x), "y": round(y), "w": round(size), "h": round(size), "role": role,
              "icon": {"name": name, "color": color.upper()}}
        self.elements.append(el)
        return el


def place(top: float, bottom: float, h: float, bias: float = 0.38) -> float:
    """y for a block of height h in [top, bottom]: free space split bias above / rest below (optical centre)."""
    return top + max(0.0, (bottom - top - h) * bias)


def image_caption(ctx: Ctx, content: dict) -> str | None:
    """Caption under an image; news images always carry an "图源：站点名" credit."""
    img = ctx.images.get((content.get("image") or {}).get("asset_id", ""))
    src = (img or {}).get("source") or {}
    credit = f"图源：{src['site_name']}" if src.get("site_name") else None
    cap = (content.get("caption") or "").strip()
    if cap and credit and "图源" not in cap:
        return f"{cap}（{credit}）"
    return cap or credit


def fit_aspect(box: Rect, aspect: float) -> Rect:
    """Largest rect with the given aspect inside box, centred."""
    w = min(box.w, box.h * aspect)
    h = w / aspect
    return Rect(box.x + (box.w - w) / 2, box.y + (box.h - h) / 2, w, h)


def text_h(paras: list[str], family: str, bold: bool, w: float, size: int, lh: float, bullet: bool = False) -> float:
    if not paras or not any(p.strip() for p in paras):
        return 0.0
    return paragraphs_height(paras, family, bold, size, lh, w, bullet)[0]


def fit_columns(ctx: Ctx, columns: list[list[dict]], widths: list[float] | float, avail_h: float, specs: dict,
                extra_h: float = 0) -> tuple[dict, list[list[float]], bool]:
    """Pick one font size per block kind (shared by all columns) so the tallest column fits avail_h.

    columns: per column a list of blocks {"key", "paras", "bullet"?}; specs[key] = {"family", "bold", "fs": (max, min),
    "lh", "gap"} (gap = space after the block). extra_h is fixed height per column (padding, icons...).
    Returns (sizes by key, block heights per column, fits). Sizes step down together by 2 px."""
    ws = widths if isinstance(widths, list) else [widths] * len(columns)
    steps = max((s["fs"][0] - s["fs"][1]) // 2 for s in specs.values()) + 1
    for k in range(steps):
        sizes = {key: max(s["fs"][1], s["fs"][0] - 2 * k) for key, s in specs.items()}
        heights, total = [], 0.0
        for col, w in zip(columns, ws):
            hs = []
            for b in col:
                s = specs[b["key"]]
                hs.append(text_h(b["paras"], s["family"], s["bold"] and ctx.bold_ok(s["family"]), w, sizes[b["key"]], s["lh"], b.get("bullet", False)))
            heights.append(hs)
            total = max(total, column_height(col, hs, specs) + extra_h)
        if total <= avail_h:
            return sizes, heights, True
    return sizes, heights, False


def column_height(col: list[dict], hs: list[float], specs: dict) -> float:
    present = [(b, h) for b, h in zip(col, hs) if h > 0]
    return sum(h for _, h in present) + sum(specs[b["key"]]["gap"] for b, _ in present[:-1])


def stack(ctx: Ctx, x: float, y: float, w: float, col: list[dict], hs: list[float], sizes: dict, specs: dict) -> float:
    """Draw a column of blocks measured by fit_columns; returns the y after the last block."""
    present = [(b, h) for b, h in zip(col, hs) if h > 0]
    for i, (b, h) in enumerate(present):
        s = specs[b["key"]]
        ctx.text_fixed(x, y, w, h + 2, b["paras"], role=b.get("role", b["key"]), family=s["family"], size=sizes[b["key"]],
                       color=b.get("color", s.get("color", ctx.text)), bold=s["bold"], align=s.get("align", "left"),
                       line_height=s["lh"], bullet=b.get("bullet", False))
        y += h + (s["gap"] if i < len(present) - 1 else 0)
    return y


def _title_slot(ctx: Ctx, text: str, slot: dict) -> float:
    """Title in the template's title slot (optionally inside a box that hugs the text). Returns the slot bottom."""
    box = slot.get("box")
    color = ensure_contrast(slot.get("color") or ctx.text, (box or {}).get("fill") or ctx.bg, 4.5)
    pad_x = (box or {}).get("pad_x", 0) if box else 0
    fam, bold = ctx.title_font, ctx.bold_ok(ctx.title_font)
    max_w = slot["w"] - 2 * pad_x
    smax, smin = FS["title"]
    size, lines = smin, 2
    for s in range(smax, smin - 1, -2):
        if text_width(text, fam, bold, s) <= max_w * 0.96:
            size, lines = s, 1
            break
    if lines == 2:
        f = fit_text([text], fam, bold, max_w, 2 * LH_TITLE * smin + 4, smin, smin, LH_TITLE, max_lines=2)
        if not f.fits:
            ctx.overflow = True
        size = smin
    th = lines * LH_TITLE * size
    h = max(slot["h"], th + 16) if box else max(slot["h"], th)
    if box:
        tw = min(text_width(text, fam, bold, size) / 0.96, max_w) if lines == 1 else max_w
        bw = slot["w"] if not box.get("hug") else max(240, min(slot["w"], tw + 2 * pad_x))
        align = slot.get("align", "left")
        bx = slot["x"] + (slot["w"] - bw) / 2 if align == "center" else slot["x"]
        ctx.rect(bx, slot["y"], bw, h, box.get("fill"), radius=box.get("radius", 12), stroke=box.get("stroke"),
                 stroke_width=box.get("stroke_width"), role="title_box")
        ctx.text_fixed(bx + pad_x, slot["y"] + (h - th) / 2, bw - 2 * pad_x, th + 2, [text], role="title", family=fam,
                       size=size, color=color, bold=True, align=align, line_height=LH_TITLE)
    else:
        ctx.text_fixed(slot["x"], slot["y"] + (h - th) / 2, slot["w"], th + 2, [text], role="title", family=fam, size=size,
                       color=color, bold=True, align=slot.get("align", "left"), line_height=LH_TITLE)
    return slot["y"] + h


def one_line_size(ctx: Ctx, text: str, w: float) -> int | None:
    """Largest title size that keeps the title on one line (None when even the minimum needs two lines)."""
    bold = ctx.bold_ok(ctx.title_font)
    for size in range(FS["title"][0], FS["title"][1] - 1, -2):
        if text_width(text, ctx.title_font, bold, size) <= w * 0.96:
            return size
    return None


def page_number(ctx: Ctx, title_top: float, title_line_h: float) -> None:
    if ctx.page_index is None:
        return
    slot = ctx.slots.get("page_number")
    size = FS["small"][0]
    if slot:
        x, y, w, h, align = slot["x"], slot["y"], slot["w"], slot["h"], slot.get("align", "right")
    else:
        w, h, align = 64, title_line_h, "right"
        x, y = ctx.area.right - w, title_top
    ctx.text_fixed(x, y, w, h, [f"{ctx.page_index:02d}"], role="page_number", family=ctx.body_font, size=size,
                   color=ctx.muted, align=align, valign="middle", line_height=1.2)


def page_frame(ctx: Ctx, c: dict) -> Rect:
    """Common skeleton of content pages: title (+slot), lead, page number, takeaway bar and source.
    Returns the body area left for the layout (task doc v0.2 section 6.4)."""
    a = ctx.area
    title_slot = ctx.slots.get("title")
    if title_slot:
        y = _title_slot(ctx, c.get("title", ""), title_slot)
        page_number(ctx, title_slot["y"], title_slot["h"])
    else:
        pn = ctx.slots.get("page_number")
        if ctx.page_index is None:
            reserve = 0
        elif pn:  # keep the title clear of a page number slot on the same row
            reserve = max(0, a.right - pn["x"] + 16) if pn["y"] < a.y + FS["title"][0] * LH_TITLE * 2 else 0
        else:
            reserve = 80
        size = one_line_size(ctx, c.get("title", ""), a.w - reserve)
        t = ctx.title(c.get("title", ""), size_max=size or FS["title"][1], size_min=FS["title"][1], w=a.w - reserve)
        y = t["y"] + t["h"]
        page_number(ctx, t["y"], FS["title"][0] * LH_TITLE)
    body_slot = ctx.slots.get("body")
    left, width = (body_slot["x"], body_slot["w"]) if body_slot else (a.x, a.w)
    if "left" in ctx.cut:
        width, left = width - max(0, ctx.cut["left"] - left), max(left, ctx.cut["left"])
    if "right" in ctx.cut:
        width = min(width, ctx.cut["right"] - left)
    if c.get("lead"):
        lead = ctx.text_el(left, y + 14, width, 2 * LH_BODY * FS["lead"][0], [c["lead"]], role="lead", family=ctx.body_font,
                           size_max=FS["lead"][0], size_min=FS["lead"][1], color=ctx.muted, line_height=LH_BODY, max_lines=2, snug=True)
        y = lead["y"] + lead["h"]
    bottom = min(body_slot["y"] + body_slot["h"] if body_slot else a.bottom, ctx.cut.get("bottom", H))
    # bottom bar (source / takeaway) may be narrowed to sit beside corner art
    bar_left = max(left, ctx.cut.get("band_left", 0))
    bar_w = min(left + width, ctx.cut.get("band_right", W)) - bar_left
    if c.get("source"):  # one line, two when it really doesn't fit
        f = fit_text([c["source"]], ctx.body_font, False, bar_w, 2 * 1.4 * FS["small"][0], FS["small"][0], FS["small"][1], 1.4, max_lines=2)
        sh = f.height + 2
        ctx.text_fixed(bar_left, bottom - sh, bar_w, sh, [c["source"]], role="source", family=ctx.body_font, size=f.size, color=ctx.muted,
                       line_height=1.4)
        bottom -= sh + 10
    if c.get("takeaway"):
        px_, py_ = 22, 12
        f = fit_text([c["takeaway"]], ctx.body_font, ctx.bold_ok(ctx.body_font), bar_w - 2 * px_, 2 * LH_BODY * FS["takeaway"][0],
                     FS["takeaway"][0], FS["takeaway"][1], LH_BODY, max_lines=2)
        if not f.fits:
            ctx.overflow = True
        th = f.height
        bh = th + 2 * py_
        ctx.rect(bar_left, bottom - bh, bar_w, bh, ctx.callout, radius=ctx.callout_radius, role="takeaway_box")
        ctx.text_fixed(bar_left + px_, bottom - bh + py_, bar_w - 2 * px_, th + 2, [c["takeaway"]], role="takeaway", family=ctx.body_font,
                       size=f.size, color=ctx.text_on(ctx.callout), bold=True)
        bottom -= bh
    top = max(y + CONTENT_GAP, body_slot["y"] if body_slot else 0, ctx.cut.get("top", 0))
    bottom = bottom - CONTENT_GAP if (c.get("takeaway") or c.get("source")) else bottom
    bottom = min(bottom, ctx.cut.get("body_bottom", H))  # body ends above corner art; the bottom bar stays where it is
    ctx.body = Rect(left, top, width, max(40, bottom - top))
    return ctx.body
