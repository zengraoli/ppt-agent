"""Phase 0 experiment library for HTML free design (task doc v0.3.1 sections 6-9).

Everything here is experimental: Phase 2 moves the pure parts (parse / fit / check / to_html) into backend/app/layout/free.py,
Phase 3 the model calls into backend/app/services/free_design.py. Import after setting DATA_DIR (see probe.py).
"""
import copy
import json
import math
import re
import time

import lxml.html

from app.layout import measure
from app.layout.color import blend, contrast, ensure_contrast, luminance
from app.layout.engine import PAGE_KIND, CONTENT_LAYOUTS, decor_elements, make_ctx
from app.layout.layouts.base import H, W, eid, image_caption, page_frame
from app.services.fonts import font_files, manifest
from app.services.icons import catalog
from app.services.templates import PLAIN

FULL_LAYOUTS = ("cover", "toc", "section", "end", "statement")
ICONS = [i["name"] for i in catalog()]

# ======================================================================================================== style call
STYLE_PROMPT = """你是演示文稿的视觉设计师。根据一份 PPT 的大纲，为整份 PPT 定一套风格：配色、标题字体、正文字体、卡片样式。

输入是 JSON：title（标题）、audience（听众）、goal（目标）、storyline（主线）、style_brief（用户或 agent 写的一句风格说明，可能为空）、fonts（可用字体：family、中文名、类别、有没有粗体）。

要求：
- style_brief 有内容时按它来（例如要求深色就用深色底）；为空时按主题和听众定，不要总是白底蓝色。
- palette 六个颜色都写成 #RRGGBB：bg 页面底色，primary 主色，secondary 辅助色，accent 点缀色，text 正文颜色，text_muted 次要文字颜色。
  配色要协调，主色和点缀色在底色上要清楚；text 和 bg 的对比度至少 7:1，text_muted 和 bg 至少 4.5:1。
- fonts.title 可以用有特点的字体（类别 display / brush / kai / serif / sans 都可以），fonts.body 只能用 sans（黑体）、serif（宋体）、kai（楷体）这几类。family 必须从 fonts 里原样抄写。
- card 是正文里卡片的样式：fill 卡片底色（在 bg 上要能看出来，但不要太跳，卡片上的文字用 text 颜色也要清楚），stroke 边框颜色（不要边框就写空字符串），radius 圆角 0–24。
- brief 用一句中文描述这套风格（底色深浅、主色、气质），例如“深蓝底配青色点缀，线条感，科技报告的气质”。
"""

_C = {"type": "string"}
STYLE_SCHEMA = {
    "type": "object", "additionalProperties": False, "required": ["brief", "palette", "fonts", "card"],
    "properties": {
        "brief": _C,
        "palette": {"type": "object", "additionalProperties": False, "required": ["bg", "primary", "secondary", "accent", "text", "text_muted"],
                    "properties": {k: _C for k in ("bg", "primary", "secondary", "accent", "text", "text_muted")}},
        "fonts": {"type": "object", "additionalProperties": False, "required": ["title", "body"], "properties": {"title": _C, "body": _C}},
        "card": {"type": "object", "additionalProperties": False, "required": ["fill", "stroke", "radius"],
                 "properties": {"fill": _C, "stroke": _C, "radius": {"type": "integer"}}},
    },
}


def font_list() -> list[dict]:
    seen: dict[str, dict] = {}
    for f in manifest():
        d = seen.setdefault(f["family"], {"family": f["family"], "name": f["display_name"], "category": f["category"], "bold": False})
        d["bold"] = d["bold"] or f["weight"] >= 700
    return list(seen.values())


def style_input(outline: dict) -> dict:
    return {"title": outline.get("title", ""), "audience": outline.get("audience", ""), "goal": outline.get("goal", ""),
            "storyline": outline.get("storyline", ""), "style_brief": outline.get("style_brief", ""), "fonts": font_list()}


HEX6 = re.compile(r"^#[0-9A-Fa-f]{6}$")


def sanitize_style(raw: dict) -> tuple[dict, list[str]]:
    """Model style -> safe style (task doc 9.1). Returns (style, notes)."""
    notes: list[str] = []
    pal_in = raw.get("palette") or {}
    pal = {}
    for k, v in PLAIN["palette"].items():
        c = pal_in.get(k)
        if isinstance(c, str) and HEX6.match(c.strip()):
            pal[k] = c.strip().upper()
        else:
            pal[k] = v
            notes.append(f"palette.{k} 不合法（{c!r}），用默认值")
    fams = {f["family"]: f for f in font_list()}
    fonts_in = raw.get("fonts") or {}
    fonts = {}
    for k in ("title", "body"):
        f = fonts_in.get(k)
        if f not in fams:
            notes.append(f"fonts.{k} 不在字体库里（{f!r}），换成 Noto Sans SC")
            f = "Noto Sans SC"
        if k == "body" and fams.get(f, {}).get("category") in ("display", "brush"):
            notes.append(f"正文字体 {f} 是展示类，换成 Noto Sans SC")
            f = "Noto Sans SC"
        fonts[k] = f
    for k, ratio in (("text", 7.0), ("text_muted", 4.5)):
        if contrast(pal[k], pal["bg"]) < ratio:
            new = ensure_contrast(pal[k], pal["bg"], ratio)
            notes.append(f"{k} 和底色对比度 {contrast(pal[k], pal['bg']):.1f} 不够，{pal[k]} → {new}")
            pal[k] = new
    card_in = raw.get("card") or {}
    fill = card_in.get("fill")
    card = None
    if isinstance(fill, str) and HEX6.match(fill.strip()):
        stroke = (card_in.get("stroke") or "").strip()
        card = {"fill": fill.strip().upper(), "stroke": stroke.upper() if HEX6.match(stroke) else None,
                "radius": max(0, min(24, int(card_in.get("radius") or 0)))}
    else:
        notes.append(f"card.fill 不合法（{fill!r}），卡片颜色由配色推出")
    return {"brief": (raw.get("brief") or "").strip() or "默认风格", "palette": pal, "fonts": fonts, "card": card}, notes


