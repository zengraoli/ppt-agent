"""Deck JSON -> .pptx (python-pptx). Canvas 1280x720 px; 1 px = 9525 EMU = 0.75 pt."""
from pathlib import Path
from typing import Callable

from lxml import etree
from PIL import Image
from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_CONNECTOR, MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, MSO_AUTO_SIZE, PP_ALIGN
from pptx.oxml.ns import qn
from pptx.util import Emu, Pt

PX = 9525
ALIGN = {"left": PP_ALIGN.LEFT, "center": PP_ALIGN.CENTER, "right": PP_ALIGN.RIGHT}
ANCHOR = {"top": MSO_ANCHOR.TOP, "middle": MSO_ANCHOR.MIDDLE, "bottom": MSO_ANCHOR.BOTTOM}
BULLET_INDENT_EM = 1.1
BULLET_GAP_EM = 0.5


def px(v: float) -> Emu:
    return Emu(round(v * PX))


def rgb(hex_color: str) -> RGBColor:
    return RGBColor.from_string(hex_color.lstrip("#")[:6].upper())


def _set_fonts(run, family: str) -> None:
    rpr = run._r.get_or_add_rPr()
    for tag in ("a:latin", "a:ea", "a:cs"):
        el = rpr.find(qn(tag))
        if el is None:
            el = etree.SubElement(rpr, qn(tag))
        el.set("typeface", family)


def _set_background(slide, image_path: Path | None, color: str | None) -> None:
    csld = slide._element.find(qn("p:cSld"))
    old = csld.find(qn("p:bg"))
    if old is not None:
        csld.remove(old)
    bg = etree.Element(qn("p:bg"))
    bgpr = etree.SubElement(bg, qn("p:bgPr"))
    if image_path:
        _, rid = slide.part.get_or_add_image_part(str(image_path))
        fill = etree.SubElement(bgpr, qn("a:blipFill"), dpi="0", rotWithShape="1")
        etree.SubElement(fill, qn("a:blip")).set(qn("r:embed"), rid)
        etree.SubElement(fill, qn("a:srcRect"))
        etree.SubElement(etree.SubElement(fill, qn("a:stretch")), qn("a:fillRect"))
    else:
        solid = etree.SubElement(bgpr, qn("a:solidFill"))
        etree.SubElement(solid, qn("a:srgbClr"), val=(color or "#FFFFFF").lstrip("#").upper())
    etree.SubElement(bgpr, qn("a:effectLst"))
    csld.insert(0, bg)


def shape_name(el: dict, default: str) -> str:
    """Locked template decor is named decor:<id>; other elements role:<id> (or type:<id>)."""
    return f"decor:{el['id']}" if el.get("locked") else f"{el.get('role') or default}:{el['id']}"


