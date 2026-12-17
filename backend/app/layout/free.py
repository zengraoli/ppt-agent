"""HTML free design: page HTML -> elements, automatic fixes and checks (v0.3.1 task doc sections 6, 7, 9.1). Pure functions:
no network, no database. The model calls live in services/free_design.py.

Coordinates: parse() returns elements in canvas coordinates (body offset added, rounded); fit() and check() take the body
rectangle and work in canvas coordinates too; to_html() writes body-relative coordinates again.
"""
import copy
import math
import re

import lxml.html

from . import measure
from .color import contrast, ensure_contrast
from .layouts.base import eid
from .tocnum import strip_toc

FULL_LAYOUTS = ("cover", "toc", "section", "end", "statement")
COVER_MAX_CROP = 0.10  # object-fit: cover that would cut off more of the picture than this becomes contain (6.3)
BRIEF_MAX = 60  # characters of the style call's brief (9.1)
FULL_COVER_MAX = 0.5  # full-page designs: a shape (opacity >= 0.5) over this share of the canvas, darker / lighter than the page, is hard (round 9)
IMAGE_MIN_AREA = 0.25  # a picture smaller than this share of the design area is a minor problem (round 8)
OUT_TOL = 6
MIN_TEXT = 13
LH_MIN, LH_MAX = 1.15, 2.0  # 1.15 not 1.0: see task doc 6.3 (browser vs WPS deviation at line-height 1.0)
GEOM = ("left", "top", "width", "height")
ALLOWED = {
    "shape": {*GEOM, "background", "background-color", "border", "border-radius", "opacity"},
    "text": {*GEOM, "text-align", "font-size", "color", "font-weight", "font-family", "line-height"},
    "icon": {*GEOM, "color"}, "image": {*GEOM, "object-fit", "border-radius"}, "line": {"color", "border-width"},
    "p": {"font-size", "color", "font-weight", "font-family", "line-height", "margin-top", "margin"},
    "span": {"color", "font-weight"},
}
NAMED = {"white": "#FFFFFF", "black": "#000000"}
BLOCK = {"p", "div", "h1", "h2", "h3", "h4", "h5", "h6", "li"}
INLINE_KEEP = ("b", "strong", "span")
INLINE_TEXT = ("i", "em", "u", "a", "font", "small", "sup", "sub")
HEX6 = re.compile(r"^#[0-9A-Fa-f]{6}$")
DROP_CONTENT = ("title", "lead", "takeaway", "source", "notes", "design", "image", "caption")
DROP_FULL = ("notes", "design", "image", "caption")


# ================================================================================================== fonts, icons
def font_list() -> list[dict]:
    """Font library for the style call and the parser: family, Chinese name, category, has a bold file."""
    from ..services.fonts import manifest
    seen: dict[str, dict] = {}
    for f in manifest():
        d = seen.setdefault(f["family"], {"family": f["family"], "name": f["display_name"], "category": f["category"], "bold": False})
        d["bold"] = d["bold"] or f["weight"] >= 700
    return list(seen.values())


def icon_names() -> list[str]:
    from ..services.icons import catalog
    return [i["name"] for i in catalog()]


# ================================================================================================== style (9.1)
# Not offered to the style call and replaced when the model picks it anyway: with embedding, WPS does not use it (9.1)
STYLE_EXCLUDED_FONTS = {"Smiley Sans Oblique"}


def style_fonts() -> list[dict]:
    """font_list() without STYLE_EXCLUDED_FONTS: the list the style call chooses from."""
    return [f for f in font_list() if f["family"] not in STYLE_EXCLUDED_FONTS]