def call_style(outline: dict, effort: str = "low") -> dict:
    from app.services.openai_client import get_client, text_model
    t0 = time.time()
    r = get_client().with_options(timeout=90, max_retries=1).responses.create(
        model=text_model(), instructions=STYLE_PROMPT, store=False, reasoning={"effort": effort},
        input=[{"role": "user", "content": [{"type": "input_text", "text": json.dumps(style_input(outline), ensure_ascii=False)}]}],
        text={"format": {"type": "json_schema", "name": "deck_style", "schema": STYLE_SCHEMA, "strict": True}})
    raw = json.loads(r.output_text)
    style, notes = sanitize_style(raw)
    return {"raw": raw, "style": style, "notes": notes, "seconds": round(time.time() - t0, 1),
            "input_tokens": r.usage.input_tokens, "output_tokens": r.usage.output_tokens}


def style_template(style: dict) -> dict:
    """PLAIN copy dressed in the deck style (task doc 8.1, deck_template for html decks)."""
    t = copy.deepcopy(PLAIN)
    pal = style["palette"]
    t["palette"] = dict(pal)
    for bg in t["backgrounds"].values():
        bg["color"] = pal["bg"]
        bg["is_dark"] = luminance(pal["bg"]) < 0.18
    for d in t["decor"]["content"]:
        d["shape"]["fill"] = pal["primary"]
    t.pop("components", None)
    if style.get("card"):
        c = style["card"]
        t["components"] = {"card": {"fill": c["fill"], "radius": c["radius"],
                                    **({"stroke": c["stroke"], "stroke_width": 1.5} if c.get("stroke") else {})}}
    return t


def style_theme(style: dict) -> dict:
    return {"palette": dict(style["palette"]), "fonts": dict(style["fonts"])}


# ======================================================================================================== frame
def free_frame(content: dict, template: dict, theme: dict, images: dict, section_index: int, page_index: int) -> dict | None:
    lay = content.get("layout", "bullets")
    if lay == "big_image":
        return None
    full = lay in FULL_LAYOUTS
    kind = PAGE_KIND.get(lay, "content")
    ctx = make_ctx(template, theme, kind, images, section_index, None if full else page_index)
    if full:
        body = {"x": 0, "y": 0, "w": W, "h": H}
        frame = []
    else:
        b = page_frame(ctx, content)
        x0, y0 = math.ceil(b.x), math.ceil(b.y)
        body = {"x": x0, "y": y0, "w": math.floor(b.x + b.w) - x0, "h": math.floor(b.y + b.h) - y0}
        if body["w"] < 480 or body["h"] < 220:
            return None
        frame = decor_elements(template, kind) + ctx.elements
    can_bold = [f["family"] for f in font_list() if f["bold"]]
    spec = {
        "dark": ctx.dark, "bg": ctx.bg, "text": ctx.text, "muted": ctx.muted, "accents": ctx.accents,
        "card_fill": ctx.card, "card_stroke": ctx.card_stroke, "band_fill": ctx.band, "band_text": ctx.band_text,
        "callout_fill": ctx.callout, "rule": ctx.rule, "card_radius": ctx.card_radius,
        "title_font": ctx.title_font, "body_font": ctx.body_font, "can_bold": can_bold,
    }
    return {"kind": "full" if full else "content", "background": {"image": None, "color": template["backgrounds"]["content"]["color"]},
            "frame": frame, "body": body, "spec": spec}


DROP_CONTENT = ("title", "lead", "takeaway", "source", "notes", "design", "image", "caption")
DROP_FULL = ("notes", "design", "image", "caption")


def design_content(content: dict, kind: str) -> dict:
    drop = DROP_CONTENT if kind == "content" else DROP_FULL
    return {k: v for k, v in content.items() if k not in drop}


def page_images(content: dict, images: dict, template: dict, theme: dict) -> list[dict]:
    aid = (content.get("image") or {}).get("asset_id")
    if not aid or aid not in images:
        return []
    ctx = make_ctx(template, theme, "content", images, 1, None)
    info = images[aid]
    out = {"asset_id": aid, "width": info["width"], "height": info["height"]}
    cap = image_caption(ctx, content)
    if cap:
        out["caption"] = cap
    return [out]


