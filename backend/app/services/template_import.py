"""Import a .pptx as a template (task doc v0.2 section 8): check -> extract -> render -> classify -> build.

Only the style is taken (backgrounds, frame / title box / corner art, colours, fonts); example diagrams, photos and
placeholder text are dropped. Fonts are replaced by open-source ones. Imported templates live in data/templates/ only.
"""
import hashlib
import io
import json
import re
import zipfile
from collections import Counter
from pathlib import Path

from lxml import etree
from PIL import Image
from pptx import Presentation
from pptx.enum.shapes import MSO_SHAPE_TYPE
from pptx.oxml.ns import qn
from pptx.util import Emu

MAX_FILE = 50 * 1024 * 1024
MAX_UNZIPPED = 300 * 1024 * 1024
MAX_SLIDES = 60
W, H = 1280, 720
NS = {"a": "http://schemas.openxmlformats.org/drawingml/2006/main",
      "p": "http://schemas.openxmlformats.org/presentationml/2006/main",
      "r": "http://schemas.openxmlformats.org/officeDocument/2006/relationships"}
PLACEHOLDER_TEXT = re.compile(r"单击|点击|Click|Lorem|ipsum|Vestibulum|ADD YOUR|TEXT\s*1|在此输入|输入标题|添加标题|添加文字|请输入|标题文字|YOUR TITLE|Your title",
                              re.I)
SIMPLE = {"rect", "roundRect", "ellipse", "line", "picture"}


class ImportProblem(ValueError):
    """A user-facing reason the file can't be imported (Chinese)."""


# ---------------------------------------------------------------- step 1: check

def check(path: Path, filename: str | None = None) -> None:
    name = (filename or path.name).lower()
    if name.endswith((".ppt", ".pptm", ".pps", ".ppsx", ".potx", ".pot")):
        raise ImportProblem("只支持 .pptx 文件：请在 PowerPoint 或 WPS 里另存为 .pptx 后再导入")
    if not name.endswith(".pptx"):
        raise ImportProblem("只支持 .pptx 文件")
    size = path.stat().st_size
    if size > MAX_FILE:
        raise ImportProblem(f"文件 {size / 1024 / 1024:.0f} MB，超过 50 MB 的上限")
    try:
        with zipfile.ZipFile(path) as z:
            total = sum(i.file_size for i in z.infolist())
            slides = [n for n in z.namelist() if re.fullmatch(r"ppt/slides/slide\d+\.xml", n)]
    except zipfile.BadZipFile:
        raise ImportProblem("文件已损坏或不是 .pptx") from None
    if total > MAX_UNZIPPED:
        raise ImportProblem(f"解压后 {total / 1024 / 1024:.0f} MB，超过 300 MB 的上限")
    if not slides:
        raise ImportProblem("文件里没有幻灯片")
    if len(slides) > MAX_SLIDES:
        raise ImportProblem(f"共 {len(slides)} 页，超过 60 页的上限")


# ---------------------------------------------------------------- step 2: extract

def _hex(v: str) -> str:
    return "#" + v.upper()


def _apply_mods(rgb: str, el) -> str:
    """lumMod / lumOff / shade / tint on a colour element (approximation of DrawingML colour transforms)."""
    r, g, b = (int(rgb[i:i + 2], 16) / 255 for i in (1, 3, 5))
    for m in el:
        tag = etree.QName(m).localname
        v = int(m.get("val", "100000")) / 100000
        if tag == "lumMod":
            r, g, b = r * v, g * v, b * v
        elif tag == "lumOff":
            r, g, b = r + v, g + v, b + v
        elif tag == "shade":
            r, g, b = r * v, g * v, b * v
        elif tag == "tint":
            r, g, b = r + (1 - r) * (1 - v), g + (1 - g) * (1 - v), b + (1 - b) * (1 - v)
    return "#{:02X}{:02X}{:02X}".format(*(max(0, min(255, round(c * 255))) for c in (r, g, b)))


