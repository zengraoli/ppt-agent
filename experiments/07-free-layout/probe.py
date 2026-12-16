"""v0.3.1 probe: can the text model write the body of one content page as constrained HTML that converts to our
deck elements? Measures compliance, size, time and predicted overflow, and renders previews next to the engine layout.

    python probe.py gen [low|medium]   # model calls (text model only), writes out/pages-<effort>.json
    python probe.py shot [low|medium]  # renders out/<effort>-<n>-engine.png / -free.png with Playwright

Run from backend/. Read-only on data/ (decks are read with mode=ro); writes only to out/.
"""
import concurrent.futures as cf
import functools
import http.server
import json
import re
import sqlite3
import sys
import threading
import time
from pathlib import Path

import lxml.html

ROOT = Path(__file__).resolve().parents[2]
HERE = Path(__file__).resolve().parent
OUT = HERE / "out"
sys.path.insert(0, str(ROOT / "backend"))
from app.layout import measure  # noqa: E402
from app.layout.engine import bg_kind, decor_elements, make_ctx  # noqa: E402
from app.layout.layouts.base import page_frame  # noqa: E402
from app.services.fonts import families, font_files, manifest  # noqa: E402
from app.services.icons import catalog  # noqa: E402
from app.services.templates import bg_url, load_template  # noqa: E402

PAGES = [("877e25cc4ead40ed", 2), ("877e25cc4ead40ed", 3), ("877e25cc4ead40ed", 6), ("b82861f001044634", 4)]  # (deck, page)
FRAME_KEYS = ("title", "lead", "takeaway", "source")
ICONS = [i["name"] for i in catalog()]

PROMPT = """你是演示文稿的版面设计师。给你一页的内容和设计规格，你写出这一页“正文区域”的 HTML。
标题、页码、导语、底部结论条和模板装饰由系统另外放，不要写。

## 画布
- 正文区域的宽高在 canvas 里，左上角是 (0,0)。所有元素都必须完整落在这个范围内。
- 只输出一个根元素：<div class='page' style='width:Wpx;height:Hpx'> … </div>。里面是一层平铺的元素，元素之间不嵌套。
- 每个元素在 style 里用 left / top / width / height（px，整数）定位。后写的元素在上层。
- 属性值一律用单引号。只输出 HTML，不要解释，不要代码块标记。

## 元素（只有这 5 种）
1. 形状：<div data-el='shape' style='left:0px;top:0px;width:300px;height:200px;background:#RRGGBB;border:1px solid #RRGGBB;border-radius:12px;opacity:1'></div>
   圆形写 border-radius:50%。分隔线用高或宽 2px 的形状。
2. 文本框：<div data-el='text' data-valign='top' style='left;top;width;height;text-align:left'> 一个或多个 <p> </div>
   - <p style='font-size:18px;color:#RRGGBB;font-weight:700;font-family:字体名;line-height:1.5;margin-top:8px'>文字</p>
   - 同一个 <p> 里字号相同。局部强调用 <b> 或 <span style='color:#RRGGBB'>，不要嵌套别的标签。
   - 要点列表每条一个 <p data-bullet>，圆点由系统加，不要自己写“•”或编号符号。
   - data-valign 可以是 top / middle / bottom；text-align 可以是 left / center / right。
3. 图标：<div data-el='icon' data-name='图标名' style='left;top;width;height;color:#RRGGBB'></div>，图标名只能从 icons 里选。
4. 图片：<img data-el='image' data-asset='asset_id' style='left;top;width;height;object-fit:cover;border-radius:8px'>，只能用 images 里给出的图片。
5. 直线或箭头：<div data-el='line' data-x1='0' data-y1='0' data-x2='100' data-y2='0' data-arrow='end' style='color:#RRGGBB;border-width:2px'></div>
   不要箭头就去掉 data-arrow。

## 不能用
渐变、阴影、旋转、滤镜、SVG、table、ul、ol、br、h1–h6、外部图片、class（根元素除外）、CSS 变量、style 和 script 标签。

## 字号和文本框高度
- 正文 16–20px；小标题 20–26px；标注 13–15px；大数字 40–96px。任何文字不小于 13px。
- 小标题用 fonts.title 并加粗，正文用 fonts.body。
- 中文一个字的宽度约等于字号，英文字母和数字约为字号的 0.6 倍。一行的高度 = 字号 × line-height（正文 1.5，小标题 1.3）。
- 先估算每段的行数（文字总宽度 ÷ 文本框宽度，向上取整），文本框高度不能小于各段行高之和加上段间距。拿不准就多留一行。
- 文字放在卡片上时，文本框比卡片四周各缩进 20–24px，文本框底边不能超出卡片。

## 设计要求
- content 里的文字全部放上去，不增加、不改写、不删减（可以把一句里的关键词加粗或换成强调色）。content.layout 是原来建议的版式，只作参考。
- 用大小不同的卡片区分主次，重要的内容给更大的面积；不要把所有内容排成等宽等高的一排，除非内容本来就是并列的。
- 版面要撑满正文区域：最下面的元素底边在高度的 88% 以下；同类元素左右、上下对齐；元素之间留 16–24px。
- 颜色只用 colors 里给出的颜色（可以再用白色和黑色）。文字颜色和它所在的底色要有足够对比。
- 一页不超过 3 种字号层级，不超过 40 个元素。
"""