def brief(frame: dict, content: dict, style_brief: str, imgs: list[dict]) -> dict:
    s, b = frame["spec"], frame["body"]
    out = {
        "kind": frame["kind"], "canvas": {"width": b["w"], "height": b["h"]}, "dark": s["dark"], "style": style_brief,
        "colors": {"background": s["bg"], "text": s["text"], "muted": s["muted"], "accents": s["accents"],
                   "card_fill": s["card_fill"], "card_stroke": s["card_stroke"], "band_fill": s["band_fill"], "band_text": s["band_text"],
                   "callout_fill": s["callout_fill"], "rule": s["rule"]},
        "card_radius": s["card_radius"],
        "fonts": {"title": s["title_font"], "body": s["body_font"], "can_bold": s["can_bold"]},
        "icons": ICONS, "images": imgs, "content": design_content(content, frame["kind"]),
    }
    if content.get("design"):
        out["design"] = content["design"][:80]
    return out


# ======================================================================================================== prompts
COMMON = """## 写法
- 只输出一个根元素：<div class='page' style='width:Wpx;height:Hpx'> … </div>，W、H 是 canvas 的宽高。里面是一层平铺的元素，元素之间不嵌套。
- 每个元素在 style 里用 left / top / width / height（px，整数）定位，坐标相对画布左上角 (0,0)，必须完整落在画布内。后写的元素在上层。
- 属性值一律用单引号。只输出 HTML，不要解释，不要代码块标记。

## 元素（只有这 5 种）
1. 形状：<div data-el='shape' style='left:0px;top:0px;width:300px;height:200px;background:#RRGGBB;border:1px solid #RRGGBB;border-radius:12px;opacity:1'></div>
   圆形或椭圆写 border-radius:50%。细分隔线用高或宽 2px 的形状，或用直线。
2. 文本框：<div data-el='text' data-valign='top' style='left;top;width;height;text-align:left'> 一个或多个 <p> </div>
   - <p style='font-size:18px;color:#RRGGBB;font-weight:700;font-family:字体名;line-height:1.5;margin-top:8px'>文字</p>
   - 同一个 <p> 里字号相同。局部强调用 <b> 或 <span style='color:#RRGGBB'>，不要嵌套别的标签。
   - 要点列表每条一个 <p data-bullet>，圆点由系统加，不要自己写“•”或编号符号。
   - data-valign 可以是 top / middle / bottom；text-align 可以是 left / center / right。文本框本身没有底色，要底色就在下面放一个形状。
3. 图标：<div data-el='icon' data-name='图标名' style='left;top;width;height;color:#RRGGBB'></div>，图标名只能从 icons 里选，宽高相等。
4. 图片：<img data-el='image' data-asset='asset_id' style='left;top;width;height;object-fit:cover;border-radius:8px'>，只能用 images 里给出的图片。
5. 直线或箭头：<div data-el='line' data-x1='0' data-y1='0' data-x2='100' data-y2='0' data-arrow='end' style='color:#RRGGBB;border-width:2px'></div>
   不要箭头就去掉 data-arrow。

## 不能用
渐变、阴影、旋转、滤镜、SVG、table、ul、ol、br、h1–h6、外部图片、class（根元素除外）、CSS 变量、style 和 script 标签。

## 文字放得下
- 中文一个字的宽度约等于字号，英文字母和数字约为字号的 0.6 倍。一行的高度 = 字号 × line-height（正文 1.5，标题 1.2–1.3）。
- 先估算每段的行数（文字总宽度 ÷ 文本框宽度，向上取整），文本框高度不能小于各段行高之和加上段间距。拿不准就多留一行。
- 文字放在卡片上时，文本框比卡片四周各缩进 20–24px，文本框底边不能超出卡片。文本框之间不要重叠。

## 内容和颜色
- content 里的文字全部放上去，不增加、不改写、不删减（可以把一句里的关键词加粗或换成强调色）。layout 是原来建议的版式，只作参考；icon 是建议的图标名。
- 颜色只用 colors 里给出的颜色（可以再用白色和黑色）。文字颜色和它所在的底色要有足够对比。
- 只对 fonts.can_bold 里的字体加粗。标题、小标题用 fonts.title，正文用 fonts.body。
- 有 images 时：图片框的宽高比尽量接近图片本身（width ÷ height），caption 放在图片旁边，用 13–15px 的字。
- 有 design 时按它的意思排。
"""

CONTENT_PROMPT = """你是演示文稿的版面设计师。给你一页的内容和设计规格，你写出这一页“正文区域”的 HTML。
这一页的标题、页码、导语、底部结论条和来源由系统另外放，不要写，content 里也没有它们。

""" + COMMON + """
## 版面
- 字号：正文 16–20px；小标题 20–26px；标注 13–15px；大数字 40–96px。任何文字不小于 13px。一页不超过 3 种字号层级。
- 用大小不同的卡片区分主次，重要的内容给更大的面积；不要把所有内容排成等宽等高的一排，除非内容本来就是并列的。
- 版面要撑满正文区域：最下面的元素底边在高度的 88% 以下；同类元素左右、上下对齐；元素之间留 16–24px。
- 一页不超过 40 个元素。
"""

