"""Layout engine: semantic SlideContent + template -> positioned elements (pure function, no network)."""
import importlib
import json
import uuid

from ..services.templates import bg_url, template_dir
from .color import blend as _blend, ensure_contrast, image_bg_color, luminance, pick_accent
from .layouts.base import H, W, Ctx, Rect

PAGE_KIND = {"cover": "cover", "end": "end", "section": "section", "toc": "toc"}  # everything else is a content page
BG_FALLBACK = {"toc": "content", "end": "cover"}
CONTENT_LAYOUTS = ["bullets", "cards", "image_text", "flow", "timeline", "table", "compare", "phases", "icon_cards", "stats"]
LAYOUT_MODULES = {name: importlib.import_module(f".layouts.{name}", __package__) for name in
                  ["cover", "toc", "section", "big_image", "statement", "end", *CONTENT_LAYOUTS]}
MIN_MARGIN_X, MIN_MARGIN_Y, PAD = 72, 48, 16


def blend(a: str, b: str, t: float) -> str:  # kept for callers importing it from here
    return _blend(a, b, t)


def bg_kind(template: dict, kind: str) -> str:
    """Background key for a page kind: toc falls back to content, end to cover (template v2 may define both)."""
    bgs = template["backgrounds"]
    return kind if kind in bgs else BG_FALLBACK.get(kind, "content")


def background_color(template: dict, kind: str) -> str:
    """Colour text actually sits on: average of the background image's safe area, else the palette bg."""
    bg = template["backgrounds"][bg_kind(template, kind)]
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


def decor_elements(template: dict, kind: str) -> list[dict]:
    """Template v2 decor for a page kind, as locked elements with fresh ids (drawn under the content)."""
    out = []
    for d in (template.get("decor") or {}).get(kind) or []:
        el = json.loads(json.dumps(d))
        el.update(id=uuid.uuid4().hex[:10], locked=True, role="decor")
        if el.get("type") == "image" and el.get("image", {}).get("src") and not el["image"]["src"].startswith("/"):
            el["image"]["src"] = f"/assets/templates/{template['id']}/{el['image']['src']}"
        out.append(el)
    return out


def make_ctx(template: dict, theme: dict, kind: str, images: dict | None, section_index: int, page_index: int | None) -> Ctx:
    bk = bg_kind(template, kind)
    bg = template["backgrounds"][bk]
    pal = theme["palette"]
    comp = template.get("components") or {}
    bgc = background_color(template, kind)
    dark = bool(bg.get("is_dark")) or luminance(bgc) < 0.18
    text = ensure_contrast("#FFFFFF" if dark else pal["text"], bgc, 4.5)
    muted = ensure_contrast("#D5DBD7" if dark else pal["text_muted"], bgc, 4.5)
    # numbers / accents: strong accent on dark backgrounds, at least 3:1 everywhere
    number = pick_accent([pal["accent"], pal["secondary"], pal["primary"]] if dark else [pal["primary"], pal["accent"], pal["secondary"]], bgc, 3.0)
    accents = [ensure_contrast(c, bgc, 3.0) for c in (comp.get("accents") or [number, pal["accent"], pal["secondary"]])]
    card = (comp.get("card") or {}).get("fill") or (blend(bgc, "#FFFFFF", 0.10) if dark else blend(bgc, pal["primary"], 0.12))
    band = (comp.get("band") or {}).get("fill") or accents[0]
    ctx = Ctx(area=area_for(bg), title_font=theme["fonts"]["title"], body_font=theme["fonts"]["body"],
              text=text, muted=muted, primary=number, accent=pal["accent"], bg=bgc, card=card,
              dark=dark, images=images or {}, section_index=section_index, page_index=page_index, accents=accents, band=band,
              callout=(comp.get("callout") or {}).get("fill") or blend(bgc, pal["primary"], 0.14),
              rule=blend(bgc, text, 0.22))
    ctx.band_text = ensure_contrast((comp.get("band") or {}).get("text") or ctx.on(band), band, 4.5)
    cc = comp.get("card") or {}
    if cc.get("stroke"):
        ctx.card_stroke, ctx.card_stroke_width = cc["stroke"], cc.get("stroke_width", 1.5)
    if cc.get("radius") is not None:
        ctx.card_radius = int(cc["radius"])
    if (comp.get("callout") or {}).get("radius") is not None:
        ctx.callout_radius = int(comp["callout"]["radius"])
    if kind == "content":  # content layouts plus big_image / statement share the content page slots
        ctx.slots = dict((template.get("slots") or {}).get("content") or {})
    return ctx