def load(deck_id: str) -> dict:
    con = sqlite3.connect(f"file:{(ROOT / 'data/app.db').as_posix()}?mode=ro", uri=True)
    row = con.execute("select deck_json from deck_versions where deck_id=? order by seq desc limit 1", (deck_id,)).fetchone()
    con.close()
    return json.loads(row[0])


def frame(deck: dict, idx: int):
    c = deck["slides"][idx]["content"]
    t = load_template(deck["template_id"])
    ctx = make_ctx(t, deck["theme"], "content", {}, 1, idx + 1)
    body = page_frame(ctx, {k: c[k] for k in FRAME_KEYS if c.get(k)})
    return t, ctx, body


def brief(ctx, body, c: dict) -> dict:
    return {
        "canvas": {"width": round(body.w), "height": round(body.h)},
        "colors": {"background": ctx.bg, "text": ctx.text, "muted": ctx.muted, "accents": ctx.accents, "card_fill": ctx.card,
                   "card_stroke": ctx.card_stroke, "band_fill": ctx.band, "band_text": ctx.band_text,
                   "callout_fill": ctx.callout, "rule": ctx.rule},
        "card_radius": ctx.card_radius,
        "fonts": {"title": ctx.title_font, "body": ctx.body_font},
        "icons": ICONS, "images": [],
        "content": {k: v for k, v in c.items() if k not in (*FRAME_KEYS, "notes")},
    }


# ---------- conversion: constrained HTML -> elements ----------
HEX = re.compile(r"^#([0-9a-fA-F]{3}|[0-9a-fA-F]{6})$")
GEOM = ("left", "top", "width", "height")
ALLOWED = {
    "shape": {*GEOM, "background", "background-color", "border", "border-radius", "opacity"},
    "text": {*GEOM, "text-align", "font-size", "color", "font-weight", "font-family", "line-height"},
    "icon": {*GEOM, "color"}, "image": {*GEOM, "object-fit", "border-radius"}, "line": {"color", "border-width"},
    "p": {"font-size", "color", "font-weight", "font-family", "line-height", "margin-top", "margin"},
    "span": {"color", "font-weight"},
}


def style(node) -> dict:
    out = {}
    for part in (node.get("style") or "").split(";"):
        if ":" in part:
            k, v = part.split(":", 1)
            out[k.strip().lower()] = v.strip()
    return out


def px(v) -> float | None:
    m = re.fullmatch(r"(-?\d+(?:\.\d+)?)(px)?", (v or "").strip())
    return float(m.group(1)) if m else None


def color(v) -> str | None:
    v = (v or "").strip()
    if not HEX.match(v):
        return None
    return ("#" + "".join(ch * 2 for ch in v[1:]) if len(v) == 4 else v).upper()