FULL_PROMPT = """你是演示文稿的视觉设计师。给你一页的内容和设计规格，你为这一页设计整个画布（1280×720）的 HTML，标题也由你放。
kind 是 full；content.layout 说明这是哪种页面：cover 封面、toc 目录、section 章节页、end 结束页、statement 一句结论页。

""" + COMMON + """
## 版面
- 画布的底色由系统铺好（colors.background），不用再铺满屏的底色形状。
- 文字离画布边缘不少于 56px；形状可以贴边或出血（但必须在画布内）。
- 用大色块、线条、圆、细框这类形状做装饰，装饰不要压住文字，文字所在的地方底色要单一。
- 字号：封面标题 52–72px、副标题 22–28px；章节页标题 44–60px；结束页 44–64px；一句结论 40–56px；目录的条目 20–26px；其他说明文字不小于 16px。
- 目录要把每一章列出来（可以加序号）；章节页要有章节的序号（section_index）。
- 版面要有设计感：可以不对称，留白要有意图；一页不超过 30 个元素。
"""

COVER_NOTE = "这是封面。参考它的装饰手法和用色，保持同一种视觉风格；不要照抄它的版面。"
RETRY_HEAD = "上一版有这些问题。请修改后重新输出完整的 HTML，没有问题的部分保持不动："


# ======================================================================================================== parse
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
OUT_TOL = 6


def css(node) -> dict:
    out = {}
    for part in (node.get("style") or "").split(";"):
        if ":" in part:
            k, v = part.split(":", 1)
            out[k.strip().lower()] = v.strip()
    return out


def num(v) -> float | None:
    m = re.fullmatch(r"(-?\d+(?:\.\d+)?)\s*(px)?", (v or "").strip())
    return float(m.group(1)) if m else None


def parse_color(v) -> str | None | bool:
    """#RRGGBB, None for transparent/none, False when unreadable."""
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


def font_name(v) -> str | None:
    return (v or "").split(",")[0].strip().strip("'\"") or None


def weight_bold(v) -> bool | None:
    if v is None:
        return None
    v = v.strip().lower()
    return v in ("bold", "bolder") or (v.isdigit() and int(v) >= 600)


def clean_ws(s: str) -> str:
    return re.sub(r"[\s ]+", " ", s or "")