def _alpha(el) -> float:
    a = el.find(qn("a:alpha")) if el is not None else None
    return int(a.get("val")) / 100000 if a is not None else 1.0


class Theme:
    def __init__(self, prs):
        self.colors: dict[str, str] = {}
        self.fonts: dict[str, str] = {}
        try:
            from pptx.opc.constants import RELATIONSHIP_TYPE as RT
            part = prs.slide_masters[0].part.part_related_by(RT.THEME)
            root = etree.fromstring(part.blob)
        except Exception:  # noqa: BLE001
            return
        cs = root.find(".//a:clrScheme", NS)
        if cs is not None:
            for c in cs:
                key = etree.QName(c).localname
                v = c.find("a:srgbClr", NS)
                s = c.find("a:sysClr", NS)
                if v is not None:
                    self.colors[key] = _hex(v.get("val"))
                elif s is not None and s.get("lastClr"):
                    self.colors[key] = _hex(s.get("lastClr"))
        for kind, prefix in (("majorFont", "+mj"), ("minorFont", "+mn")):
            f = root.find(f".//a:fontScheme/a:{kind}", NS)
            if f is None:
                continue
            for script in ("latin", "ea"):
                e = f.find(f"a:{script}", NS)
                if e is not None and e.get("typeface"):
                    self.fonts[f"{prefix}-{script}"] = e.get("typeface")
        alias = {"bg1": "lt1", "tx1": "dk1", "bg2": "lt2", "tx2": "dk2"}
        for k, v in alias.items():
            if v in self.colors:
                self.colors.setdefault(k, self.colors[v])

    def color(self, el) -> str | None:
        """Colour of a solidFill-like element (srgbClr / schemeClr / sysClr / prstClr)."""
        if el is None:
            return None
        for c in el:
            tag = etree.QName(c).localname
            base = None
            if tag == "srgbClr":
                base = _hex(c.get("val"))
            elif tag == "schemeClr":
                base = self.colors.get(c.get("val"))
            elif tag == "sysClr":
                base = _hex(c.get("lastClr") or "000000")
            elif tag == "prstClr":
                base = {"white": "#FFFFFF", "black": "#000000"}.get(c.get("val"))
            if base:
                return _apply_mods(base, c)
        return None

    def font(self, name: str | None) -> str | None:
        if not name:
            return None
        return self.fonts.get(name, name) if name.startswith("+") else name


def _fill(theme: Theme, sppr, style=None) -> tuple[str | None, str]:
    """(colour, kind) of a shape fill: kind in none / solid / grad / blip / default."""
    if sppr is not None:
        for c in sppr:
            tag = etree.QName(c).localname
            if tag == "noFill":
                return None, "none"
            if tag == "solidFill":
                return theme.color(c), "solid"
            if tag == "gradFill":
                gs = c.find(".//a:gs", NS)
                return (theme.color(gs) if gs is not None else None), "grad"
            if tag == "blipFill":
                return None, "blip"
    if style is not None:
        ref = style.find("a:fillRef", NS)
        if ref is not None and ref.get("idx") not in (None, "0"):
            return theme.color(ref), "default"
    return None, "none"


def _line(theme: Theme, sppr, style, scale: float) -> tuple[str | None, float]:
    ln = sppr.find("a:ln", NS) if sppr is not None else None
    if ln is not None:
        if ln.find("a:noFill", NS) is not None:
            return None, 0
        color = theme.color(ln.find("a:solidFill", NS))
        w = int(ln.get("w", "12700")) * scale
        if color:
            return color, round(w, 2)
    if style is not None:
        ref = style.find("a:lnRef", NS)
        if ref is not None and ref.get("idx") not in (None, "0") and (ln is None or ln.find("a:noFill", NS) is None):
            return theme.color(ref), round(12700 * scale, 2)
    return None, 0


def _geom(el) -> str:
    sppr = el.find(qn("p:spPr"))
    if sppr is None:
        return "unknown"
    if sppr.find(qn("a:custGeom")) is not None:
        return "freeform"
    pg = sppr.find(qn("a:prstGeom"))
    return pg.get("prst") if pg is not None else "unknown"