def layout_slide(content: dict, template: dict, theme: dict, images: dict | None = None, section_index: int = 1,
                 slide_id: str | None = None, page_index: int | None = None) -> dict:
    lay = content.get("layout", "bullets")
    if lay not in LAYOUT_MODULES:
        lay = "bullets"
    kind = PAGE_KIND.get(lay, "content")
    bk = bg_kind(template, kind)
    bg = template["backgrounds"][bk]
    pi = (page_index or 1) if lay in CONTENT_LAYOUTS else None
    decor = decor_elements(template, kind)

    def run(cut: dict | None = None) -> Ctx:
        c = make_ctx(template, theme, kind, images, section_index, pi)
        c.cut = cut or {}
        LAYOUT_MODULES[lay].layout(c, content)
        return c

    ctx = run()
    avoid = ctx.slots.get("avoid") or []
    if avoid and _hits(ctx.elements, avoid):
        # corner art: first end the body above (or start it below) the corner it would touch, keeping the full width;
        # only if that doesn't fit, give up the side of the page next to the art instead
        hit = [a for a in avoid if _hits(ctx.elements, [a])]
        # 1) takeaway / source stay at the bottom, only their end next to the art is shortened
        # 2) if the body itself still touches the art, the body (only) ends above it; the bar stays at the bottom
        # 3) last resort: keep the side of the page next to the art clear
        band, body_cut, side = {}, {}, {}
        for a in hit:
            right = a["x"] + a["w"] / 2 > W / 2
            if a["y"] + a["h"] / 2 > H / 2:
                if right:
                    band["band_right"] = min(band.get("band_right", W), a["x"] - 12)
                else:
                    band["band_left"] = max(band.get("band_left", 0), a["x"] + a["w"] + 12)
                body_cut["body_bottom"] = min(body_cut.get("body_bottom", H), a["y"] - 12)
            else:
                body_cut["top"] = max(body_cut.get("top", 0), a["y"] + a["h"] + 12)
            if right:
                side["right"] = min(side.get("right", W), a["x"] - 12)
            else:
                side["left"] = max(side.get("left", 0), a["x"] + a["w"] + 12)
        for cut in (band, {**band, **body_cut}, side):
            if not cut:
                continue
            c = run(cut)
            if not c.overflow and not _hits(c.elements, avoid):
                ctx = c
                break
    return {"id": slide_id or uuid.uuid4().hex[:10], "layout": lay, "content": content,
            "background": {"image": bg_url(template, bk), "color": bg.get("color") or theme["palette"]["bg"]},
            "elements": decor + ctx.elements, "notes": content.get("notes", ""), "overflow": ctx.overflow}


FRAME_ROLES = {"title", "title_box", "page_number", "decor"}


def _hits(elements: list[dict], rects: list[dict]) -> bool:
    """Does any content element (title row and decor excluded) overlap one of the rects?"""
    for e in elements:
        if e.get("locked") or e.get("role") in FRAME_ROLES:
            continue
        x0, x1 = sorted((e["x"], e["x"] + e["w"]))
        y0, y1 = sorted((e["y"], e["y"] + e["h"]))
        for r in rects:
            if x0 < r["x"] + r["w"] and r["x"] < x1 and y0 < r["y"] + r["h"] and r["y"] < y1:
                return True
    return False


def section_indices(contents: list[dict]) -> list[int]:
    out, n = [], 0
    for c in contents:
        if c.get("layout") == "section":
            n += 1
        out.append(max(1, n))
    return out


def layout_deck(contents: list[dict], template: dict, theme: dict, images: dict, title: str, deck_id: str | None = None) -> dict:
    idx = section_indices(contents)
    slides = [layout_slide(c, template, theme, images, idx[i], page_index=i + 1) for i, c in enumerate(contents)]
    return {"id": deck_id or uuid.uuid4().hex[:16], "title": title, "template_id": template["id"], "theme": theme, "slides": slides}