class Parser:
    def __init__(self, spec: dict, w: int, h: int, images: dict):
        self.spec, self.w, self.h, self.images = spec, w, h, images
        self.notes: list[str] = []
        self.problems: list[str] = []
        self.fams = {f["family"] for f in font_list()}
        self.bold_fams = set(spec["can_bold"])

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
        size = num(st.get("font-size")) or base["size"]
        lh = base["line_height"]
        if "line-height" in st:
            raw = st["line-height"].strip()
            if re.fullmatch(r"\d+(\.\d+)?", raw):
                lh = float(raw)
            elif num(raw) is not None:
                lh = num(raw) / size
            else:
                self.note(f"line-height 认不出：{raw}")
        lh = round(max(1.0, min(2.0, lh)), 3)
        fam = font_name(st.get("font-family")) or base["font"]
        if fam not in self.fams:
            self.note(f"字体 {fam} 不在字体库里，换成 {self.spec['body_font']}")
            fam = self.spec["body_font"]
        b = weight_bold(st.get("font-weight"))
        out = {"size": size, "color": self.color_or(st.get("color"), base["color"], "文字"), "bold": base["bold"] if b is None else b,
               "font": fam, "line_height": lh}
        mt = st.get("margin-top")
        if mt is None and st.get("margin"):
            mt = st["margin"].split()[0]
        if mt is not None and num(mt) is not None:
            out["space_before"] = max(0, min(60, num(mt)))
        return out

    def text_box(self, node, st: dict) -> dict | None:
        base = {"size": 18, "color": self.spec["text"], "bold": False, "font": self.spec["body_font"], "line_height": 1.5}
        base = {**self.para_style({k: v for k, v in st.items() if k != "margin-top"}, base)}
        base.pop("space_before", None)
        paras: list[dict] = []
        cur: dict | None = None  # loose paragraph collecting inline content directly in the box

        def new_para(pstyle: dict, bullet: bool) -> dict:
            p = {"style": pstyle, "bullet": bullet, "runs": []}
            paras.append(p)
            return p

        def add(p, text, bold, col):
            text = clean_ws(text)
            if not text:
                return
            r = {"text": text, "bold": bold, "color": col}
            if p["runs"] and p["runs"][-1]["bold"] == bold and p["runs"][-1]["color"] == col:
                p["runs"][-1]["text"] += text
            else:
                p["runs"].append(r)

        def inline(p, n, bold, col, pstyle, bullet):
            """Walk inline children of n into paragraph p; <br> starts a new paragraph. Returns the current paragraph."""
            add(p, n.text, bold, col)
            for ch in n:
                tag = ch.tag if isinstance(ch.tag, str) else ""
                if tag == "br":
                    p = new_para(pstyle, bullet)
                    self.note("<br> 拆成了两段")
                elif tag in ("b", "strong", "span", "i", "em", "u", "a", "font", "small", "sup", "sub"):
                    cs = css(ch)
                    if tag == "span":
                        self.styles("span", cs)
                    elif cs:
                        self.note(f"<{tag}> 上的样式已忽略")
                    if tag in ("i", "em", "u", "a", "font", "small", "sup", "sub"):
                        self.note(f"<{tag}> 只保留文字")
                    b2 = bold or tag in ("b", "strong") or bool(weight_bold(cs.get("font-weight")) if tag == "span" else False)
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

        if clean_ws(node.text).strip():
            cur = new_para(dict(base), False)
            add(cur, node.text, base["bold"], None)
            self.note("文本框里有不在 <p> 里的文字，当作一段")
        for ch in node:
            tag = ch.tag if isinstance(ch.tag, str) else ""
            if tag in BLOCK:
                if tag != "p":
                    self.note(f"文本框里的 <{tag}> 当作段落")
                cur = None
                cs = css(ch)
                self.styles("p", cs)
                ps = self.para_style(cs, base)
                bullet = ch.get("data-bullet") is not None or tag == "li"
                p = new_para(ps, bullet)
                inline(p, ch, ps["bold"], None, ps, bullet)
            elif tag:
                if cur is None:
                    cur = new_para(dict(base), False)
                    self.note("文本框里有不在 <p> 里的文字，当作一段")
                wrapper = lxml.html.Element("span")
                wrapper.append(copy.deepcopy(ch))
                wrapper[0].tail = None
                cur = inline(cur, wrapper, base["bold"], None, base, False)
            if clean_ws(ch.tail).strip():
                if cur is None:
                    cur = new_para(dict(base), False)
                    self.note("文本框里有不在 <p> 里的文字，当作一段")
                add(cur, ch.tail, base["bold"], None)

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
            pb = ps["bold"] and can_bold
            para = {"text": "".join(r["text"] for r in runs), "bullet": p["bullet"], "size": ps["size"], "color": ps["color"],
                    "bold": pb, "font": ps["font"], "line_height": ps["line_height"]}
            if "space_before" in ps and out:
                para["space_before"] = ps["space_before"]
            rr = []
            for r in runs:
                rb = r["bold"] and can_bold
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

    def run(self, html: str) -> list[dict]:
        s = re.sub(r"^```[a-zA-Z]*\s*|\s*```\s*$", "", (html or "").strip())
        i = s.find("<div")
        j = s.rfind("</div>")
        if i < 0 or j < 0:
            self.problems.append("没有根元素 <div class='page'>")
            return []
        s = s[i:j + 6]
        try:
            root = lxml.html.fragment_fromstring(s)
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
            st = css(node)
            label = f"第 {n + 1} 个元素"
            if kind not in ("shape", "text", "icon", "image", "line"):
                txt = clean_ws(node.text_content()).strip()[:20]
                self.problems.append(f"{label}类型不认识：<{node.tag} data-el={kind!r}>" + (f"，里面的文字“{txt}”会丢" if txt else ""))
                continue
            self.styles(kind, st)
            if kind != "text" and node.xpath(".//*[@data-el]"):
                self.problems.append(f"{label}（{kind}）里嵌套了元素")
            if kind == "line":
                x1, y1, x2, y2 = (num(node.get(f"data-{k}")) for k in ("x1", "y1", "x2", "y2"))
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
                sw = num(st.get("border-width")) or 2
                els.append({"type": "shape", "x": x1, "y": y1, "w": x2 - x1, "h": y2 - y1,
                            "shape": {"kind": "line", "stroke": self.color_or(st.get("color"), self.spec["rule"], "直线") or self.spec["rule"],
                                      "stroke_width": max(1, min(8, sw)), **({"arrow": "end"} if node.get("data-arrow") == "end" else {})}})
                continue
            x, y, w, h = (num(st.get(k)) for k in GEOM)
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
                if name not in ICONS:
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
                rad = num(st.get("border-radius")) or 0
                els.append({"type": "image", **box, "image": {"src": info["url"], "fit": fit if fit in ("cover", "contain") else "cover",
                                                              "radius": round(max(0, min(rad, min(w, h) / 2))), "asset_id": aid,
                                                              **({"source": info["source"]} if info.get("source") else {})}})
            else:
                t = self.text_box(node, st)
                if t is None:
                    self.note(f"{label}是空文本框，已丢掉")
                    continue
                els.append({"type": "text", **box, "text": t})
        for e in els:
            e["id"] = eid()
            e["role"] = "free"
            for k in ("x", "y", "w", "h"):
                e[k] = round(e[k])
        return els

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
            out["_radius_pct"] = float(rad[:-1] or 0)
        elif num(rad):
            out["radius"] = num(rad)
        if stroke:
            out.update(stroke=stroke, stroke_width=sw)
        op = num(st.get("opacity"))
        if op is not None and op < 1:
            out["opacity"] = max(0.0, op)
        return out