def _image_info(data: bytes) -> dict:
    im = Image.open(io.BytesIO(data))
    alpha = False
    if im.mode in ("RGBA", "LA") or (im.mode == "P" and "transparency" in im.info):
        a = im.convert("RGBA").getchannel("A")
        alpha = a.getextrema()[0] < 250
    return {"w": im.width, "h": im.height, "alpha": alpha, "format": (im.format or "PNG").upper()}


class Extractor:
    def __init__(self, path: Path):
        self.prs = Presentation(str(path))
        self.theme = Theme(self.prs)
        self.sw, self.sh = self.prs.slide_width or Emu(12192000), self.prs.slide_height or Emu(6858000)
        self.scale = W / self.sw  # EMU -> canvas px
        self.media: dict[str, dict] = {}
        self.next_id = 1
        self.elements: dict[int, object] = {}  # shape id -> lxml element (to delete shapes in a cleaned copy)

    def _blob(self, part, el) -> bytes | None:
        blip = el.find(".//" + qn("a:blip"))
        rid = blip.get(qn("r:embed")) if blip is not None else None
        if not rid:
            return None
        try:
            return part.related_part(rid).blob
        except Exception:  # noqa: BLE001
            return None

    def _media(self, data: bytes) -> str:
        sha = hashlib.sha1(data).hexdigest()
        if sha not in self.media:
            try:
                self.media[sha] = {**_image_info(data), "data": data}
            except Exception:  # noqa: BLE001
                self.media[sha] = {"w": 0, "h": 0, "alpha": False, "format": "?", "data": data}
        return sha

    def _text(self, shape) -> dict:
        if not getattr(shape, "has_text_frame", False) or not shape.has_text_frame:
            return {}
        txt = shape.text_frame.text.strip()
        if not txt:
            return {}
        out = {"text": txt[:40], "text_len": len(txt)}
        for p in shape.text_frame.paragraphs:
            for r in p.runs:
                rpr = r._r.find(qn("a:rPr"))
                if r.font.size:
                    out["font_size"] = round(r.font.size / 12700 * (W / (self.sw / 12700)), 1)
                if rpr is not None:
                    c = self.theme.color(rpr.find(qn("a:solidFill")))
                    if c:
                        out["text_color"] = c
                    for t in ("a:ea", "a:latin"):
                        e = rpr.find(qn(t))
                        if e is not None and e.get("typeface"):
                            out.setdefault("font", self.theme.font(e.get("typeface")))
                    out["bold"] = rpr.get("b") == "1"
                if "font_size" in out:
                    break
            if "font_size" in out:
                break
        out.setdefault("font", self.theme.font("+mn-ea") or self.theme.font("+mn-latin"))
        return out

    def _walk(self, shapes, part, tf, source: str, out: list, group: int | None = None) -> None:
        """tf = (ox, oy, sx, sy): child EMU -> canvas px."""
        ox, oy, sx, sy = tf
        for shp in shapes:
            el = shp._element
            try:
                st = shp.shape_type
            except Exception:  # noqa: BLE001
                st = None
            if st == MSO_SHAPE_TYPE.GROUP:
                x = el.find(qn("p:grpSpPr")).find(qn("a:xfrm"))
                if x is None:
                    continue
                off, ext = x.find(qn("a:off")), x.find(qn("a:ext"))
                choff, chext = x.find(qn("a:chOff")), x.find(qn("a:chExt"))
                gx, gy = int(off.get("x")), int(off.get("y"))
                gw, gh = int(ext.get("cx")) or 1, int(ext.get("cy")) or 1
                cx0, cy0 = (int(choff.get("x")), int(choff.get("y"))) if choff is not None else (gx, gy)
                cw, ch = (int(chext.get("cx")) or 1, int(chext.get("cy")) or 1) if chext is not None else (gw, gh)
                k_x, k_y = gw / cw, gh / ch
                gid = self.next_id
                self.next_id += 1
                # child (cx) -> group space: gx + (cx - cx0) * k ; then -> page px through the parent transform
                ntf = (ox + (gx - cx0 * k_x) * sx, oy + (gy - cy0 * k_y) * sy, sx * k_x, sy * k_y)
                self._walk(shp.shapes, part, ntf, source, out, gid)
                continue
            left, top, width, height = shp.left, shp.top, shp.width, shp.height
            if left is None or width is None:
                continue
            self.elements[self.next_id] = el
            rec = {"id": self.next_id, "source": source, "group": group,
                   "x": round(ox + left * sx, 1), "y": round(oy + top * sy, 1), "w": round(width * sx, 1), "h": round(height * sy, 1),
                   "placeholder": bool(getattr(shp, "is_placeholder", False))}
            self.next_id += 1
            tag = etree.QName(el).localname
            sppr = el.find(qn("p:spPr"))
            style = el.find(qn("p:style"))
            if tag == "graphicFrame" or st in (MSO_SHAPE_TYPE.CHART, MSO_SHAPE_TYPE.TABLE, MSO_SHAPE_TYPE.DIAGRAM) or (st is None and tag not in ("sp", "pic", "cxnSp")):
                rec["kind"] = "graphic"
            elif tag == "pic" or st == MSO_SHAPE_TYPE.PICTURE:
                rec["kind"] = "picture"
            elif tag == "cxnSp" or st == MSO_SHAPE_TYPE.LINE:
                rec["kind"] = "line"
            else:
                g = _geom(el)
                fill, fkind = _fill(self.theme, sppr, style)
                if fkind == "blip":
                    rec["kind"] = "picture"
                elif g in ("rect", "roundRect", "ellipse", "line"):
                    rec["kind"] = g
                elif g == "unknown" and el.find(qn("p:nvSpPr")) is not None and el.find(qn("p:nvSpPr")).find(qn("p:cNvSpPr")).get("txBox") == "1":
                    rec["kind"] = "textbox"
                elif g == "unknown":
                    rec["kind"] = "textbox" if rec["placeholder"] else "freeform"
                else:
                    rec["kind"] = "freeform"
                    rec["prst"] = g
            if rec["kind"] == "picture":
                data = self._blob(part, el)
                if data:
                    rec["image"] = self._media(data)
                    m = self.media[rec["image"]]
                    rec.update(px_w=m["w"], px_h=m["h"], alpha=m["alpha"])
            if rec["kind"] not in ("picture", "graphic"):
                fill, fkind = _fill(self.theme, sppr, style)
                stroke, sw = _line(self.theme, sppr, style, self.scale)
                if fill:
                    rec["fill"] = fill
                if stroke and sw:
                    rec.update(stroke=stroke, stroke_width=sw)
                if rec["kind"] == "roundRect":
                    gd = sppr.find(".//" + qn("a:gd")) if sppr is not None else None
                    adj = int(gd.get("fmla").split()[-1]) if gd is not None and gd.get("fmla", "").startswith("val") else 16667
                    rec["radius"] = round(min(rec["w"], rec["h"]) * adj / 100000, 1)
                if rec["kind"] in ("rect", "roundRect") and not fill and not stroke and el.find(qn("p:txBody")) is not None:
                    rec["kind"] = "textbox"
            rec.update(self._text(shp))
            rec["area"] = round(rec["w"] * rec["h"] / (W * H), 4)
            out.append(rec)

    def _background(self, cSld_owner, part) -> dict | None:
        bg = cSld_owner._element.find(qn("p:cSld")).find(qn("p:bg"))
        if bg is None:
            return None
        pr = bg.find(qn("p:bgPr"))
        if pr is not None:
            for c in pr:
                tag = etree.QName(c).localname
                if tag == "blipFill":
                    data = self._blob(part, pr)
                    return {"type": "image", "image": self._media(data)} if data else None
                if tag == "solidFill":
                    return {"type": "color", "color": self.theme.color(c)}
                if tag == "gradFill":
                    gs = c.find(".//a:gs", NS)
                    return {"type": "color", "color": self.theme.color(gs)}
                if tag == "noFill":
                    return None
        ref = bg.find(qn("p:bgRef"))
        if ref is not None:
            return {"type": "color", "color": self.theme.color(ref) or "#FFFFFF"}
        return None

    def run(self) -> dict:
        ident = (0.0, 0.0, self.scale, self.scale)
        slides = []
        for i, slide in enumerate(self.prs.slides, 1):
            layout = slide.slide_layout
            master = layout.slide_master
            bg = self._background(slide, slide.part) or self._background(layout, layout.part) or self._background(master, master.part) \
                or {"type": "color", "color": self.theme.colors.get("lt1", "#FFFFFF")}
            shapes: list[dict] = []
            show_master = layout._element.get("showMasterSp") != "0" and slide._element.get("showMasterSp") != "0"
            if show_master:
                self._walk([s for s in master.shapes if not s.is_placeholder], master.part, ident, "master", shapes)
            self._walk([s for s in layout.shapes if not s.is_placeholder], layout.part, ident, "layout", shapes)
            self._walk(slide.shapes, slide.part, ident, "slide", shapes)
            slides.append({"index": i, "layout_name": layout.name, "background": bg, "shapes": shapes})
        data = {"slide_size": [int(self.sw), int(self.sh)], "theme_colors": self.theme.colors, "theme_fonts": self.theme.fonts,
                "slides": slides, "media": self.media}
        tag_shapes(data)
        return data