def sanitize_style(raw: dict, default_palette: dict, fonts: list[dict] | None = None) -> tuple[dict, list[str]]:
    """Model style -> safe style. default_palette is PLAIN's. Returns (style, notes)."""
    notes: list[str] = []
    pal_in = raw.get("palette") or {}
    pal = {}
    for k, v in default_palette.items():
        c = pal_in.get(k)
        if isinstance(c, str) and HEX6.match(c.strip()):
            pal[k] = c.strip().upper()
        else:
            pal[k] = v
            notes.append(f"palette.{k} 不合法（{c!r}），用默认值")
    fams = {f["family"]: f for f in (fonts if fonts is not None else font_list())}
    fonts_in = raw.get("fonts") or {}
    out_fonts = {}
    for k in ("title", "body"):
        f = fonts_in.get(k)
        if f in STYLE_EXCLUDED_FONTS:
            notes.append(f"fonts.{k} 是 {f}（导出后在 WPS 里不生效），换成 Noto Sans SC")
            f = "Noto Sans SC"
        elif f not in fams:
            notes.append(f"fonts.{k} 不在字体库里（{f!r}），换成 Noto Sans SC")
            f = "Noto Sans SC"
        if k == "body" and fams.get(f, {}).get("category") in ("display", "brush"):
            notes.append(f"正文字体 {f} 是展示类或毛笔类，换成 Noto Sans SC")
            f = "Noto Sans SC"
        out_fonts[k] = f
    for k, ratio in (("text", 7.0), ("text_muted", 4.5)):
        if contrast(pal[k], pal["bg"]) < ratio:
            new = ensure_contrast(pal[k], pal["bg"], ratio)
            notes.append(f"{k} 和底色的对比度 {contrast(pal[k], pal['bg']):.1f} 不够，{pal[k]} → {new}")
            pal[k] = new
    card_in = raw.get("card") or {}
    fill = card_in.get("fill")
    card = None
    if isinstance(fill, str) and HEX6.match(fill.strip()):
        stroke = (card_in.get("stroke") or "").strip()
        try:
            radius = int(card_in.get("radius") or 0)
        except (TypeError, ValueError):
            radius = 0
        card = {"fill": fill.strip().upper(), "stroke": stroke.upper() if HEX6.match(stroke) else None, "radius": max(0, min(24, radius))}
    else:
        notes.append(f"card.fill 不合法（{fill!r}），卡片颜色由配色推出")
    cv = (raw.get("cover_bg") or "").strip()
    cover_bg = cv.upper() if HEX6.match(cv) else ""
    if cv and not cover_bg:
        notes.append(f"cover_bg 不合法（{cv!r}），不用单独的封面底色")
    brief = (raw.get("brief") or "").strip() or "默认风格"
    if len(brief) > BRIEF_MAX:
        notes.append(f"brief 有 {len(brief)} 字，截到 {BRIEF_MAX} 字")
        cut = brief[:BRIEF_MAX]
        stop = max(cut.rfind(c) for c in "，。；、,;")
        brief = cut[:stop] if stop >= BRIEF_MAX // 2 else cut
    return {"brief": brief, "palette": pal, "fonts": out_fonts, "card": card, "cover_bg": cover_bg}, notes


# ================================================================================================== parse (6.3)
def _css(node) -> dict:
    out = {}
    for part in (node.get("style") or "").split(";"):
        if ":" in part:
            k, v = part.split(":", 1)
            out[k.strip().lower()] = v.strip()
    return out


def _num(v) -> float | None:
    m = re.fullmatch(r"(-?\d+(?:\.\d+)?)\s*(px)?", (v or "").strip())
    return float(m.group(1)) if m else None


def parse_color(v) -> str | None | bool:
    """'#RRGGBB'; None for transparent / none; False when unreadable."""
    v = (v or "").strip().lower()
    if v in ("transparent", "none"):
        return None
    if v in NAMED:
        return NAMED[v]
    m = re.fullmatch(r"#([0-9a-f]{3}|[0-9a-f]{6})", v)
    if m:
        h = m.group(1)
        return ("#" + ("".join(c * 2 for c in h) if len(h) == 3 else h)).upper()
    m = re.fullmatch(r"rgb\(\s*(\d+)\s*,\s*(\d+)\s*,\s*(\d+)\s*\)", v)
    if m:
        return "#" + "".join(f"{min(255, int(g)):02X}" for g in m.groups())
    return False


def _font_name(v) -> str | None:
    return (v or "").split(",")[0].strip().strip("'\"") or None


def _weight_bold(v) -> bool | None:
    if v is None:
        return None
    v = v.strip().lower()
    return v in ("bold", "bolder") or (v.isdigit() and int(v) >= 600)


def _ws(s: str) -> str:
    return re.sub(r"[\s\u00a0]+", " ", s or "")


