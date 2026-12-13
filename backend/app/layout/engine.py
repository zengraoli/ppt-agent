"""Layout engine: semantic SlideContent + template -> positioned elements (pure function, no network)."""
import importlib
import uuid

from ..services.templates import bg_url, template_dir
from .color import blend as _blend, ensure_contrast, image_bg_color, luminance, pick_accent
from .layouts.base import H, W, Ctx, Rect

BG_FOR = {"cover": "cover", "end": "cover", "section": "section"}
LAYOUT_MODULES = {name: importlib.import_module(f".layouts.{name}", __package__) for name in
                  ["cover", "toc", "section", "bullets", "cards", "image_text", "big_image", "statement", "end"]}
MIN_MARGIN_X, MIN_MARGIN_Y, PAD = 72, 48, 16


def blend(a: str, b: str, t: float) -> str:  # kept for callers importing it from here
    return _blend(a, b, t)


def background_color(template: dict, kind: str) -> str:
    """Colour text actually sits on: average of the background image's safe area, else the palette bg."""
    bg = template["backgrounds"][kind]
    if bg.get("src"):
        d = template_dir(template["id"])
        sa = bg.get("safe_area") or {"x": 0.1, "y": 0.1, "w": 0.8, "h": 0.8}
        if d:
            c = image_bg_color(str(d / bg["src"]), sa["x"], sa["y"], sa["w"], sa["h"])
            if c:
                return c
    return bg.get("color") or template["palette"]["bg"]


def theme_for(template: dict, title_font: str | None = None, body_font: str | None = None) -> dict:
    return {"palette": dict(template["palette"]),
            "fonts": {"title": title_font or template["fonts"]["title"], "body": body_font or template["fonts"]["body"]}}


def area_for(bg: dict) -> Rect:
    sa = bg.get("safe_area") or {"x": 0.08, "y": 0.08, "w": 0.84, "h": 0.84}
    x0 = max(sa["x"] * W + PAD, MIN_MARGIN_X)
    y0 = max(sa["y"] * H + PAD, MIN_MARGIN_Y)
    x1 = min((sa["x"] + sa["w"]) * W - PAD, W - MIN_MARGIN_X)
    y1 = min((sa["y"] + sa["h"]) * H - PAD, H - MIN_MARGIN_Y)
    if x1 - x0 < W * 0.4:  # unusable safe area -> centred default
        x0, x1 = W * 0.12, W * 0.88
    if y1 - y0 < H * 0.4:
        y0, y1 = H * 0.12, H * 0.88
    return Rect(x0, y0, x1 - x0, y1 - y0)


def layout_slide(content: dict, template: dict, theme: dict, images: dict | None = None, section_index: int = 1,
                 slide_id: str | None = None) -> dict:
    lay = content.get("layout", "bullets")
    if lay not in LAYOUT_MODULES:
        lay = "bullets"
    kind = BG_FOR.get(lay, "content")
    bg = template["backgrounds"][kind]
    pal = theme["palette"]
    bgc = background_color(template, kind)
    dark = bool(bg.get("is_dark")) or luminance(bgc) < 0.18
    text = ensure_contrast("#FFFFFF" if dark else pal["text"], bgc, 4.5)
    muted = ensure_contrast("#D5DBD7" if dark else pal["text_muted"], bgc, 4.5)
    # numbers / accents: strong accent on dark backgrounds, at least 3:1 everywhere
    number = pick_accent([pal["accent"], pal["secondary"], pal["primary"]] if dark else [pal["primary"], pal["accent"], pal["secondary"]], bgc, 3.0)
    ctx = Ctx(area=area_for(bg), title_font=theme["fonts"]["title"], body_font=theme["fonts"]["body"],
              text=text, muted=muted, primary=number, accent=pal["accent"], bg=bgc,
              card=blend(bgc, "#FFFFFF", 0.10) if dark else blend(bgc, pal["primary"], 0.12),
              dark=dark, images=images or {}, section_index=section_index)
    LAYOUT_MODULES[lay].layout(ctx, content)
    return {"id": slide_id or uuid.uuid4().hex[:10], "layout": lay, "content": content,
            "background": {"image": bg_url(template, kind), "color": bg.get("color") or pal["bg"]},
            "elements": ctx.elements, "notes": content.get("notes", ""), "overflow": ctx.overflow}


def section_indices(contents: list[dict]) -> list[int]:
    out, n = [], 0
    for c in contents:
        if c.get("layout") == "section":
            n += 1
        out.append(max(1, n))
    return out


def layout_deck(contents: list[dict], template: dict, theme: dict, images: dict, title: str, deck_id: str | None = None) -> dict:
    idx = section_indices(contents)
    slides = [layout_slide(c, template, theme, images, idx[i]) for i, c in enumerate(contents)]
    return {"id": deck_id or uuid.uuid4().hex[:16], "title": title, "template_id": template["id"], "theme": theme, "slides": slides}