def font_name(v) -> str | None:
    return (v or "").split(",")[0].strip().strip("'\"") or None


def bold_of(st: dict) -> bool | None:
    w = st.get("font-weight")
    if w is None:
        return None
    return w in ("bold", "bolder") or (w.isdigit() and int(w) >= 600)


def runs_of(p, problems: list) -> list[dict]:
    out: list[dict] = []

    def add(text, bold, col):
        text = re.sub(r"\s+", " ", text or "")
        if not text:
            return
        r = {"text": text, **({"bold": True} if bold else {}), **({"color": col} if col else {})}
        if out and {k: v for k, v in out[-1].items() if k != "text"} == {k: v for k, v in r.items() if k != "text"}:
            out[-1]["text"] += text
        else:
            out.append(r)

    def walk(node, bold, col):
        add(node.text, bold, col)
        for ch in node:
            st = style(ch)
            if ch.tag not in ("b", "strong", "span"):
                problems.append(f"文本里有不支持的标签 <{ch.tag}>")
            bad = set(st) - ALLOWED["span"]
            if bad:
                problems.append(f"span 用了不支持的样式 {sorted(bad)}")
            b = bold or ch.tag in ("b", "strong") or bool(bold_of(st))
            walk(ch, b, color(st.get("color")) or col)
            add(ch.tail, bold, col)

    walk(p, False, None)
    if out:
        out[0]["text"] = out[0]["text"].lstrip()
        out[-1]["text"] = out[-1]["text"].rstrip()
    return [r for r in out if r["text"]]


def text_element(node, st: dict, n: int, ctx, problems: list) -> dict | None:
    fams = families()
    base = {"size": px(st.get("font-size")) or 18, "color": color(st.get("color")) or ctx.text, "bold": bool(bold_of(st)),
            "font": font_name(st.get("font-family")) or ctx.body_font, "line_height": float(st.get("line-height") or 1.5)}
    paras = []
    for p in node:
        if p.tag != "p":
            problems.append(f"文本框里有不是 <p> 的子元素 <{p.tag}>")
        ps = style(p)
        bad = set(ps) - ALLOWED["p"]
        if bad:
            problems.append(f"p 用了不支持的样式 {sorted(bad)}")
        runs = runs_of(p, problems)
        fam = font_name(ps.get("font-family")) or base["font"]
        if fam not in fams:
            problems.append(f"字体不在字体库里：{fam}")
            fam = ctx.body_font
        size = px(ps.get("font-size")) or base["size"]
        if size < 13:
            problems.append(f"字号小于 13px：{size}")
        lh = ps.get("line-height")
        para = {"text": "".join(r["text"] for r in runs), "bullet": p.get("data-bullet") is not None, "size": size,
                "color": color(ps.get("color")) or base["color"], "bold": base["bold"] if bold_of(ps) is None else bold_of(ps),
                "font": fam, "line_height": float(lh) if lh and re.fullmatch(r"[\d.]+", lh) else base["line_height"]}
        if px(ps.get("margin-top")):
            para["space_before"] = px(ps.get("margin-top"))
        if len(runs) > 1 or any(k != "text" for r in runs for k in r):
            para["runs"] = runs
        if para["text"]:
            paras.append(para)
    if (node.text or "").strip():
        problems.append("文本框里有不在 <p> 里的文字")
    if not paras:
        problems.append(f"第 {n + 1} 个元素是空文本框")
        return None
    first = paras[0]
    return {"paragraphs": paras, "font": first["font"], "size": first["size"], "color": first["color"], "bold": first["bold"],
            "align": st.get("text-align", "left"), "valign": node.get("data-valign") or "top", "line_height": first["line_height"]}