class _Parser:
    def __init__(self, spec: dict, body: dict, images: dict, fonts: list[dict] | None, icons: list[str] | None):
        self.spec, self.body, self.images = spec, body, images
        self.w, self.h = body["w"], body["h"]
        self.notes: list[str] = []
        self.problems: list[str] = []
        fl = fonts if fonts is not None else font_list()
        self.fams = {f["family"] for f in fl}
        self.bold_fams = set(spec.get("can_bold") or [f["family"] for f in fl if f["bold"]])
        self.icons = set(icons if icons is not None else icon_names())

    def note(self, s: str) -> None:
        if s not in self.notes:
            self.notes.append(s)

    def styles(self, kind: str, st: dict) -> None:
        bad = set(st) - ALLOWED[kind]
        if bad:
            self.note(f"{kind} 的样式 {sorted(bad)} 不支持，已忽略")

    def color_or(self, v, default, what: str):
        if v is None:
            return default
        c = parse_color(v)
        if c is False:
            self.note(f"{what}颜色认不出：{v}")
            return default
        return c if c else default

    # ---- text
    def para_style(self, st: dict, base: dict) -> dict:
        size = _num(st.get("font-size")) or base["size"]
        lh = base["line_height"]
        if "line-height" in st:
            raw = st["line-height"].strip()
            if re.fullmatch(r"\d+(\.\d+)?", raw):
                lh = float(raw)
            elif _num(raw) is not None:
                lh = _num(raw) / size
            else:
                self.note(f"line-height 认不出：{raw}")
        lh = round(max(LH_MIN, min(LH_MAX, lh)), 3)
        fam = _font_name(st.get("font-family")) or base["font"]
        if fam not in self.fams:
            self.note(f"字体 {fam} 不在字体库里，换成 {self.spec['body_font']}")
            fam = self.spec["body_font"]
        b = _weight_bold(st.get("font-weight"))
        out = {"size": size, "color": self.color_or(st.get("color"), base["color"], "文字"), "bold": base["bold"] if b is None else b,
               "font": fam, "line_height": lh}
        mt = st.get("margin-top")
        if mt is None and st.get("margin"):
            mt = st["margin"].split()[0]
        if mt is not None and _num(mt) is not None:
            out["space_before"] = max(0, min(60, _num(mt)))
        return out

    def text_box(self, node, st: dict) -> dict | None:
        base = {"size": 18, "color": self.spec["text"], "bold": False, "font": self.spec["body_font"], "line_height": 1.5}
        base = self.para_style({k: v for k, v in st.items() if k not in ("margin-top", "margin")}, base)
        base.pop("space_before", None)
        paras: list[dict] = []
        loose: list = [None]  # the paragraph collecting text that is directly in the box

        def new_para(pstyle: dict, bullet: bool) -> dict:
            p = {"style": pstyle, "bullet": bullet, "runs": []}
            paras.append(p)
            return p

        def add(p, text, bold, col):
            text = _ws(text)
            if not text:
                return
            if p["runs"] and p["runs"][-1]["bold"] == bold and p["runs"][-1]["color"] == col:
                p["runs"][-1]["text"] += text
            else:
                p["runs"].append({"text": text, "bold": bold, "color": col})

        def inline(p, n, bold, col, pstyle, bullet):
            """Inline children of n into paragraph p; <br> starts a new paragraph. Returns the current paragraph."""
            add(p, n.text, bold, col)
            for ch in n:
                tag = ch.tag if isinstance(ch.tag, str) else ""
                if tag == "br":
                    p = new_para(pstyle, bullet)
                    self.note("<br> 拆成了两段")
                elif tag in INLINE_KEEP or tag in INLINE_TEXT:
                    cs = _css(ch)
                    if tag == "span":
                        self.styles("span", cs)
                    elif cs:
                        self.note(f"<{tag}> 上的样式已忽略")
                    if tag in INLINE_TEXT:
                        self.note(f"<{tag}> 只保留文字")
                    b2 = bold or tag in ("b", "strong") or (tag == "span" and bool(_weight_bold(cs.get("font-weight"))))
                    c2 = col
                    if tag == "span" and "color" in cs:
                        c = parse_color(cs["color"])
                        if c is False:
                            self.note(f"片段颜色认不出：{cs['color']}")
                        elif c:
                            c2 = c
                    p = inline(p, ch, b2, c2, pstyle, bullet)
                elif tag in BLOCK:
                    self.note(f"段落里嵌套了 <{tag}>，当作同一段")
                    p = inline(p, ch, bold, col, pstyle, bullet)
                elif tag:
                    self.note(f"文本里的 <{tag}> 只保留文字")
                    p = inline(p, ch, bold, col, pstyle, bullet)
                add(p, ch.tail, bold, col)
            return p

        def loose_para():
            if loose[0] is None:
                loose[0] = new_para(dict(base), False)
                self.note("文本框里有不在 <p> 里的文字，当作一段")
            return loose[0]

        if _ws(node.text).strip():
            add(loose_para(), node.text, base["bold"], None)
        for ch in node:
            tag = ch.tag if isinstance(ch.tag, str) else ""
            if tag in BLOCK:
                if tag != "p":
                    self.note(f"文本框里的 <{tag}> 当作段落")
                loose[0] = None
                cs = _css(ch)
                self.styles("p", cs)
                ps = self.para_style(cs, base)
                bullet = ch.get("data-bullet") is not None or tag == "li"
                inline(new_para(ps, bullet), ch, ps["bold"], None, ps, bullet)
            elif tag:
                wrapper = lxml.html.Element("span")
                wrapper.append(copy.deepcopy(ch))
                wrapper[0].tail = None
                loose[0] = inline(loose_para(), wrapper, base["bold"], None, base, False)
            if _ws(ch.tail).strip():
                add(loose_para(), ch.tail, base["bold"], None)

        out = []
        for p in paras:
            runs = p["runs"]
            if runs:
                runs[0]["text"] = runs[0]["text"].lstrip()
                runs[-1]["text"] = runs[-1]["text"].rstrip()
            runs = [r for r in runs if r["text"]]
            if not runs:
                continue
            ps = p["style"]
            can_bold = ps["font"] in self.bold_fams
            if not can_bold and (ps["bold"] or any(r["bold"] for r in runs)):
                self.note(f"字体 {ps['font']} 没有粗体，去掉加粗")
            pb = bool(ps["bold"] and can_bold)
            para = {"text": "".join(r["text"] for r in runs), "bullet": p["bullet"], "size": ps["size"], "color": ps["color"],
                    "bold": pb, "font": ps["font"], "line_height": ps["line_height"]}
            if "space_before" in ps and out:
                para["space_before"] = ps["space_before"]
            rr: list[dict] = []
            for r in runs:
                rb = bool(r["bold"] and can_bold)
                d = {"text": r["text"]}
                if rb != pb:
                    d["bold"] = rb
                if r["color"] and r["color"] != ps["color"]:
                    d["color"] = r["color"]
                if rr and {k: v for k, v in rr[-1].items() if k != "text"} == {k: v for k, v in d.items() if k != "text"}:
                    rr[-1]["text"] += d["text"]
                else:
                    rr.append(d)
            if len(rr) > 1 or any(k != "text" for k in rr[0]):
                para["runs"] = rr
            out.append(para)
        if not out:
            return None
        f = out[0]
        valign = node.get("data-valign") if node.get("data-valign") in ("top", "middle", "bottom") else "top"
        align = st.get("text-align", "left").strip()
        if align not in ("left", "center", "right"):
            self.note(f"text-align 认不出：{align}")
            align = "left"
        return {"paragraphs": out, "font": f["font"], "size": f["size"], "color": f["color"], "bold": f["bold"],
                "align": align, "valign": valign, "line_height": f["line_height"]}

    # ---- geometry
    def clamp_box(self, x, y, w, h, what: str):
        over = max(0 - x, 0 - y, x + w - self.w, y + h - self.h, 0)
        if over > OUT_TOL:
            self.problems.append(f"{what}超出正文区域 {round(over)} 像素（{round(x)},{round(y)},{round(w)},{round(h)}）")
            return x, y, w, h
        if over > 0:
            self.note(f"{what}超出正文区域 {round(over)} 像素，已收回")
            w, h = min(w, self.w), min(h, self.h)
            x = min(max(0, x), self.w - w)
            y = min(max(0, y), self.h - h)
        return x, y, w, h

    def shape(self, st: dict) -> dict | None:
        bgv = st.get("background", st.get("background-color"))
        fill = None
        if bgv is not None:
            c = parse_color(bgv)
            if c is False:
                self.note(f"形状底色认不出：{bgv}，当作没有填充")
            else:
                fill = c
        stroke, sw = None, None
        b = (st.get("border") or "").strip().lower()
        if b and b not in ("none", "0", "0px"):
            m = re.fullmatch(r"(\d+(?:\.\d+)?)px\s+solid\s+(\S+)", b)
            c = parse_color(m.group(2)) if m else False
            if m and c:
                stroke, sw = c, max(0.5, min(8, float(m.group(1))))
            else:
                self.note(f"边框写法认不出：{b}")
        if not fill and not stroke:
            self.note("没有填充也没有边框的形状，已丢掉")
            return None
        rad = (st.get("border-radius") or "0").strip()
        out: dict = {"kind": "rect", "fill": fill}
        if rad == "50%":
            out["kind"] = "ellipse"
        elif rad.endswith("%"):
            try:
                out["_radius_pct"] = float(rad[:-1] or 0)
            except ValueError:
                self.note(f"border-radius 认不出：{rad}")
        elif _num(rad):
            out["radius"] = _num(rad)
        if stroke:
            out.update(stroke=stroke, stroke_width=sw)
        op = _num(st.get("opacity"))
        if op is not None and op < 1:
            out["opacity"] = max(0.0, op)
        return out

    def run(self, html: str) -> list[dict]:
        s = re.sub(r"^```[a-zA-Z]*\s*|\s*```\s*$", "", (html or "").strip())
        i, j = s.find("<div"), s.rfind("</div>")
        if i < 0 or j < 0:
            self.problems.append("没有根元素 <div class='page'>")
            return []
        try:
            root = lxml.html.fragment_fromstring(s[i:j + 6])
        except Exception as e:  # noqa: BLE001
            self.problems.append(f"HTML 解析失败：{e}")
            return []
        if root.tag != "div" or "page" not in (root.get("class") or "").split():
            self.problems.append("根元素不是 <div class='page'>")
            return []
        els: list[dict] = []
        for n, node in enumerate(root):
            if not isinstance(node.tag, str):
                continue
            kind = node.get("data-el")
            st = _css(node)
            label = f"第 {n + 1} 个元素"
            if kind not in ("shape", "text", "icon", "image", "line"):
                txt = _ws(node.text_content()).strip()[:20]
                self.problems.append(f"{label}类型不认识：<{node.tag} data-el={kind!r}>" + (f"，里面的文字“{txt}”会丢" if txt else ""))
                continue
            self.styles(kind, st)
            if kind != "text" and node.xpath(".//*[@data-el]"):
                self.problems.append(f"{label}（{kind}）里嵌套了元素")
            if kind == "line":
                x1, y1, x2, y2 = (_num(node.get(f"data-{k}")) for k in ("x1", "y1", "x2", "y2"))
                if None in (x1, y1, x2, y2):
                    self.problems.append(f"{label}（直线）缺少坐标")
                    continue
                if x1 == x2 and y1 == y2:
                    self.note("长度为 0 的直线，已丢掉")
                    continue
                over = max(0 - min(x1, x2), 0 - min(y1, y2), max(x1, x2) - self.w, max(y1, y2) - self.h, 0)
                if over > OUT_TOL:
                    self.problems.append(f"{label}（直线）超出正文区域 {round(over)} 像素")
                elif over > 0:
                    self.note("直线超出正文区域，已收回")
                    x1, x2 = (min(max(0, v), self.w) for v in (x1, x2))
                    y1, y2 = (min(max(0, v), self.h) for v in (y1, y2))
                sw = _num(st.get("border-width")) or 2
                els.append({"type": "shape", "x": x1, "y": y1, "w": x2 - x1, "h": y2 - y1,
                            "shape": {"kind": "line", "stroke": self.color_or(st.get("color"), self.spec["rule"], "直线") or self.spec["rule"],
                                      "stroke_width": max(1, min(8, sw)), **({"arrow": "end"} if node.get("data-arrow") == "end" else {})}})
                continue
            x, y, w, h = (_num(st.get(k)) for k in GEOM)
            if None in (x, y, w, h) or w <= 0 or h <= 0:
                self.problems.append(f"{label}（{kind}）缺少位置或大小")
                continue
            x, y, w, h = self.clamp_box(x, y, w, h, f"{label}（{kind}）")
            box = {"x": x, "y": y, "w": w, "h": h}
            if kind == "shape":
                sh = self.shape(st)
                if sh:
                    els.append({"type": "shape", **box, "shape": sh})
            elif kind == "icon":
                name = node.get("data-name")
                if name not in self.icons:
                    self.note(f"图标 {name} 不在列表里，已丢掉")
                    continue
                side = min(w, h)
                els.append({"type": "icon", "x": x + (w - side) / 2, "y": y + (h - side) / 2, "w": side, "h": side,
                            "icon": {"name": name, "color": self.color_or(st.get("color"), self.spec["text"], "图标") or self.spec["text"]}})
            elif kind == "image":
                aid = node.get("data-asset")
                info = self.images.get(aid)
                if not info:
                    self.problems.append(f"图片 {aid} 不在这一页给出的图片里")
                    continue
                fit = st.get("object-fit", "cover").strip()
                fit = fit if fit in ("cover", "contain") else "cover"
                iw, ih = info.get("width") or 0, info.get("height") or 0
                if fit == "cover" and iw and ih and w > 0 and h > 0:
                    crop = 1 - min((w / h) / (iw / ih), (iw / ih) / (w / h))
                    if crop > COVER_MAX_CROP:
                        fit = "contain"
                        self.note(f"图片 {aid} 按 cover 会裁掉 {round(crop * 100)}%，改成 contain")
                rad = _num(st.get("border-radius")) or 0
                els.append({"type": "image", **box, "image": {"src": info["url"], "fit": fit,
                                                              "radius": round(max(0, min(rad, min(w, h) / 2))), "asset_id": aid,
                                                              **({"source": info["source"]} if info.get("source") else {})}})
            else:
                t = self.text_box(node, st)
                if t is None:
                    self.note(f"{label}是空文本框，已丢掉")
                    continue
                els.append({"type": "text", **box, "text": t})
        ox, oy = self.body["x"], self.body["y"]
        for e in els:
            e["id"] = eid()
            e["role"] = "free"
            e["x"], e["y"] = round(e["x"] + ox), round(e["y"] + oy)
            e["w"], e["h"] = round(e["w"]), round(e["h"])
            s = e.get("shape")
            if s and s["kind"] == "rect":
                short = min(e["w"], e["h"])
                if "_radius_pct" in s:
                    s["radius"] = short * s.pop("_radius_pct") / 100
                if "radius" in s:
                    s["radius"] = round(max(0, min(s["radius"], short / 2)))
        return els