def parse(html: str, spec: dict, w: int, h: int, images: dict) -> tuple[list[dict], list[str], list[str]]:
    p = Parser(spec, w, h, images)
    els = p.run(html)
    for e in els:
        s = e.get("shape")
        if s and s["kind"] == "rect":
            short = min(e["w"], e["h"])
            if "_radius_pct" in s:
                s["radius"] = short * s.pop("_radius_pct") / 100
            if "radius" in s:
                s["radius"] = round(max(0, min(s["radius"], short / 2)))
    return els, p.notes, p.problems


# ======================================================================================================== to_html
def to_html(elements: list[dict], body: dict) -> str:
    ox, oy = body["x"], body["y"]
    rows = [f"<div class='page' style='width:{body['w']}px;height:{body['h']}px'>"]
    esc = lambda s: s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")  # noqa: E731
    for e in elements:
        if e.get("role") != "free":
            continue
        x, y, w, h = e["x"] - ox, e["y"] - oy, e["w"], e["h"]
        g = f"left:{x}px;top:{y}px;width:{w}px;height:{h}px"
        if e["type"] == "shape" and e["shape"]["kind"] == "line":
            s = e["shape"]
            arrow = " data-arrow='end'" if s.get("arrow") == "end" else ""
            rows.append(f"<div data-el='line' data-x1='{x}' data-y1='{y}' data-x2='{x + w}' data-y2='{y + h}'{arrow} "
                        f"style='color:{s['stroke']};border-width:{s.get('stroke_width', 2):g}px'></div>")
        elif e["type"] == "shape":
            s = e["shape"]
            st = g + (f";background:{s['fill']}" if s.get("fill") else "")
            if s.get("stroke"):
                st += f";border:{s.get('stroke_width', 1):g}px solid {s['stroke']}"
            st += ";border-radius:50%" if s["kind"] == "ellipse" else (f";border-radius:{s['radius']}px" if s.get("radius") else "")
            if s.get("opacity") is not None:
                st += f";opacity:{s['opacity']:g}"
            rows.append(f"<div data-el='shape' style='{st}'></div>")
        elif e["type"] == "icon":
            rows.append(f"<div data-el='icon' data-name='{e['icon']['name']}' style='{g};color:{e['icon']['color']}'></div>")
        elif e["type"] == "image":
            im = e["image"]
            rows.append(f"<img data-el='image' data-asset='{im.get('asset_id', '')}' style='{g};object-fit:{im.get('fit', 'cover')};"
                        f"border-radius:{im.get('radius', 0)}px'>")
        else:
            t = e["text"]
            ps = []
            for i, p in enumerate(t["paragraphs"]):
                size, col, bold = p.get("size", t["size"]), p.get("color", t["color"]), p.get("bold", t["bold"])
                st = (f"font-size:{size:g}px;color:{col};font-weight:{700 if bold else 400};font-family:{p.get('font', t['font'])};"
                      f"line-height:{p.get('line_height', t['line_height']):g}")
                if "space_before" in p and i:
                    st += f";margin-top:{p['space_before']:g}px"
                if p.get("runs"):
                    inner = ""
                    for r in p["runs"]:
                        rs = []
                        if "bold" in r:
                            rs.append(f"font-weight:{700 if r['bold'] else 400}")
                        if r.get("color"):
                            rs.append(f"color:{r['color']}")
                        inner += f"<span style='{';'.join(rs)}'>{esc(r['text'])}</span>" if rs else esc(r["text"])
                else:
                    inner = esc(p["text"])
                ps.append(f"<p{' data-bullet' if p.get('bullet') else ''} style='{st}'>{inner}</p>")
            rows.append(f"<div data-el='text' data-valign='{t.get('valign', 'top')}' style='{g};text-align:{t.get('align', 'left')}'>"
                        + "".join(ps) + "</div>")
    rows.append("</div>")
    return "\n".join(rows)


# ======================================================================================================== measure / fit
def box_height(t: dict, w: float) -> float:
    """Height of a (possibly rich) text box: per-paragraph size, line height, gap and indent (task doc 5.1)."""
    total = 0.0
    for i, p in enumerate(t["paragraphs"]):
        size = p.get("size", t["size"])
        lh = p.get("line_height", t["line_height"])
        fam = p.get("font", t["font"])
        bold = (p.get("bold", t["bold"]) or any(r.get("bold") for r in p.get("runs") or [])) and "bold" in font_files(fam)
        bw = w - (measure.BULLET_INDENT_EM * size if p.get("bullet") else 0)
        n = len(measure.wrap(p["text"], fam, bold, size, bw))
        if i:
            gap = p["space_before"] if "space_before" in p else (measure.BULLET_GAP_EM * size if p.get("bullet") else 0)
        else:
            gap = 0
        total += n * size * lh + gap
    return total


def rect_of(e):
    x0, x1 = sorted((e["x"], e["x"] + e["w"]))
    y0, y1 = sorted((e["y"], e["y"] + e["h"]))
    return x0, y0, x1, y1