def shape_style(st: dict, problems: list) -> dict:
    bgc = st.get("background") or st.get("background-color")
    fill = color(bgc)
    if bgc and fill is None and bgc not in ("transparent", "none"):
        problems.append(f"形状的底色不是 #RRGGBB：{bgc}")
    rad = st.get("border-radius", "0")
    shape = {"kind": "ellipse" if rad == "50%" else "rect", "fill": fill}
    if shape["kind"] == "rect" and px(rad):
        shape["radius"] = px(rad)
    m = re.fullmatch(r"(\d+(?:\.\d+)?)px\s+solid\s+(#[0-9a-fA-F]{3,6})", st.get("border", ""))
    if m:
        shape.update(stroke=color(m.group(2)), stroke_width=float(m.group(1)))
    elif st.get("border") not in (None, "none", "0"):
        problems.append(f"边框写法不认识：{st.get('border')}")
    if st.get("opacity") not in (None, "1"):
        shape["opacity"] = float(st["opacity"])
    return shape


def convert(html: str, ctx, body) -> tuple[list[dict], list[str]]:
    problems: list[str] = []
    html = re.sub(r"^```[a-z]*\s*|\s*```$", "", html.strip())
    try:
        root = lxml.html.fragment_fromstring(html)
    except Exception as e:  # noqa: BLE001
        return [], [f"HTML 解析失败：{e}"]
    if root.tag != "div" or "page" not in (root.get("class") or ""):
        problems.append("根元素不是 <div class='page'>")
    els: list[dict] = []
    for n, node in enumerate(root):
        kind = node.get("data-el")
        st = style(node)
        if kind not in ALLOWED:
            problems.append(f"第 {n + 1} 个元素类型不认识：<{node.tag} data-el={kind!r}>")
            continue
        bad = set(st) - ALLOWED[kind]
        if bad:
            problems.append(f"{kind} 用了不支持的样式 {sorted(bad)}")
        if node.xpath(".//*[@data-el]"):
            problems.append(f"第 {n + 1} 个元素里嵌套了元素")
        if kind == "line":
            x1, y1, x2, y2 = (px(node.get(f"data-{k}")) for k in ("x1", "y1", "x2", "y2"))
            if None in (x1, y1, x2, y2):
                problems.append("line 缺少坐标")
                continue
            els.append({"type": "shape", "x": x1, "y": y1, "w": x2 - x1, "h": y2 - y1,
                        "shape": {"kind": "line", "stroke": color(st.get("color")) or ctx.rule, "stroke_width": px(st.get("border-width")) or 2,
                                  **({"arrow": "end"} if node.get("data-arrow") == "end" else {})}})
            continue
        x, y, w, h = (px(st.get(k)) for k in GEOM)
        if None in (x, y, w, h):
            problems.append(f"第 {n + 1} 个元素（{kind}）缺少 left/top/width/height")
            continue
        if x < -1 or y < -1 or x + w > body.w + 1 or y + h > body.h + 1:
            problems.append(f"第 {n + 1} 个元素（{kind}）超出正文区域：{x},{y},{w},{h}")
        box = {"x": x, "y": y, "w": w, "h": h}
        if kind == "shape":
            els.append({"type": "shape", **box, "shape": shape_style(st, problems)})
        elif kind == "icon":
            name = node.get("data-name")
            if name not in ICONS:
                problems.append(f"图标名不在列表里：{name}")
                continue
            els.append({"type": "icon", **box, "icon": {"name": name, "color": color(st.get("color")) or ctx.text}})
        elif kind == "image":
            problems.append("用了图片，但这一页没有给图片")
        else:
            t = text_element(node, st, n, ctx, problems)
            if t:
                els.append({"type": "text", **box, "text": t})
    for i, e in enumerate(els):
        e["id"] = f"f{i}"
    return els, problems


def need_height(el: dict) -> float:
    total = 0.0
    for i, p in enumerate(el["text"]["paragraphs"]):
        bold = (p["bold"] or any(r.get("bold") for r in p.get("runs") or [])) and "bold" in font_files(p["font"])
        w = el["w"] - (measure.BULLET_INDENT_EM * p["size"] if p["bullet"] else 0)
        n = len(measure.wrap(p["text"], p["font"], bold, p["size"], w))
        gap = p["space_before"] if "space_before" in p else (measure.BULLET_GAP_EM * p["size"] if i and p["bullet"] else 0)
        total += n * p["size"] * p["line_height"] + gap
    return total