def parse(html: str, spec: dict, body: dict, images: dict, fonts: list[dict] | None = None,
          icons: list[str] | None = None) -> tuple[list[dict], list[str], list[str]]:
    """Page HTML -> (elements in canvas coordinates, notes, hard problems). spec needs text, rule, body_font, can_bold;
    images maps asset_id -> {url, width, height, source?}."""
    p = _Parser(spec, body, images, fonts, icons)
    els = p.run(html)
    return els, p.notes, p.problems


# ================================================================================================== to_html (6.4)
def _esc(s: str) -> str:
    return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def _g(v: float) -> str:
    return f"{v:g}"


def to_html(elements: list[dict], body: dict) -> str:
    """The free elements of a page back to page HTML (6.1), one element per line, every paragraph fully styled."""
    ox, oy = body["x"], body["y"]
    rows = [f"<div class='page' style='width:{body['w']}px;height:{body['h']}px'>"]
    for e in elements:
        if e.get("role") != "free":
            continue
        x, y, w, h = e["x"] - ox, e["y"] - oy, e["w"], e["h"]
        g = f"left:{_g(x)}px;top:{_g(y)}px;width:{_g(w)}px;height:{_g(h)}px"
        if e["type"] == "shape" and e["shape"]["kind"] == "line":
            s = e["shape"]
            arrow = " data-arrow='end'" if s.get("arrow") == "end" else ""
            rows.append(f"<div data-el='line' data-x1='{_g(x)}' data-y1='{_g(y)}' data-x2='{_g(x + w)}' data-y2='{_g(y + h)}'{arrow} "
                        f"style='color:{s['stroke']};border-width:{_g(s.get('stroke_width', 2))}px'></div>")
        elif e["type"] == "shape":
            s = e["shape"]
            st = g + (f";background:{s['fill']}" if s.get("fill") else "")
            if s.get("stroke"):
                st += f";border:{_g(s.get('stroke_width', 1))}px solid {s['stroke']}"
            st += ";border-radius:50%" if s["kind"] == "ellipse" else (f";border-radius:{_g(s['radius'])}px" if s.get("radius") else "")
            if s.get("opacity") is not None:
                st += f";opacity:{_g(s['opacity'])}"
            rows.append(f"<div data-el='shape' style='{st}'></div>")
        elif e["type"] == "icon":
            rows.append(f"<div data-el='icon' data-name='{e['icon']['name']}' style='{g};color:{e['icon']['color']}'></div>")
        elif e["type"] == "image":
            im = e["image"]
            rows.append(f"<img data-el='image' data-asset='{im.get('asset_id', '')}' style='{g};object-fit:{im.get('fit', 'cover')};"
                        f"border-radius:{_g(im.get('radius', 0))}px'>")
        elif e["type"] == "text":
            t = e["text"]
            ps = []
            for i, p in enumerate(t["paragraphs"]):
                size, col, bold = p.get("size", t["size"]), p.get("color", t["color"]), p.get("bold", t.get("bold", False))
                st = (f"font-size:{_g(size)}px;color:{col};font-weight:{700 if bold else 400};font-family:{p.get('font', t['font'])};"
                      f"line-height:{_g(p.get('line_height', t['line_height']))}")
                if "space_before" in p and i:
                    st += f";margin-top:{_g(p['space_before'])}px"
                if p.get("runs"):
                    inner = ""
                    for r in p["runs"]:
                        rs = []
                        if "bold" in r:
                            rs.append(f"font-weight:{700 if r['bold'] else 400}")
                        if r.get("color"):
                            rs.append(f"color:{r['color']}")
                        inner += f"<span style='{';'.join(rs)}'>{_esc(r['text'])}</span>" if rs else _esc(r["text"])
                else:
                    inner = _esc(p["text"])
                ps.append(f"<p{' data-bullet' if p.get('bullet') else ''} style='{st}'>{inner}</p>")
            rows.append(f"<div data-el='text' data-valign='{t.get('valign', 'top')}' style='{g};text-align:{t.get('align', 'left')}'>"
                        + "".join(ps) + "</div>")
    rows.append("</div>")
    return "\n".join(rows)


