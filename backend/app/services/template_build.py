"""PPTX import, steps 3-5: thumbnails, page classification (model, with a rule fallback) and template assembly.
Entry point: import_pptx(). See template_import.py for checking and extraction."""
import colorsys
import io
import json
import re
import shutil
import tempfile
import time
from collections import Counter
from pathlib import Path
from typing import Callable

from PIL import Image
from sqlalchemy.orm import Session

from ..config import get_settings
from ..layout.color import blend, contrast, ensure_contrast, luminance
from ..models import Template, new_id
from . import pptx_render
from .template_import import ImportProblem, Extractor, W, H, check, extract, summary

KINDS = ("cover", "toc", "section", "content", "end")
KIND_ZH = {"cover": "封面", "toc": "目录", "section": "章节页", "content": "内容页", "end": "结束页"}
FONT_MAP = [  # (pattern, open-source family)
    (re.compile(r"楷|Kai", re.I), "LXGW WenKai"),
    (re.compile(r"宋|Song|Times|Georgia|Serif|明朝|Ming", re.I), "Noto Serif SC"),
    (re.compile(r"雅黑|YaHei|黑体|Hei|等线|DengXian|Arial|Calibri|PingFang|Helvetica|Segoe|思源黑|Source Han Sans|Noto Sans", re.I), "Noto Sans SC"),
]
IMPORT_VERSION = 4  # bump when the assembly changes; older imports of the same file are not reused
MAX_DECOR_IMAGES = 6
MAX_DECOR_AREA = 0.12  # rules: prefer content pages whose corner art is small
CORNER_ART_H = 0.25    # corner art is scaled down to at most 25 % of the page height and pinned to its corner
DECOR_MAX_BYTES = 600 * 1024

CLASSIFY_INSTRUCTIONS = """你在分析一个 PPT 模板文件，目的是只取它的风格（背景、外框、标题框、装饰图、配色），以后用自己的版式往里填内容。
输入：一张缩略图总览（每页左上角标了 P页码）和每页的形状列表（id、类型、位置 [x,y,w,h]（1280×720 坐标）、颜色、文字前 40 字、标签）。
标签含义：recurring＝同一位置的同类形状在很多页出现；placeholder_text＝占位文字；photo＝示例照片；edge_art＝贴边的透明装饰图（植物、花等）。
请判断：
- pages：封面、目录、章节页、内容页、结束页各用哪一页（写页码）。没有就写 null；结束页常常没有，可以借用章节页或封面的页码。
  内容页选最能代表"普通内容页"的那一页：有外框、标题框、贴边装饰图，示例照片和图示越少越好。贴边装饰图组装时会缩小放到角上，所以大小不限。
- palette：模板本身的配色（6 个 #RRGGBB）：bg 页面底色、primary 主色（标题、强调）、secondary、accent、text 正文、text_muted 次要文字。正文对底色要清楚可读。
- content：内容页上 title_box_shape_id＝标题框（圆角矩形等，没有就 null），title_text_shape_id＝标题文字框，
  decor_shape_ids＝要作为模板部件保留的形状（外框、贴边装饰图，最多 6 个；不要选示例照片；装饰图优先选整株完整的小盆栽这类透明图），drop_shape_ids＝要丢掉的形状（占位文字、示例照片、示例图示）。
- name：模板名（中文，10 字以内）；style_brief：一句话风格描述；notes：取不出来的东西，一两句话，没有就写空字符串。"""

_NULLABLE_INT = {"type": ["integer", "null"]}
CLASSIFY_SCHEMA = {
    "type": "object", "additionalProperties": False,
    "required": ["name", "style_brief", "pages", "palette", "content", "notes"],
    "properties": {
        "name": {"type": "string"}, "style_brief": {"type": "string"}, "notes": {"type": "string"},
        "pages": {"type": "object", "additionalProperties": False, "required": list(KINDS), "properties": {k: _NULLABLE_INT for k in KINDS}},
        "palette": {"type": "object", "additionalProperties": False, "required": ["bg", "primary", "secondary", "accent", "text", "text_muted"],
                    "properties": {k: {"type": "string"} for k in ["bg", "primary", "secondary", "accent", "text", "text_muted"]}},
        "content": {"type": "object", "additionalProperties": False,
                    "required": ["title_box_shape_id", "title_text_shape_id", "decor_shape_ids", "drop_shape_ids"],
                    "properties": {"title_box_shape_id": _NULLABLE_INT, "title_text_shape_id": _NULLABLE_INT,
                                   "decor_shape_ids": {"type": "array", "items": {"type": "integer"}},
                                   "drop_shape_ids": {"type": "array", "items": {"type": "integer"}}}},
    },
}