def _add_text(slide, el: dict) -> None:
    t = el["text"]
    size = t["size"]
    box = slide.shapes.add_textbox(px(el["x"]), px(el["y"]), px(el["w"]), px(el["h"]))
    box.name = shape_name(el, "text")
    tf = box.text_frame
    tf.word_wrap = True
    tf.auto_size = MSO_AUTO_SIZE.NONE
    tf.margin_left = tf.margin_right = tf.margin_top = tf.margin_bottom = 0
    tf.vertical_anchor = ANCHOR.get(t.get("valign", "top"), MSO_ANCHOR.TOP)
    for i, para in enumerate(t["paragraphs"]):
        # paragraph fields override the box's TextStyle; runs carry local bold / colour (v0.3.1 task doc 4.1, 5.1)
        size = para.get("size", t["size"])
        color = para.get("color", t.get("color", "#000000"))
        bold = para.get("bold", t.get("bold"))
        family = para.get("font", t["font"])
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        p.alignment = ALIGN.get(t.get("align", "left"), PP_ALIGN.LEFT)
        p.line_spacing = Pt(para.get("line_height", t.get("line_height", 1.4)) * size * 0.75)
        p.space_after = Pt(0)
        if i > 0 and "space_before" in para:
            p.space_before = Pt(para["space_before"] * 0.75)
        else:
            p.space_before = Pt(BULLET_GAP_EM * size * 0.75 if i > 0 and para.get("bullet") else 0)
        ppr = p._p.get_or_add_pPr()
        ppr.set("hangingPunct", "0")  # WPS / PowerPoint would hang closing punctuation past the edge; the browser wraps (v0.3.1 5.1)
        runs = para.get("runs") or [{"text": para["text"]}]
        if para.get("bullet"):
            ind = round(BULLET_INDENT_EM * size * PX)
            ppr.set("marL", str(ind))
            ppr.set("indent", str(-ind))
            if any(r.get("color") for r in runs):  # the bullet keeps the paragraph colour, not the first run's
                etree.SubElement(etree.SubElement(ppr, qn("a:buClr")), qn("a:srgbClr"), val=color.lstrip("#")[:6].upper())
            etree.SubElement(ppr, qn("a:buFont"), typeface="Arial")
            etree.SubElement(ppr, qn("a:buChar"), char="•")
        else:
            etree.SubElement(ppr, qn("a:buNone"))
        for r in runs:
            run = p.add_run()
            run.text = r["text"]
            f = run.font
            f.size = Pt(size * 0.75)
            f.bold = bool(r.get("bold", bold))
            f.italic = bool(t.get("italic"))
            f.color.rgb = rgb(r.get("color", color))
            _set_fonts(run, family)


def _add_image(slide, el: dict, path: Path) -> None:
    img = el["image"]
    with Image.open(path) as im:
        iw, ih = im.size
    x, y, w, h = el["x"], el["y"], el["w"], el["h"]
    if img.get("fit") == "contain":
        scale = min(w / iw, h / ih)
        cw, ch = iw * scale, ih * scale
        pic = slide.shapes.add_picture(str(path), px(x + (w - cw) / 2), px(y + (h - ch) / 2), px(cw), px(ch))
    else:
        pic = slide.shapes.add_picture(str(path), px(x), px(y), px(w), px(h))
        box_ratio, img_ratio = w / h, iw / ih
        if img_ratio > box_ratio:
            c = (1 - box_ratio / img_ratio) / 2
            pic.crop_left = pic.crop_right = c
        elif img_ratio < box_ratio:
            c = (1 - img_ratio / box_ratio) / 2
            pic.crop_top = pic.crop_bottom = c
    pic.name = shape_name(el, "image") if el.get("locked") else f"image:{el['id']}"


def _add_icon(slide, el: dict, path: Path) -> None:
    """Icons are tinted PNGs (same pixels as the browser), inserted as pictures."""
    pic = slide.shapes.add_picture(str(path), px(el["x"]), px(el["y"]), px(el["w"]), px(el["h"]))
    pic.name = shape_name(el, "icon")


def _add_shape(slide, el: dict) -> None:
    s = el["shape"]
    kind = s.get("kind", "rect")
    if kind == "line":
        shp = slide.shapes.add_connector(MSO_CONNECTOR.STRAIGHT, px(el["x"]), px(el["y"]),
                                         px(el["x"] + el["w"]), px(el["y"] + el["h"]))
        shp.shadow.inherit = False
    else:
        radius = s.get("radius") or 0
        auto = MSO_SHAPE.OVAL if kind == "ellipse" else (MSO_SHAPE.ROUNDED_RECTANGLE if radius else MSO_SHAPE.RECTANGLE)
        shp = slide.shapes.add_shape(auto, px(el["x"]), px(el["y"]), px(el["w"]), px(el["h"]))
        if auto == MSO_SHAPE.ROUNDED_RECTANGLE:
            shp.adjustments[0] = min(0.5, radius / max(1, min(el["w"], el["h"])))
        if s.get("fill"):
            shp.fill.solid()
            shp.fill.fore_color.rgb = rgb(s["fill"])
            if s.get("opacity") is not None and s["opacity"] < 1:
                clr = shp.fill._xPr.find(qn("a:solidFill")).find(qn("a:srgbClr"))
                etree.SubElement(clr, qn("a:alpha"), val=str(round(s["opacity"] * 100000)))
        else:
            shp.fill.background()
        shp.shadow.inherit = False
        if shp.has_text_frame:
            shp.text_frame.text = ""
    if s.get("stroke"):
        shp.line.color.rgb = rgb(s["stroke"])
        shp.line.width = Pt((s.get("stroke_width") or 1) * 0.75)
    elif kind != "line":
        shp.line.fill.background()
    if kind == "line" and s.get("arrow") == "end":
        ln = shp.line._get_or_add_ln()
        etree.SubElement(ln, qn("a:tailEnd"), type="triangle", w="med", len="med")
    shp.name = shape_name(el, "shape")