# ================================================================================================== fit (7.1)
def _rect(e):
    x0, x1 = sorted((e["x"], e["x"] + e["w"]))
    y0, y1 = sorted((e["y"], e["y"] + e["h"]))
    return x0, y0, x1, y1


def _is_card(e, ellipse=True) -> bool:
    return (e["type"] == "shape" and e["shape"]["kind"] in (("rect", "ellipse") if ellipse else ("rect",))
            and e["w"] >= 120 and e["h"] >= 60)


def _room(e, els, bottom) -> float:
    ex0, ey0, ex1, ey1 = _rect(e)
    limit = bottom
    holders = [s for s in els if _is_card(s) and s["x"] - 2 <= ex0 and s["y"] - 2 <= ey0 and s["x"] + s["w"] + 2 >= ex1
               and s["y"] + s["h"] + 2 >= ey1]
    if holders:
        hs = min(holders, key=lambda s: s["w"] * s["h"])
        limit = min(limit, hs["y"] + hs["h"] - 12)
    for o in els:
        if o is e or o["type"] not in ("text", "icon", "image"):
            continue
        ox0, oy0, ox1, oy1 = _rect(o)
        if oy0 >= ey1 - 2 and ox0 < ex1 and ex0 < ox1:
            limit = min(limit, oy0 - 4)
    return limit - e["y"]


