"""Shared helpers for layout functions."""
import uuid
from dataclasses import dataclass, field

from ..measure import fit_text
from ...services.fonts import font_files

W, H = 1280, 720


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
    overflow: bool = False
    elements: list = field(default_factory=list)

    def bold_ok(self, family: str) -> bool:
        return "bold" in font_files(family)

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

    def title(self, text: str, y: float | None = None, size_max: int = 44, size_min: int = 30) -> dict:
        a = self.area
        return self.text_el(a.x, a.y if y is None else y, a.w, 2 * 1.3 * size_max, [text], role="title", family=self.title_font,
                            size_max=size_max, size_min=size_min, color=self.text, bold=True, line_height=1.3, max_lines=2, snug=True)

    def image_el(self, x, y, w, h, asset_id: str, fit: str = "cover", radius: int = 8) -> dict | None:
        img = self.images.get(asset_id)
        if not img:
            return None
        el = {"id": eid(), "type": "image", "x": round(x), "y": round(y), "w": round(w), "h": round(h),
              "image": {"src": img["url"], "fit": fit, "radius": radius, "asset_id": asset_id,
                        **({"source": img["source"]} if img.get("source") else {})}}
        self.elements.append(el)
        return el

    def rect(self, x, y, w, h, fill: str, radius: int = 12, opacity: float | None = None) -> dict:
        el = {"id": eid(), "type": "shape", "x": round(x), "y": round(y), "w": round(w), "h": round(h),
              "shape": {"kind": "rect", "fill": fill, "radius": radius, **({"opacity": opacity} if opacity is not None else {})}}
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