def tag_shapes(data: dict) -> None:
    """recurring / placeholder_text / photo / edge_art tags (task doc 8.1 step 2)."""
    slides = data["slides"]
    n = len(slides)
    for s in slides:
        for sh in s["shapes"]:
            tags = []
            same = sum(1 for o in slides if any(x["kind"] == sh["kind"] and abs(x["x"] - sh["x"]) <= 8 and abs(x["y"] - sh["y"]) <= 8
                                                 and abs(x["w"] - sh["w"]) <= 8 and abs(x["h"] - sh["h"]) <= 8 for x in o["shapes"]))
            if n > 1 and same / n > 0.4:
                tags.append("recurring")
            if sh.get("text") and PLACEHOLDER_TEXT.search(sh["text"]):
                tags.append("placeholder_text")
            if sh["kind"] == "picture":
                if not sh.get("alpha") and sh["area"] > 0.08:
                    tags.append("photo")
                edge = 24
                if sh.get("alpha") and (sh["x"] <= edge or sh["y"] <= edge or sh["x"] + sh["w"] >= W - edge or sh["y"] + sh["h"] >= H - edge):
                    tags.append("edge_art")
            sh["tags"] = tags


def extract(path: Path) -> dict:
    """Structure of a .pptx in 1280x720 canvas px (python-pptx + lxml only, no network)."""
    return Extractor(path).run()


def summary(structure: dict, max_shapes: int = 30) -> dict:
    """Compact JSON for the model and the report (no image bytes)."""
    out = []
    for s in structure["slides"]:
        shapes = []
        for sh in s["shapes"][:max_shapes]:
            d = {k: sh[k] for k in ("id", "kind", "source", "tags") if sh.get(k) is not None}
            d["box"] = [round(sh["x"]), round(sh["y"]), round(sh["w"]), round(sh["h"])]
            for k in ("fill", "stroke", "text", "font_size", "text_color", "alpha", "placeholder", "group"):
                if sh.get(k) not in (None, False, []):
                    d[k] = sh[k]
            shapes.append(d)
        bg = s["background"]
        out.append({"page": s["index"], "background": bg["type"] + (f" {bg.get('color')}" if bg.get("color") else ""),
                    "shapes": shapes, "more_shapes": max(0, len(s["shapes"]) - max_shapes)})
    return {"slides": out}


def media_json(structure: dict) -> dict:
    return {k: {kk: vv for kk, vv in v.items() if kk != "data"} for k, v in structure["media"].items()}


def dump(structure: dict) -> str:
    return json.dumps({**structure, "media": media_json(structure)}, ensure_ascii=False, indent=1)