def _scale(els, f: float) -> None:
    for e in els:
        if e["type"] != "text":
            continue
        t = e["text"]
        for p in t["paragraphs"]:
            s = p.get("size", t["size"])
            p["size"] = min(s, max(MIN_TEXT, round(s * f)))
        t["size"] = t["paragraphs"][0]["size"]


def fit(els: list[dict], body: dict) -> tuple[list[dict], dict, list[str]]:
    """Grow text boxes that are too short, else shrink the whole page's text (0.95 / 0.9 / 0.85, not below 13 px).
    Returns (elements, stats, hard problems)."""
    bottom = body["y"] + body["h"]
    stats = {"grown": 0, "scale": 1.0}
    fails: list = []
    for f in (1.0, 0.95, 0.9, 0.85):
        cur = copy.deepcopy(els)
        if f < 1:
            _scale(cur, f)
        grown, fails = 0, []
        for e in cur:
            if e["type"] != "text":
                continue
            need = measure.text_height(e["text"], e["w"])[0]
            if need <= e["h"] + 0.5:
                continue
            room = _room(e, cur, bottom)
            if need <= room + 0.5:
                e["h"] = math.ceil(need)
                grown += 1
            else:
                fails.append((e, need, room))
        if not fails:
            stats.update(grown=grown, scale=f)
            return cur, stats, []
    probs = [f"文本框“{e['text']['paragraphs'][0]['text'][:12]}……”放不下：需要约 {round(need)} 像素高，"
             f"可用的只有 {max(0, round(room))} 像素。加高它所在的卡片、加宽文本框，或者减少它周围的留白。" for e, need, room in fails]
    stats.update(grown=grown, scale=0.85)
    return cur, stats, probs