def deck_fonts(deck: dict) -> tuple[dict[str, set], str]:
    """Families used in the deck -> styles used, plus all text (for font subsetting)."""
    families: dict[str, set] = {}
    used: list[str] = []
    for s in deck["slides"]:
        for el in s["elements"]:
            if el["type"] == "text":
                t = el["text"]
                for p in t["paragraphs"]:  # paragraph fonts and paragraph / run bold count too (v0.3.1)
                    pbold = p.get("bold", t.get("bold"))
                    styles = families.setdefault(p.get("font", t["font"]), set())
                    for r in p.get("runs") or [{}]:
                        styles.add("bold" if r.get("bold", pbold) else "regular")
                if not t["paragraphs"]:
                    families.setdefault(t["font"], set()).add("bold" if t.get("bold") else "regular")
                used.extend(p["text"] for p in t["paragraphs"])
    return families, "".join(used)


def export_deck(deck: dict, out: Path, resolve_src: Callable[[str], Path | None],
                embed: bool = False, font_files: Callable[[str], dict] | None = None) -> Path:
    """resolve_src maps an image URL in the deck to a local file.
    font_files(family) -> {"regular": Path|None, "bold": Path|None} for font embedding."""
    prs = Presentation()
    prs.slide_width, prs.slide_height = px(1280), px(720)
    # python-pptx's default template marks the size as type="screen4x3"; our 16:9 size is custom
    prs.part._element.find(qn("p:sldSz")).attrib.pop("type", None)
    blank = prs.slide_layouts[6]
    for s in deck["slides"]:
        slide = prs.slides.add_slide(blank)
        bg = s.get("background") or {}
        img = resolve_src(bg["image"]) if bg.get("image") else None
        _set_background(slide, img if img and img.exists() else None,
                        bg.get("color") or deck.get("theme", {}).get("palette", {}).get("bg"))
        for el in s["elements"]:
            if el["type"] == "text":
                _add_text(slide, el)
            elif el["type"] == "image":
                path = resolve_src(el["image"]["src"])
                if path and path.exists():
                    _add_image(slide, el, path)
            elif el["type"] == "shape":
                _add_shape(slide, el)
            elif el["type"] == "icon":
                from .icons import icon_url
                path = resolve_src(icon_url(el["icon"]["name"], el["icon"]["color"]))
                if path and path.exists():
                    _add_icon(slide, el, path)
        if s.get("notes"):
            slide.notes_slide.notes_text_frame.text = s["notes"]
    prs.core_properties.title = deck.get("title", "")
    prs.save(out)
    if embed and font_files:
        from .pptx_fonts import embed_fonts
        families, used = deck_fonts(deck)
        fonts = []
        for fam, styles in families.items():
            files = font_files(fam) or {}
            entry = {"typeface": fam}
            for st in ("regular", "bold"):
                if files.get(st) and (st in styles or st == "regular"):
                    entry[st] = files[st]
            if len(entry) > 1:
                fonts.append(entry)
        embed_fonts(out, fonts, used)
    return out