def check(els: list[dict], body) -> dict:
    """Predicted fit of every text box: ok / grow (needs more height, and there is room above the next obstacle) / overflow."""
    shapes = [e for e in els if e["type"] == "shape" and e["shape"]["kind"] != "line" and e["w"] > 40 and e["h"] > 40]
    out = {"text_boxes": 0, "ok": 0, "grow": 0, "overflow": [], "sizes": set()}
    for e in els:
        if e["type"] != "text":
            continue
        out["text_boxes"] += 1
        need = need_height(e)
        out["sizes"] |= {p["size"] for p in e["text"]["paragraphs"]}
        if need <= e["h"] + 2:
            out["ok"] += 1
            continue
        cx = e["x"] + e["w"] / 2
        holders = [s for s in shapes if s["x"] <= cx <= s["x"] + s["w"] and s["y"] <= e["y"] + 1 and s["y"] + s["h"] >= e["y"] + e["h"] - 1]
        limit = body.h
        if holders:
            holder = min(holders, key=lambda s: s["w"] * s["h"])
            limit = holder["y"] + holder["h"] - 12
        below = [o["y"] for o in els if o is not e and o["type"] in ("text", "icon", "image") and o["y"] >= e["y"] + e["h"] - 1
                 and o["x"] < e["x"] + e["w"] and e["x"] < o["x"] + o["w"]]
        if below:
            limit = min(limit, min(below) - 4)
        if e["y"] + need <= limit + 1:
            out["grow"] += 1
        else:
            out["overflow"].append({"text": e["text"]["paragraphs"][0]["text"][:16], "need": round(need), "h": e["h"], "room": round(limit - e["y"])})
    out["sizes"] = sorted(out["sizes"])
    bottoms = [e["y"] + max(e["h"], 0) for e in els]
    out["fill"] = round(max(bottoms) / body.h, 2) if bottoms else 0
    out["rich_paragraphs"] = sum(1 for e in els if e["type"] == "text" for p in e["text"]["paragraphs"] if p.get("runs"))
    out["multi_style_boxes"] = sum(1 for e in els if e["type"] == "text"
                                   and len({(p["size"], p["bold"], p["color"]) for p in e["text"]["paragraphs"]}) > 1)
    return out


def text_of(c) -> str:
    if isinstance(c, str):
        return c
    if isinstance(c, list):
        return "".join(text_of(x) for x in c)
    if isinstance(c, dict):
        return "".join(text_of(v) for k, v in c.items() if k not in ("layout", "icon", "image"))
    return ""


def design(effort: str, deck: dict, idx: int) -> dict:
    from app.services.openai_client import get_client, text_model
    c = deck["slides"][idx]["content"]
    t, ctx, body = frame(deck, idx)
    b = brief(ctx, body, c)
    t0 = time.time()
    r = get_client().responses.create(model=text_model(), instructions=PROMPT, store=False, reasoning={"effort": effort},
                                      input=json.dumps(b, ensure_ascii=False))
    secs = time.time() - t0
    html = r.output_text
    els, problems = convert(html, ctx, body)
    want = re.sub(r"\s+", "", text_of(b["content"]))
    got = re.sub(r"\s+", "", "".join(p["text"] for e in els if e["type"] == "text" for p in e["text"]["paragraphs"]))
    u = r.usage
    kind_of = lambda e: e["shape"]["kind"] if e["type"] == "shape" else e["type"]  # noqa: E731
    return {"deck": deck["id"], "page": idx + 1, "layout": c.get("layout"), "title": c.get("title"), "seconds": round(secs, 1),
            "html_chars": len(html), "input_tokens": u.input_tokens, "output_tokens": u.output_tokens,
            "reasoning_tokens": getattr(u.output_tokens_details, "reasoning_tokens", 0), "elements": len(els),
            "kinds": {k: sum(1 for e in els if kind_of(e) == k) for k in ("rect", "ellipse", "line", "text", "icon")},
            "problems": problems, "check": check(els, body), "content_chars": len(want), "placed_chars": len(got),
            "body": {"x": body.x, "y": body.y, "w": body.w, "h": body.h}, "html": html, "free": els}