def is_card(e, ellipse=True) -> bool:
    return (e["type"] == "shape" and e["shape"]["kind"] in (("rect", "ellipse") if ellipse else ("rect",))
            and e["w"] >= 120 and e["h"] >= 60)


def _room(e, els, body_h) -> float:
    ex0, ey0, ex1, ey1 = rect_of(e)
    limit = body_h
    holders = [s for s in els if is_card(s) and s["x"] - 2 <= ex0 and s["y"] - 2 <= ey0 and s["x"] + s["w"] + 2 >= ex1
               and s["y"] + s["h"] + 2 >= ey1]
    if holders:
        hs = min(holders, key=lambda s: s["w"] * s["h"])
        limit = min(limit, hs["y"] + hs["h"] - 12)
    for o in els:
        if o is e or o["type"] not in ("text", "icon", "image"):
            continue
        ox0, oy0, ox1, oy1 = rect_of(o)
        if oy0 >= ey1 - 2 and ox0 < ex1 and ex0 < ox1:
            limit = min(limit, oy0 - 4)
    return limit - e["y"]


def scale_sizes(els, f: float):
    for e in els:
        if e["type"] != "text":
            continue
        t = e["text"]
        for p in t["paragraphs"]:
            s = p.get("size", t["size"])
            p["size"] = min(s, max(13, round(s * f)))
        t["size"] = t["paragraphs"][0]["size"]


def fit(els: list[dict], body_h: int) -> tuple[list[dict], dict, list[str]]:
    """Task doc 7.1. Element coordinates are body-local here. Returns (elements, stats, hard problems)."""
    stats = {"grown": 0, "scale": 1.0}
    for f in (1.0, 0.95, 0.9, 0.85):
        cur = copy.deepcopy(els)
        if f < 1:
            scale_sizes(cur, f)
        grown, fails = 0, []
        for e in cur:
            if e["type"] != "text":
                continue
            need = box_height(e["text"], e["w"])
            if need <= e["h"] + 0.5:
                continue
            room = _room(e, cur, body_h)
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


def fix_contrast(els: list[dict], page_bg: str) -> int:
    n = 0
    for i, e in enumerate(els):
        if e["type"] != "text":
            continue
        cx, cy = e["x"] + e["w"] / 2, e["y"] + e["h"] / 2
        under = page_bg
        for s in els[:i]:
            if s["type"] == "shape" and s["shape"]["kind"] in ("rect", "ellipse") and s["shape"].get("fill") \
                    and (s["shape"].get("opacity") is None or s["shape"]["opacity"] >= 0.5):
                x0, y0, x1, y1 = rect_of(s)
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


# ======================================================================================================== check
def strings_of(c, skip=("layout", "icon", "image", "image_side", "asset_id")) -> list[str]:
    if isinstance(c, str):
        return [c] if c.strip() else []
    if isinstance(c, list):
        return [s for x in c for s in strings_of(x, skip)]
    if isinstance(c, dict):
        return [s for k, v in c.items() if k not in skip for s in strings_of(v, skip)]
    return []


def nows(s: str) -> str:
    return re.sub(r"[\s ]+", "", s)


def overlap(a, b) -> tuple[float, float]:
    ax0, ay0, ax1, ay1 = rect_of(a)
    bx0, by0, bx1, by1 = rect_of(b)
    return min(ax1, bx1) - max(ax0, bx0), min(ay1, by1) - max(ay0, by0)


def check(els: list[dict], body: dict, kind: str, dcontent: dict, imgs: list[dict], pre_hard: list[str]) -> tuple[list[str], list[str]]:
    hard, soft = list(pre_hard), []
    if not els and not pre_hard:
        hard.append("页面上没有任何元素")
    if len(els) > 60:
        hard.append(f"元素有 {len(els)} 个，超过 60 个")
    texts = [e for e in els if e["type"] == "text"]
    for i, a in enumerate(texts):
        for b in texts[i + 1:]:
            ox, oy = overlap(a, b)
            if ox > 4 and oy > 4:
                hard.append(f"文本框“{a['text']['paragraphs'][0]['text'][:10]}”和“{b['text']['paragraphs'][0]['text'][:10]}”重叠了。")
        for b in els:
            if b["type"] in ("icon", "image"):
                ox, oy = overlap(a, b)
                if ox > 4 and oy > 4:
                    hard.append(f"文本框“{a['text']['paragraphs'][0]['text'][:10]}”压住了{'图标' if b['type'] == 'icon' else '图片'}。")
        area = a["w"] * a["h"]
        for s in els:
            if is_card(s, ellipse=False) and s["shape"].get("fill"):
                ox, oy = overlap(a, s)
                if ox > 0 and oy > 0 and 0.2 <= ox * oy / max(1, area) <= 0.98:
                    hard.append(f"文本框“{a['text']['paragraphs'][0]['text'][:10]}”横跨了卡片的边界，要么完整放在卡片里，要么完全放在外面。")
                    break
        small = [p.get("size", a["text"]["size"]) for p in a["text"]["paragraphs"] if p.get("size", a["text"]["size"]) < 13]
        if small:
            hard.append(f"文本框“{a['text']['paragraphs'][0]['text'][:10]}”的字号 {min(small):g} 小于 13 像素。")
    page = nows("".join(p["text"] for e in texts for p in e["text"]["paragraphs"]))
    need = strings_of(dcontent) + [i["caption"] for i in imgs if i.get("caption")]
    missing = [s for s in need if nows(s) and nows(s) not in page]
    for s in missing:
        hard.append(f"缺少内容：“{s[:30]}”（必须原样放上去）")
    if els:
        if kind == "content":
            bottom = max(rect_of(e)[3] for e in els)
            if bottom < 0.75 * body["h"]:
                soft.append(f"最下面的元素只到高度的 {round(100 * bottom / body['h'])}%，下方空着。把卡片加高或重新分配位置，让版面撑满。")
        else:
            near = [e for e in texts if min(e["x"], e["y"], W - e["x"] - e["w"], H - e["y"] - e["h"]) < 40]
            if near:
                soft.append(f"有 {len(near)} 个文本框离画布边缘不到 40 像素（例如“{near[0]['text']['paragraphs'][0]['text'][:10]}”）。")
    rest = page
    for s in sorted({nows(s) for s in need}, key=len, reverse=True):
        rest = rest.replace(s, "", 1) if s else rest
    if len(rest) > 20:
        soft.append(f"页面上多出了内容里没有的文字（{len(rest)} 个字，例如“{rest[:20]}”）。不要增加文字。")
    return hard, soft