# ================================================================================================== contrast (7.2)
def fix_contrast(els: list[dict], page_bg: str) -> int:
    """Text colours against the topmost opaque filled shape under the box centre (or the page). Returns the number of fixes."""
    n = 0
    for i, e in enumerate(els):
        if e["type"] != "text":
            continue
        cx, cy = e["x"] + e["w"] / 2, e["y"] + e["h"] / 2
        under = page_bg
        for s in els[:i]:
            if s["type"] == "shape" and s["shape"]["kind"] in ("rect", "ellipse") and s["shape"].get("fill") \
                    and (s["shape"].get("opacity") is None or s["shape"]["opacity"] >= 0.5):
                x0, y0, x1, y1 = _rect(s)
                if x0 <= cx <= x1 and y0 <= cy <= y1:
                    under = s["shape"]["fill"]
        t = e["text"]
        for p in t["paragraphs"]:
            ratio = 3.0 if p.get("size", t["size"]) >= 24 else 4.5
            col = p.get("color", t["color"])
            if contrast(col, under) < ratio:
                p["color"] = ensure_contrast(col, under, ratio)
                n += 1
            for r in p.get("runs") or []:
                if r.get("color") and contrast(r["color"], under) < ratio:
                    r["color"] = ensure_contrast(r["color"], under, ratio)
                    n += 1
        t["color"] = t["paragraphs"][0].get("color", t["color"])
    return n


# ================================================================================================== check (7.3)
def design_content(content: dict, kind: str) -> dict:
    """What the design call gets as content (9.2): the system places title / lead / takeaway / source on content pages."""
    drop = DROP_CONTENT if kind == "content" else DROP_FULL
    return {k: v for k, v in strip_toc(content).items() if k not in drop}


def _strings(c, skip=("layout", "icon", "image", "image_side", "asset_id")) -> list[str]:
    if isinstance(c, str):
        return [c] if c.strip() else []
    if isinstance(c, list):
        return [s for x in c for s in _strings(x, skip)]
    if isinstance(c, dict):
        return [s for k, v in c.items() if k not in skip for s in _strings(v, skip)]
    return []


def _nows(s: str) -> str:
    return re.sub(r"[\s\u00a0]+", "", s)


def _overlap(a, b) -> tuple[float, float]:
    ax0, ay0, ax1, ay1 = _rect(a)
    bx0, by0, bx1, by1 = _rect(b)
    return min(ax1, bx1) - max(ax0, bx0), min(ay1, by1) - max(ay0, by0)


def _first(e, n=10) -> str:
    return e["text"]["paragraphs"][0]["text"][:n]