# ---------------------------------------------------------------- step 3: thumbnails

def render(path: Path, structure: dict) -> tuple[dict[int, bytes], str]:
    """Slide thumbnails and the renderer used ("com" | "structural")."""
    if pptx_render.com_available():
        try:
            return pptx_render.render_com(path, None, 960), "com"
        except Exception:  # noqa: BLE001  (no Office / COM error -> structural preview)
            pass
    return pptx_render.render_structural(structure), "structural"


# ---------------------------------------------------------------- step 4: classify

def _slide(structure: dict, idx: int | None) -> dict | None:
    return next((s for s in structure["slides"] if s["index"] == idx), None) if idx else None


def _is_frame(sh: dict) -> bool:
    return sh["kind"] in ("rect", "roundRect") and sh.get("stroke") and not sh.get("fill") and sh["area"] > 0.6 and not sh.get("text")


def _title_box_candidates(sl: dict) -> list[dict]:
    return [sh for sh in sl["shapes"] if sh["kind"] in ("rect", "roundRect") and (sh.get("stroke") or sh.get("fill")) and sh["y"] < H * 0.25
            and W * 0.12 < sh["w"] < W * 0.8 and 36 < sh["h"] < 150 and not _is_frame(sh)]


def _overlaps(a: dict, b: dict) -> bool:
    cx, cy = a["x"] + a["w"] / 2, a["y"] + a["h"] / 2
    return b["x"] <= cx <= b["x"] + b["w"] and b["y"] <= cy <= b["y"] + b["h"]


def _hsv(c: str) -> tuple[float, float, float]:
    return colorsys.rgb_to_hsv(*(int(c[i:i + 2], 16) / 255 for i in (1, 3, 5)))


def _dist(a: str, b: str) -> float:
    return sum((int(a[i:i + 2], 16) - int(b[i:i + 2], 16)) ** 2 for i in (1, 3, 5)) ** 0.5