# ======================================================================================================== one page
def process(html: str, frame: dict, dcontent: dict, imgs: list[dict], images: dict) -> dict:
    b = frame["body"]
    els, notes, probs = parse(html, frame["spec"], b["w"], b["h"], images)
    els, stats, fit_probs = fit(els, b["h"])
    page_bg = frame["background"]["color"]
    # contrast is judged in body-local coordinates; shapes in the system frame don't matter here (they are outside the body)
    stats["contrast"] = fix_contrast(els, page_bg)
    hard, soft = check(els, b, frame["kind"], dcontent, imgs, probs + fit_probs)
    return {"elements": els, "notes": notes, "stats": stats, "hard": hard, "soft": soft}


def call_design(prompt: str, payload: str, effort: str, timeout: float = 90) -> dict:
    from app.services.openai_client import get_client, text_model
    t0 = time.time()
    r = get_client().with_options(timeout=timeout, max_retries=1).responses.create(
        model=text_model(), instructions=prompt, store=False, reasoning={"effort": effort}, input=payload)
    u = r.usage
    return {"html": r.output_text, "seconds": round(time.time() - t0, 1), "input_tokens": u.input_tokens,
            "output_tokens": u.output_tokens, "reasoning_tokens": getattr(u.output_tokens_details, "reasoning_tokens", 0)}


def design_page(frame: dict, content: dict, style_brief: str, images: dict, template: dict, theme: dict,
                effort: str = "low", cover_html: str | None = None, caller=call_design) -> dict:
    """Task doc 7.4: at most two design calls; returns the attempts and the decision (v1 / v2 / fallback)."""
    imgs = page_images(content, images, template, theme)
    b = brief(frame, content, style_brief, imgs)
    prompt = CONTENT_PROMPT if frame["kind"] == "content" else FULL_PROMPT
    payload = json.dumps(b, ensure_ascii=False)
    if cover_html:
        payload += "\n\n" + COVER_NOTE + "\n" + cover_html
    attempts = []

    def attempt(text: str) -> dict:
        try:
            r = caller(prompt, text, effort)
        except Exception as e:  # noqa: BLE001
            return {"error": f"{type(e).__name__}: {e}"[:300], "hard": [f"调用失败：{type(e).__name__}"], "soft": [], "seconds": 0}
        r.update(process(r["html"], frame, b["content"], imgs, images))
        return r

    a1 = attempt(payload)
    attempts.append(a1)
    use = None
    if not a1["hard"] and not a1["soft"]:
        use = 0
    else:
        issues = a1["hard"] + a1["soft"]
        retry = payload + "\n\n" + RETRY_HEAD + "\n" + "\n".join(f"{i}. {s}" for i, s in enumerate(issues, 1))
        if a1.get("html"):
            retry += "\n\n上一版的 HTML：\n" + a1["html"]
        a2 = attempt(retry)
        attempts.append(a2)
        if not a2["hard"]:
            use = 1
        elif not a1["hard"]:
            use = 0
    return {"brief": b, "attempts": attempts, "use": use}


def compose(frame: dict, body_els: list[dict]) -> list[dict]:
    ox, oy = frame["body"]["x"], frame["body"]["y"]
    out = [copy.deepcopy(e) for e in frame["frame"]]
    for e in body_els:
        e = copy.deepcopy(e)
        e["x"] += ox
        e["y"] += oy
        out.append(e)
    return out


def is_content(lay: str) -> bool:
    return lay in CONTENT_LAYOUTS


def blend_hex(a, b, t):
    return blend(a, b, t)