def gen(effort: str) -> None:
    OUT.mkdir(exist_ok=True)
    decks = {d: load(d) for d in {d for d, _ in PAGES}}
    t0 = time.time()
    with cf.ThreadPoolExecutor(4) as ex:
        res = list(ex.map(lambda p: design(effort, decks[p[0]], p[1] - 1), PAGES))
    wall = time.time() - t0
    (OUT / f"pages-{effort}.json").write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
    for r in res:
        k = r["check"]
        print(f"p{r['page']} {r['layout']:9s} {r['seconds']:5.1f}s html={r['html_chars']:5d} in_tok={r['input_tokens']} out_tok={r['output_tokens']:5d} "
              f"(reason {r['reasoning_tokens']}) els={r['elements']:2d} {r['kinds']} text ok/grow/over={k['ok']}/{k['grow']}/{len(k['overflow'])} "
              f"fill={k['fill']} sizes={k['sizes']} rich={k['rich_paragraphs']} multi={k['multi_style_boxes']} "
              f"chars {r['placed_chars']}/{r['content_chars']}")
        for p in r["problems"]:
            print("     problem:", p)
        for o in k["overflow"]:
            print("     overflow:", o)
    print(f"wall {wall:.1f}s for {len(res)} pages in parallel; sum {sum(r['seconds'] for r in res):.1f}s")


# ---------- preview ----------
CSS = """body{margin:0;background:#888}
.slide{position:relative;width:1280px;height:720px;overflow:hidden;background-size:100% 100%}
.el{position:absolute;box-sizing:border-box}
.txt{display:flex;flex-direction:column;white-space:pre-wrap;overflow-wrap:anywhere;line-break:strict;-webkit-font-smoothing:antialiased}
.txt p{margin:0}.txt p.b{position:relative;padding-left:1.1em}
.txt p.b::before{content:'\\2022';position:absolute;left:0;font-family:Arial}"""


def esc(s: str) -> str:
    return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def src_url(u: str) -> str:
    m = re.match(r"/assets/templates/([^/]+)/(.+)", u or "")
    if m and not (ROOT / "assets/templates" / m.group(1)).exists():
        return f"/data/templates/{m.group(1)}/{m.group(2)}"
    return u


def text_html(el: dict, box: str) -> str:
    t = el["text"]
    jc = {"top": "flex-start", "middle": "center", "bottom": "flex-end"}[t.get("valign", "top")]
    st = (f"{box}font-family:'{t['font']}';font-size:{t['size']}px;line-height:{t['line_height']};color:{t['color']};"
          f"font-weight:{700 if t.get('bold') else 400};text-align:{t['align']};justify-content:{jc}")
    ps = []
    for i, p in enumerate(t["paragraphs"]):
        s = ""
        if "size" in p:
            s += (f"font-size:{p['size']}px;line-height:{p['line_height']};color:{p['color']};font-weight:{700 if p['bold'] else 400};"
                  f"font-family:'{p['font']}';")
        gap = f"{p['space_before']}px" if "space_before" in p else ("0.5em" if i and p.get("bullet") else "")
        s += f"margin-top:{gap}" if gap else ""
        if p.get("runs"):
            inner = "".join(f"<span style=\"{'font-weight:700;' if r.get('bold') else ''}{'color:' + r['color'] if r.get('color') else ''}\">"
                            f"{esc(r['text'])}</span>" for r in p["runs"])
        else:
            inner = esc(p["text"])
        ps.append(f"<p class=\"{'b' if p.get('bullet') else ''}\" style=\"{s}\">{inner}</p>")
    return f"<div class='el txt' style=\"{st}\"><div>{''.join(ps)}</div></div>"