def check(els: list[dict], body: dict, kind: str, dcontent: dict, images: list[dict], pre_hard: list[str],
          page_bg: str | None = None) -> tuple[list[str], list[str]]:
    """(hard problems, minor problems) of a converted and fixed page. images: the page's images (with caption);
    page_bg: the page's background colour (full-page designs must not paint another one over it)."""
    hard, soft = list(pre_hard), []
    if kind == "full" and page_bg:  # round 9: a big block of another lightness turns the page into a second style
        from .color import luminance
        dark = luminance(page_bg) < 0.18
        for e in els:
            if e["type"] == "shape" and e["shape"].get("fill") and e["shape"].get("kind") in ("rect", "ellipse") \
                    and (e["shape"].get("opacity") is None or e["shape"]["opacity"] >= 0.5) \
                    and e["w"] * e["h"] >= FULL_COVER_MAX * body["w"] * body["h"] and (luminance(e["shape"]["fill"]) < 0.18) != dark:
                hard.append(f"有一个形状（{e['shape']['fill']}）盖住了画布的 {round(100 * e['w'] * e['h'] / (body['w'] * body['h']))}%，"
                            "把页面变成了另一种底色。底色已经由系统铺好，不要用大色块盖住整页；装饰色块不超过画布的一半。")
                break
    if not els and not pre_hard:
        hard.append("页面上没有任何元素")
    if len(els) > 60:
        hard.append(f"元素有 {len(els)} 个，超过 60 个")
    texts = [e for e in els if e["type"] == "text"]
    for i, a in enumerate(texts):
        for b in texts[i + 1:]:
            ox, oy = _overlap(a, b)
            if ox > 4 and oy > 4:
                hard.append(f"文本框“{_first(a)}”和“{_first(b)}”重叠了。")
        for b in els:
            if b["type"] in ("icon", "image"):
                ox, oy = _overlap(a, b)
                if ox > 4 and oy > 4:
                    hard.append(f"文本框“{_first(a)}”压住了{'图标' if b['type'] == 'icon' else '图片'}。")
        area = a["w"] * a["h"]
        for s in els:
            if _is_card(s, ellipse=False) and s["shape"].get("fill"):
                ox, oy = _overlap(a, s)
                if ox > 0 and oy > 0 and 0.2 <= ox * oy / max(1, area) <= 0.98:
                    hard.append(f"文本框“{_first(a)}”横跨了卡片的边界，要么完整放在卡片里，要么完全放在外面。")
                    break
        small = [p.get("size", a["text"]["size"]) for p in a["text"]["paragraphs"] if p.get("size", a["text"]["size"]) < MIN_TEXT]
        if small:
            hard.append(f"文本框“{_first(a)}”的字号 {min(small):g} 小于 {MIN_TEXT} 像素。")
    used = {e["image"].get("asset_id") for e in els if e["type"] == "image"}
    for im in images:  # round 7 (16.4): a page that was given a picture must show it
        if im.get("asset_id") and im["asset_id"] not in used:
            hard.append(f"这一页给了图片 {im['asset_id']}，设计结果里没有用到它。用 data-el='image' data-asset='{im['asset_id']}' 把它放进页面。")
    for e in els:  # round 8: pictures too small to read (official tables, charts)
        if e["type"] == "image" and e["w"] * e["h"] < IMAGE_MIN_AREA * body["w"] * body["h"]:
            soft.append(f"图片只占正文区域的 {round(100 * e['w'] * e['h'] / (body['w'] * body['h']))}%，太小看不清。把图放大到不小于 30%；"
                        "图表、对比表、截图这类带文字的图上下排、占满宽度。")
    page = _nows("".join(p["text"] for e in texts for p in e["text"]["paragraphs"]))
    need = _strings(dcontent) + [i["caption"] for i in images if i.get("caption")]
    for s in need:
        if _nows(s) and _nows(s) not in page:
            hard.append(f"缺少内容：“{s[:30]}”（必须原样放上去）")
    if els:
        if kind == "content":
            bottom = max(_rect(e)[3] for e in els) - body["y"]
            if bottom < 0.75 * body["h"]:
                soft.append(f"最下面的元素只到高度的 {round(100 * bottom / body['h'])}%，下方空着。把卡片加高或重新分配位置，让版面撑满。")
        else:
            x0, y0, x1, y1 = body["x"], body["y"], body["x"] + body["w"], body["y"] + body["h"]
            near = [e for e in texts if min(e["x"] - x0, e["y"] - y0, x1 - e["x"] - e["w"], y1 - e["y"] - e["h"]) < 40]
            if near:
                soft.append(f"有 {len(near)} 个文本框离画布边缘不到 40 像素（例如“{_first(near[0])}”）。")
    rest = page
    for s in sorted({_nows(s) for s in need}, key=len, reverse=True):
        rest = rest.replace(s, "", 1) if s else rest
    if len(rest) > 20:
        soft.append(f"页面上多出了内容里没有的文字（{len(rest)} 个字，例如“{rest[:20]}”）。不要增加文字。")
    return hard, soft


def process(html: str, frame: dict, content: dict, images: list[dict], image_info: dict,
            fonts: list[dict] | None = None, icons: list[str] | None = None) -> dict:
    """parse -> fit -> contrast -> check for one design attempt (7.4 decides which attempt to use).
    frame: free_frame()'s result; content: the page's SlideContent; images: the page's images (asset_id, caption...);
    image_info: asset_id -> {url, width, height, source?}."""
    body = frame["body"]
    els, notes, probs = parse(html, frame["spec"], body, image_info, fonts, icons)
    els, stats, fit_probs = fit(els, body)
    stats["contrast"] = fix_contrast(els, frame["background"]["color"])
    hard, soft = check(els, body, frame["kind"], design_content(content, frame["kind"]), images, probs + fit_probs,
                       frame["background"]["color"])
    return {"elements": els, "notes": notes, "stats": stats, "hard": hard, "soft": soft}