def rule_palette(structure: dict, bg: str) -> dict:
    cnt: Counter = Counter()
    text_cnt: Counter = Counter()
    for s in structure["slides"]:
        for sh in s["shapes"]:
            for k in ("fill", "stroke"):
                if sh.get(k):
                    cnt[sh[k]] += 1
            if sh.get("text_color"):
                text_cnt[sh["text_color"]] += max(1, sh.get("text_len", 1) // 20)
                cnt[sh["text_color"]] += 1
    saturated = [c for c, _ in cnt.most_common() if _hsv(c)[1] > 0.25 and 0.15 < _hsv(c)[2] < 0.95]
    picks: list[str] = []
    for c in saturated:
        if all(_dist(c, p) > 60 for p in picks):
            picks.append(c)
        if len(picks) == 3:
            break
    while len(picks) < 3:
        picks.append(blend(picks[-1] if picks else "#4A6A8A", "#000000" if len(picks) % 2 else "#FFFFFF", 0.3))
    darks = [c for c, _ in text_cnt.most_common() if luminance(c) < 0.25]
    text = ensure_contrast(darks[0] if darks else ("#F2F2F2" if luminance(bg) < 0.25 else "#2B2B2B"), bg, 4.5)
    return {"bg": bg, "primary": picks[0], "secondary": picks[1], "accent": picks[2], "text": text,
            "text_muted": ensure_contrast(blend(text, bg, 0.3), bg, 4.5)}


def classify_rules(structure: dict) -> dict:
    slides = structure["slides"]
    pages: dict[str, int | None] = {k: None for k in KINDS}
    pages["cover"] = 1
    for s in slides:
        if any(re.search(r"目\s*录|CONTENTS?", sh.get("text") or "", re.I) for sh in s["shapes"]):
            pages["toc"] = s["index"]
            break
    def recurring(s):
        return sum(1 for sh in s["shapes"] if "recurring" in sh["tags"])
    def photos(s):
        return sum(1 for sh in s["shapes"] if "photo" in sh["tags"])
    rest = [s for s in slides if s["index"] not in (pages["cover"], pages["toc"])] or slides
    best = max(recurring(s) for s in rest)
    group = [s for s in rest if recurring(s) == best]
    def big_art(s):
        return sum(1 for sh in s["shapes"] if "edge_art" in sh["tags"] and sh["area"] > MAX_DECOR_AREA)
    pages["content"] = min(group, key=lambda s: (big_art(s), photos(s), s["index"]))["index"]
    bg_count = Counter(s["background"].get("image") for s in slides if s["background"]["type"] == "image")
    for s in slides:
        if s["index"] in (pages["cover"], pages["toc"], pages["content"]):
            continue
        texts = [sh for sh in s["shapes"] if sh.get("text")]
        if s["background"]["type"] == "image" and len(texts) <= 3 and bg_count[s["background"]["image"]] >= 2:
            pages["section"] = s["index"]
            break
    cs = _slide(structure, pages["content"])
    boxes = _title_box_candidates(cs)
    box = min(boxes, key=lambda b: (b["y"], b["x"])) if boxes else None
    title_text = next((sh for sh in cs["shapes"] if sh.get("text") and box and _overlaps(sh, box)), None)
    decor = [sh["id"] for sh in cs["shapes"] if _is_frame(sh)] + \
            [sh["id"] for sh in cs["shapes"] if "edge_art" in sh["tags"]][:MAX_DECOR_IMAGES]
    keep = set(decor) | {x["id"] for x in (box, title_text) if x}
    drop = [sh["id"] for sh in cs["shapes"] if sh["id"] not in keep and sh["source"] == "slide"]
    bg = cs["background"].get("color") or "#FFFFFF"
    return {"name": "", "style_brief": "", "pages": pages, "palette": rule_palette(structure, bg),
            "content": {"title_box_shape_id": box["id"] if box else None, "title_text_shape_id": title_text["id"] if title_text else None,
                        "decor_shape_ids": decor, "drop_shape_ids": drop}, "notes": "", "by": "rules"}


def classify(structure: dict, thumbs: dict[int, bytes], use_model: bool = True) -> dict:
    """One structured model call (overview image + compact structure); the rule fallback fills anything missing."""
    rules = classify_rules(structure)
    if not use_model:
        return rules
    from .openai_client import image_url, structured
    try:
        sheet = pptx_render.contact_sheet(thumbs)
        content = [{"type": "input_text", "text": json.dumps(summary(structure), ensure_ascii=False)},
                   {"type": "input_image", "image_url": image_url(sheet, "image/jpeg")}]
        d = structured(CLASSIFY_INSTRUCTIONS, content, "template_pages", CLASSIFY_SCHEMA)
    except Exception as e:  # noqa: BLE001
        return {**rules, "notes": f"模型识别失败，按规则识别：{type(e).__name__}"}
    n = len(structure["slides"])
    for k in KINDS:
        v = d["pages"].get(k)
        d["pages"][k] = v if isinstance(v, int) and 1 <= v <= n else rules["pages"][k] if k != "end" else None
    if not d["pages"]["content"]:
        d["pages"]["content"] = rules["pages"]["content"]
    ids = {sh["id"] for sh in _slide(structure, d["pages"]["content"])["shapes"]}
    c = d["content"]
    for k in ("title_box_shape_id", "title_text_shape_id"):
        if c.get(k) not in ids:
            c[k] = None
    c["decor_shape_ids"] = [i for i in c["decor_shape_ids"] if i in ids]
    c["drop_shape_ids"] = [i for i in c["drop_shape_ids"] if i in ids]
    for k, v in list(d["palette"].items()):
        if not re.fullmatch(r"#[0-9A-Fa-f]{6}", v or ""):
            d["palette"][k] = rules["palette"][k]
        else:
            d["palette"][k] = v.upper()
    d["by"] = "model"
    return d


# ---------------------------------------------------------------- step 5: build

def map_font(name: str | None) -> str:
    for pat, fam in FONT_MAP:
        if name and pat.search(name):
            return fam
    return "Noto Sans SC"


def _png_under(data: bytes, limit: int = DECOR_MAX_BYTES) -> bytes:
    im = Image.open(io.BytesIO(data)).convert("RGBA")
    while True:
        buf = io.BytesIO()
        im.save(buf, "PNG", optimize=True)
        if buf.tell() <= limit or im.width < 200:
            return buf.getvalue()
        im = im.resize((round(im.width * 0.8), round(im.height * 0.8)), Image.LANCZOS)


def _jpeg(data: bytes, size=(1920, 1080)) -> bytes:
    im = Image.open(io.BytesIO(data)).convert("RGB").resize(size, Image.LANCZOS)
    buf = io.BytesIO()
    im.save(buf, "JPEG", quality=88)
    return buf.getvalue()


def _cleaned_renders(path: Path, plan: dict[int, set[int]]) -> dict[int, bytes]:
    """With COM: copy the file, delete the given shape ids on each page, render those pages (background art incl.
    freeforms, groups and diagrams that we can't convert stays in the picture)."""
    from pptx import Presentation  # noqa: F401
    tmp = Path(tempfile.mkdtemp())
    try:
        copy = tmp / "clean.pptx"
        shutil.copy(path, copy)
        ex = Extractor(copy)
        ex.run()
        for ids in plan.values():
            for i in ids:
                el = ex.elements.get(i)
                if el is not None and el.getparent() is not None:
                    el.getparent().remove(el)
        ex.prs.save(str(copy))
        return pptx_render.render_com(copy, sorted(plan), 1920)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def _body_slot(box: dict | None, frame: dict | None) -> dict:
    """Body area: inside the frame (or page margins) and below the title box. Corner art is not cut out here; the
    layout engine avoids it only where content would actually touch it (slots.content.avoid)."""
    if frame:
        x0, y0, x1, y1 = frame["x"] + 28, frame["y"] + 24, frame["x"] + frame["w"] - 28, frame["y"] + frame["h"] - 24
    else:
        x0, y0, x1, y1 = 64, 48, W - 64, H - 48
    if box:
        y0 = max(y0, box["y"] + box["h"] + 24)
    return {"x": round(x0), "y": round(y0), "w": round(x1 - x0), "h": round(y1 - y0)}


def art_complete(data: bytes) -> bool:
    """A cut-out that is transparent along all four borders of its own image (a whole potted plant), as opposed to a
    fragment designed to bleed off the page (a branch cut by the image edge)."""
    try:
        im = Image.open(io.BytesIO(data)).convert("RGBA")
    except Exception:  # noqa: BLE001
        return False
    a = im.getchannel("A")
    w, h = im.size
    b = max(2, min(w, h) // 100)
    for box in ((0, 0, b, h), (w - b, 0, w, h), (0, 0, w, b), (0, h - b, w, h)):
        px = list(a.crop(box).getdata())
        if sum(1 for v in px if v > 128) / max(1, len(px)) > 0.02:
            return False
    return True


def pick_corner_art(structure: dict, decor_ids: set[int], content_index: int) -> tuple[list[dict], bool]:
    """Corner decoration for content pages: prefer one complete small cut-out (from any page; whole plants with a
    moderate aspect first, then the ones the model picked, then the smallest). Returns (pictures, complete?)."""
    seen, cands = set(), []
    for s in structure["slides"]:
        for sh in s["shapes"]:
            if sh["kind"] != "picture" or not sh.get("alpha") or not sh.get("image") or sh["image"] in seen or sh.get("text"):
                continue
            seen.add(sh["image"])
            m = structure["media"][sh["image"]]
            if not m.get("w") or not art_complete(m["data"]):
                continue
            aspect = m["w"] / m["h"]
            cands.append(((not 0.55 <= aspect <= 1.8), sh["id"] not in decor_ids, s["index"] != content_index, sh["area"], sh))
    if cands:
        return [min(cands, key=lambda c: c[:4])[4]], True
    return [], False


def corner_box(d: dict, media: dict, frame: dict | None) -> dict:
    """Scale a decor picture to at most CORNER_ART_H of the page height with the aspect of its pixels (shown whole) and
    pin it to the corner nearest to its centre, inside the frame line (never covering it)."""
    pw, ph = (media.get("w") or d["w"]), (media.get("h") or d["h"])
    h = min(H * CORNER_ART_H, d["h"] if d["y"] >= 0 and d["y"] + d["h"] <= H else H * CORNER_ART_H)
    w = h * pw / ph
    cx, cy = d["x"] + d["w"] / 2, d["y"] + d["h"] / 2
    if frame:
        inset = frame.get("stroke_width", 1) + 8
        x0, y0, x1, y1 = frame["x"] + inset, frame["y"] + inset, frame["x"] + frame["w"] - inset, frame["y"] + frame["h"] - inset
    else:
        x0, y0, x1, y1 = 16, 16, W - 16, H - 16
    x = x0 if cx < W / 2 else x1 - w
    y = y0 if cy < H / 2 else y1 - h
    return {"x": round(x), "y": round(y), "w": round(w), "h": round(h)}


def build(path: Path, structure: dict, decision: dict, out_dir: Path, renderer: str, filename: str) -> tuple[dict, dict]:
    """Writes template.json + images into out_dir. Returns (template, report)."""
    from .template_gen import safe_area
    out_dir.mkdir(parents=True, exist_ok=True)
    pages = dict(decision["pages"])
    report = {"pages": {}, "font_map": {}, "kept": [], "dropped": [], "renderer": renderer, "notes": [], "by": decision.get("by"),
              "slide_count": len(structure["slides"])}
    if decision.get("notes"):
        report["notes"].append(decision["notes"])
    if not pages.get("end"):
        pages["end"] = pages.get("section") or pages.get("cover")
        report["notes"].append(f"没有单独的结束页，借用第 {pages['end']} 页（{KIND_ZH['section' if pages.get('section') else 'cover']}）的背景")
    cs = _slide(structure, pages["content"])
    c = decision["content"]
    by_id = {sh["id"]: sh for s in structure["slides"] for sh in s["shapes"]}
    box = by_id.get(c.get("title_box_shape_id"))
    title_text = by_id.get(c.get("title_text_shape_id"))
    decor_ids = list(dict.fromkeys(c.get("decor_shape_ids") or []))
    # never keep example photos or placeholder text as decor
    decor = [by_id[i] for i in decor_ids if i in by_id and "photo" not in by_id[i]["tags"] and not by_id[i].get("text")]
    frame = next((d for d in decor if _is_frame(d)), None) or next((sh for sh in cs["shapes"] if _is_frame(sh)), None)
    if frame and frame not in decor:
        decor.insert(0, frame)
    simple = [d for d in decor if d["kind"] in ("rect", "roundRect", "ellipse", "line") or (d["kind"] == "picture" and d.get("image"))]
    art, art_whole = pick_corner_art(structure, set(decor_ids), cs["index"])
    if not art_whole:  # no complete cut-out anywhere: fall back to what the model picked (shrunk into the corner)
        art = [d for d in simple if d["kind"] == "picture"][:1]
        if art:
            report["notes"].append("模板里没有完整的透明装饰图，角上的装饰图是缩小后的局部")
    for d in simple:
        if d["kind"] == "picture" and d not in art:
            report["dropped"].append({"page": cs["index"], "id": d["id"], "kind": d["kind"], "reason": "换成了能完整放下的小装饰图"})
    decor_imgs = art
    simple = [d for d in simple if d["kind"] != "picture"] + decor_imgs
    body = _body_slot(box, frame)
    corner = {d["id"]: corner_box(d, structure["media"][d["image"]], frame) for d in decor_imgs}
    avoid = [c for c in corner.values() if c["x"] < body["x"] + body["w"] and body["x"] < c["x"] + c["w"]
             and c["y"] < body["y"] + body["h"] and body["y"] < c["y"] + c["h"]]
    complex_decor = [d for d in decor if d not in simple and d["kind"] != "picture"]  # unused pictures are dropped, not baked in

    # --- backgrounds
    def page_drop(s: dict) -> set[int]:
        return {sh["id"] for sh in s["shapes"] if sh["source"] == "slide" and (
            sh.get("text") or sh["placeholder"] or "photo" in sh["tags"] or (sh["kind"] == "picture" and not sh.get("alpha") and sh["area"] < 0.9))}
    plan: dict[int, set[int]] = {}
    for k in ("cover", "toc", "section", "end"):
        s = _slide(structure, pages.get(k))
        if s:
            plan[s["index"]] = plan.get(s["index"], set()) | page_drop(s)
    # content page: everything on the slide goes except complex decor the model asked to keep (it stays in the rendered background)
    content_drop = {sh["id"] for sh in cs["shapes"] if sh["source"] == "slide"} - {d["id"] for d in complex_decor}
    plan[cs["index"]] = plan.get(cs["index"], set()) | content_drop
    content_left = [sh for sh in cs["shapes"] if sh["id"] not in content_drop]
    renders: dict[int, bytes] = {}
    if renderer == "com":
        try:
            renders = _cleaned_renders(path, plan)
        except Exception as e:  # noqa: BLE001
            report["notes"].append(f"Office 渲染背景失败，只用页面自带的背景：{type(e).__name__}")
            renderer = report["renderer"] = "structural"
    backgrounds = {}
    for k in KINDS:
        s = _slide(structure, pages.get(k))
        if not s:
            continue
        bg = s["background"]
        entry = {"src": None, "color": bg.get("color") or "#FFFFFF"}
        data = None
        if k == "content" and not content_left and bg["type"] == "color":
            data = None  # nothing left but the plain colour
        elif renders.get(s["index"]):
            data = renders[s["index"]]
        elif bg["type"] == "image":
            data = structure["media"][bg["image"]]["data"]
        if renderer != "com":
            lost = [sh for sh in s["shapes"] if sh["kind"] in ("freeform", "graphic") and sh["source"] == "slide" and not sh.get("text")]
            if lost and k != "content":
                report["notes"].append(f"{KIND_ZH[k]}（第 {s['index']} 页）上的 {len(lost)} 个图形没有取出来（没有 Office，只用了页面背景）")
        if data:
            jpg = _jpeg(data)
            name = f"{k}.jpg"
            (out_dir / name).write_bytes(jpg)
            im = Image.open(io.BytesIO(jpg)).convert("RGB").resize((32, 18))
            px = list(im.getdata())
            avg = "#{:02X}{:02X}{:02X}".format(*(round(sum(p[i] for p in px) / len(px)) for i in range(3)))
            entry.update(src=name, safe_area=safe_area(_png(jpg)), is_dark=luminance(avg) < 0.18)
            entry["color"] = entry["color"] if bg["type"] == "color" else avg
        else:
            entry.update(is_dark=luminance(entry["color"]) < 0.18, safe_area={"x": 0.05, "y": 0.06, "w": 0.9, "h": 0.88})
        backgrounds[k] = entry
        report["pages"][k] = s["index"]
    backgrounds.setdefault("section", dict(backgrounds["content"]))
    backgrounds.setdefault("cover", dict(backgrounds["content"]))

    # --- decor for content pages
    items = []
    (out_dir / "decor").mkdir(exist_ok=True)
    for d in simple:
        if d["kind"] == "picture":
            m = structure["media"][d["image"]]
            name = f"decor/{d['image'][:10]}.png"
            if not (out_dir / name).exists():
                (out_dir / name).write_bytes(_png_under(m["data"]))
            items.append({"type": "image", **corner[d["id"]], "image": {"src": name, "fit": "contain"}})
            src_page = next(sl["index"] for sl in structure["slides"] if any(x["id"] == d["id"] for x in sl["shapes"]))
            report["kept"].append({"page": src_page, "id": d["id"], "kind": d["kind"], "as": "装饰图（完整）" if art_whole else "装饰图"})
        else:
            shape = {"kind": "line" if d["kind"] == "line" else ("ellipse" if d["kind"] == "ellipse" else "rect"), "fill": d.get("fill"),
                     "radius": round(d.get("radius", 0))}
            if d.get("stroke"):
                shape.update(stroke=d["stroke"], stroke_width=max(1, round(d.get("stroke_width", 1), 1)))
            items.append({"type": "shape", "x": round(d["x"]), "y": round(d["y"]), "w": round(d["w"]), "h": round(d["h"]), "shape": shape})
            report["kept"].append({"page": cs["index"], "id": d["id"], "kind": d["kind"], "as": "外框" if d is frame else "形状"})
    for d in complex_decor:
        report["kept" if renderer == "com" else "dropped"].append(
            {"page": cs["index"], "id": d["id"], "kind": d["kind"], **({"as": "并进背景图"} if renderer == "com" else {"reason": "复杂图形，没有 Office 时取不出来"})})
    reported = {d["id"] for d in report["dropped"]}
    for sh in cs["shapes"]:
        if sh["id"] in content_drop and sh not in simple and sh is not box and sh["id"] not in reported:
            reason = "占位文字" if "placeholder_text" in sh["tags"] or sh.get("text") else "示例照片" if sh["kind"] == "picture" else "示例图示"
            report["dropped"].append({"page": cs["index"], "id": sh["id"], "kind": sh["kind"], "reason": reason})

    # --- palette, fonts
    pal = dict(decision["palette"])
    content_bg = backgrounds["content"]["color"]
    pal["bg"] = content_bg
    pal["text"] = ensure_contrast(pal["text"], content_bg, 4.5)
    pal["text_muted"] = ensure_contrast(pal["text_muted"], content_bg, 4.5)
    def real_text(t: str) -> bool:  # icon fonts (FontAwesome ...) put private-use characters in the text
        return any(not 0xE000 <= ord(ch) <= 0xF8FF for ch in t if not ch.isspace())
    fonts_seen = Counter(sh.get("font") for s in structure["slides"] for sh in s["shapes"]
                         if sh.get("font") and not sh["font"].startswith("+") and sh.get("text") and real_text(sh["text"]))
    for f in fonts_seen:
        report["font_map"][f] = map_font(f)
    body_font = map_font(fonts_seen.most_common(1)[0][0]) if fonts_seen else "Noto Sans SC"
    title_font = map_font(title_text.get("font")) if title_text else body_font

    # --- slots
    slots = {}
    if box:
        centered = abs(box["x"] + box["w"] / 2 - W / 2) < 40
        pad = round(min(40, max(16, (title_text["x"] - box["x"]) if title_text else 24)))
        tcolor = (title_text or {}).get("text_color") or pal["primary"]
        sw = box.get("stroke_width", 0)
        slot_w = min(W - 2 * box["x"], 1000) if not centered else min(1000, W - 2 * 64)
        slots["title"] = {"x": round(box["x"]) if not centered else round(W / 2 - slot_w / 2), "y": round(box["y"]), "w": round(max(box["w"], slot_w)),
                          "h": round(box["h"]), "align": "center" if centered else "left", "color": tcolor,
                          "box": {"fill": box.get("fill"), "stroke": box.get("stroke"), "stroke_width": round(sw, 1) if sw else None,
                                  "radius": round(box.get("radius", 0)), "pad_x": pad, "hug": True}}
        report["kept"].append({"page": cs["index"], "id": box["id"], "kind": box["kind"], "as": "标题框"})
        slots["page_number"] = {"x": body["x"] + body["w"] - 70, "y": round(box["y"] + (box["h"] - 28) / 2), "w": 70, "h": 28, "align": "right"}
    elif title_text:
        slots["title"] = {"x": round(title_text["x"]), "y": round(title_text["y"]), "w": round(max(title_text["w"], 800)), "h": round(title_text["h"]),
                          "align": "left", "color": title_text.get("text_color") or pal["primary"]}
    slots["body"] = body
    if avoid:
        slots["avoid"] = avoid
    primary = pal["primary"]
    components = {"card": {"fill": "#FFFFFF" if luminance(content_bg) > 0.5 else blend(content_bg, "#FFFFFF", 0.1),
                           "stroke": blend(primary, content_bg, 0.55), "stroke_width": 1.5, "radius": 16},
                  "band": {"fill": primary, "text": "#FFFFFF" if contrast("#FFFFFF", primary) >= contrast("#1F2328", primary) else "#1F2328"},
                  "callout": {"fill": blend(content_bg, primary, 0.14), "radius": 14},
                  "accents": [primary, pal["accent"], pal["secondary"]]}
    name = (decision.get("name") or "").strip() or re.sub(r"(通用)?PPT|模板|\.pptx$", "", Path(filename).stem, flags=re.I).strip() or "导入的模板"
    t = {"version": 2, "id": out_dir.name, "name": name[:20], "source": "imported",
         "style_brief": decision.get("style_brief") or f"从 {filename} 导入的模板",
         "palette": pal, "fonts": {"title": title_font, "body": body_font}, "backgrounds": backgrounds,
         "decor": {"content": items}, "slots": {"content": slots}, "components": components,
         "font_map": report["font_map"], "origin_file": filename, "import_report": report}
    (out_dir / "template.json").write_text(json.dumps(t, ensure_ascii=False, indent=2), encoding="utf-8")
    return t, report


def _png(jpg: bytes) -> bytes:
    buf = io.BytesIO()
    Image.open(io.BytesIO(jpg)).convert("RGB").save(buf, "PNG")
    return buf.getvalue()


def file_hash(path: Path) -> str:
    import hashlib
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def find_import(db: Session, sha: str) -> Template | None:
    """An earlier import of the same file (same content hash, same import version) that still exists."""
    from sqlalchemy import select
    from .templates import template_dir
    for row in db.scalars(select(Template).where(Template.source == "imported").order_by(Template.created_at)):
        d = template_dir(row.id)
        if not d:
            continue
        try:
            t = json.loads((d / "template.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if t.get("origin_sha256") == sha and t.get("import_version") == IMPORT_VERSION:
            return row
    return None


def import_pptx(db: Session, path: Path, filename: str, name: str | None = None, use_model: bool = True,
                progress: Callable[[str, str, str], None] = lambda *a: None, conversation_id: str | None = None,
                force: bool = False) -> dict:
    """Full import; returns {"template": info, "report": report}. progress(step, label, state).
    The same file (by content hash) imported again reuses the earlier template without calling the model, unless force."""
    from .templates import info, load_template
    t0 = time.time()
    progress("read", "读取文件", "start")
    check(path, filename)
    sha = file_hash(path)
    if not force and (row := find_import(db, sha)):
        t = load_template(row.id)
        report = {**(t.get("import_report") or {}), "reused": True, "seconds": round(time.time() - t0, 1)}
        progress("read", "读取文件", "done")
        for step, label in (("classify", "识别页面类型"), ("extract", "提取部件"), ("preview", "生成预览")):
            progress(step, label, "start")
            progress(step, label, "done")
        return {"template": info(t, row), "report": report}
    structure = extract(path)
    progress("read", "读取文件", "done")
    progress("classify", "识别页面类型", "start")
    thumbs, renderer = render(path, structure)
    decision = classify(structure, thumbs, use_model)
    progress("classify", "识别页面类型", "done")
    progress("extract", "提取部件", "start")
    tid = new_id()
    out_dir = get_settings().data_path / "templates" / tid
    try:
        t, report = build(path, structure, decision, out_dir, renderer, filename)
    except Exception:
        shutil.rmtree(out_dir, ignore_errors=True)
        raise
    t.update(origin_sha256=sha, import_version=IMPORT_VERSION)
    if name:
        t["name"] = name.strip()[:20]
    (out_dir / "template.json").write_text(json.dumps(t, ensure_ascii=False, indent=2), encoding="utf-8")
    progress("extract", "提取部件", "done")
    progress("preview", "生成预览", "start")
    thumb_dir = out_dir / "thumbs"
    thumb_dir.mkdir(exist_ok=True)
    for k, i in report["pages"].items():
        if thumbs.get(i):
            Image.open(io.BytesIO(thumbs[i])).convert("RGB").resize((480, 270)).save(thumb_dir / f"{k}.jpg", quality=85)
    report["thumbs"] = {k: f"/assets/templates/{tid}/thumbs/{k}.jpg" for k in report["pages"] if (thumb_dir / f"{k}.jpg").exists()}
    report["seconds"] = round(time.time() - t0, 1)
    t["import_report"] = report
    (out_dir / "template.json").write_text(json.dumps(t, ensure_ascii=False, indent=2), encoding="utf-8")
    row = Template(id=tid, name=t["name"], source="imported", style_brief=t["style_brief"], dir_path=str(out_dir),
                   origin_conversation_id=conversation_id)
    db.add(row)
    db.commit()
    progress("preview", "生成预览", "done")
    progress("check", "检查封面和目录", "start")
    from .template_check import run_check
    run_check(tid, use_model=use_model)  # v0.3.2: errors are recorded in the template, the import still succeeds
    progress("check", "检查封面和目录", "done")
    return {"template": info(load_template(tid), row), "report": report}


__all__ = ["import_pptx", "ImportProblem", "classify_rules", "build", "render", "map_font"]