def el_html(el: dict, ox: float = 0, oy: float = 0) -> str:
    x, y, w, h = el["x"] + ox, el["y"] + oy, el["w"], el["h"]
    box = f"left:{x}px;top:{y}px;width:{w}px;height:{h}px;"
    if el["type"] == "text":
        return text_html(el, box)
    if el["type"] == "icon":
        u = f"/assets/icons/{el['icon']['name']}.png"
        return (f"<div class='el' style=\"{box}background:{el['icon']['color']};-webkit-mask:url('{u}') center/contain no-repeat;"
                f"mask:url('{u}') center/contain no-repeat\"></div>")
    if el["type"] == "image":
        return f"<div class='el' style=\"{box}background:url('{src_url(el['image']['src'])}') center/cover\"></div>"
    s = el["shape"]
    if s["kind"] == "line":
        sw, col = s.get("stroke_width") or 1, s.get("stroke") or "#000"
        ln = (w * w + h * h) ** 0.5 or 1
        ux, uy = w / ln, h / ln
        head = max(6, sw * 3) if s.get("arrow") == "end" else 0
        bx, by = w - ux * head, h - uy * head
        tri = (f"<polygon fill='{col}' points='{w},{h} {bx - uy * head / 2},{by + ux * head / 2} {bx + uy * head / 2},{by - ux * head / 2}'/>"
               if head else "")
        return (f"<svg class='el' style='left:{x}px;top:{y}px;overflow:visible' width='1' height='1'>"
                f"<line x1='0' y1='0' x2='{bx if head else w}' y2='{by if head else h}' stroke='{col}' stroke-width='{sw}'/>{tri}</svg>")
    st = box + f"background:{s.get('fill') or 'transparent'};opacity:{s.get('opacity', 1)};"
    st += f"border-radius:{'50%' if s['kind'] == 'ellipse' else str(s.get('radius') or 0) + 'px'};"
    if s.get("stroke"):
        st += f"border:{s.get('stroke_width') or 1}px solid {s['stroke']};"
    return f"<div class='el' style='{st}'></div>"


def page_html(bg: dict, groups: list) -> str:
    fonts = "".join(f"@font-face{{font-family:'{f['family']}';src:url('/assets/fonts/{f['woff2']}') format('woff2');"
                    f"font-weight:{f['weight']};font-display:block}}" for f in manifest())
    st = f"background-color:{bg.get('color') or '#fff'};" + (f"background-image:url('{src_url(bg['image'])}')" if bg.get("image") else "")
    body = "".join(el_html(e, ox, oy) for els, ox, oy in groups for e in els)
    return (f"<!doctype html><html><head><meta charset='utf-8'><style>{fonts}{CSS}</style></head><body>"
            f"<div class='slide' style=\"{st}\">{body}</div></body></html>")


def shot(effort: str) -> None:
    from playwright.sync_api import sync_playwright
    res = json.loads((OUT / f"pages-{effort}.json").read_text(encoding="utf-8"))
    handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(ROOT))
    handler.log_message = lambda *a: None
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{srv.server_address[1]}/experiments/07-free-layout/out/"
    with sync_playwright() as pw:
        br = pw.chromium.launch()
        pg = br.new_page(viewport={"width": 1280, "height": 720})
        for n, r in enumerate(res, 1):
            deck = load(r["deck"])
            slide = deck["slides"][r["page"] - 1]
            t, ctx, body = frame(deck, r["page"] - 1)
            bk = bg_kind(t, "content")
            bg = {"image": bg_url(t, bk), "color": t["backgrounds"][bk].get("color") or deck["theme"]["palette"]["bg"]}
            for name, back, groups in (("engine", slide["background"], [(slide["elements"], 0, 0)]),
                                       ("free", bg, [(decor_elements(t, "content"), 0, 0), (ctx.elements, 0, 0), (r["free"], body.x, body.y)])):
                f = OUT / f"{effort}-{n}-{name}.html"
                f.write_text(page_html(back, groups), encoding="utf-8")
                pg.goto(base + f.name)
                pg.evaluate("document.fonts.ready")
                pg.wait_for_timeout(300)
                pg.screenshot(path=str(OUT / f"{effort}-{n}-{name}.png"))
        br.close()
    print("screenshots in", OUT)


if __name__ == "__main__":
    {"gen": gen, "shot": shot}[sys.argv[1]](sys.argv[2] if len(sys.argv) > 2 else "low")
