"""Phase 0 / P0.1: template check experiment (task doc 5.1, 5.2). No product code is changed: the text_area behaviour of
the engine (5.3) is patched in at runtime here.

Run from the repo root:
    python experiments/10-template-check/tplcheck_exp.py [--no-model]
Data lives in experiments/10-template-check/out/data (git-ignored); the user's template is copied there read-only.
"""
import argparse
import io
import json
import os
import shutil
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
OUT = HERE / "out"
DATA = OUT / "data"
os.environ["DATA_DIR"] = str(DATA)
os.environ["PPT_AGENT_NO_COM"] = "1"
sys.path.insert(0, str(ROOT / "backend"))

import numpy as np  # noqa: E402
from PIL import Image, ImageDraw, ImageFont  # noqa: E402

from app.layout import engine  # noqa: E402
from app.layout.color import contrast, hex_rgb, luminance, rgb_hex  # noqa: E402
from app.layout.layouts import cover as L_cover, end as L_end, section as L_section  # noqa: E402
from app.layout.layouts import measure_helpers  # noqa: E402
from app.layout.layouts.base import H, W  # noqa: E402
from app.layout.measure import paragraphs_height, width, wrap  # noqa: E402
from app.layout.samples import SAMPLES  # noqa: E402
from app.services.template_gen import GRID_H, GRID_W, busy_map  # noqa: E402
from app.services.templates import load_template, template_dir  # noqa: E402

USER_TID = "858e84b6e77c4175"
KINDS = ("cover", "toc", "section", "end")
BUSY_MAX, DARK_LO, DARK_HI, CONTRAST_MIN = 0.05, 0.20, 0.80, 4.5
CONTRAST_LARGE, LARGE_PX = 3.0, 24  # WCAG large text (18 pt = 24 px), same 3:1 the engine uses for numbers / accents
BOX_MODE = os.environ.get("TPL_BOX_MODE", "box")  # busy / split measured on the whole text box ("box") or on the glyphs ("ink")
MIN_SIZE = {"cover": (0.34, 0.22), "section": (0.34, 0.22), "end": (0.34, 0.22), "toc": (0.34, 0.50)}
KIND_CN = {"cover": "封面", "toc": "目录", "section": "章节页", "end": "结束页"}
ROLE_CN = {"title": "标题", "subtitle": "副标题", "number": "编号", "item_title": "条目标题", "item_text": "条目说明"}

# ------------------------------------------------------------------ text_area patch (what 5.3 would do in the engine)
_area_for, _bg_color = engine.area_for, engine.background_color
_ALIGN = {"value": None}


def area_for(bg):
    ta = bg.get("text_area")
    if not ta:
        return _area_for(bg)
    x0 = max(ta["x"] * W + engine.PAD, engine.MIN_MARGIN_X)
    y0 = max(ta["y"] * H + engine.PAD, engine.MIN_MARGIN_Y)
    x1 = min((ta["x"] + ta["w"]) * W - engine.PAD, W - engine.MIN_MARGIN_X)
    y1 = min((ta["y"] + ta["h"]) * H - engine.PAD, H - engine.MIN_MARGIN_Y)
    return engine.Rect(x0, y0, x1 - x0, y1 - y0)


def background_color(template, kind):
    bg = template["backgrounds"][engine.bg_kind(template, kind)]
    ta = bg.get("text_area")
    if ta and bg.get("src"):
        from app.layout.color import image_bg_color
        c = image_bg_color(str(template_dir(template["id"]) / bg["src"]), ta["x"], ta["y"], ta["w"], ta["h"])
        if c:
            return c
    return _bg_color(template, kind)


def _centered_group(ctx, blocks, gap=24, area=None, align="center", bias=0.45):
    if _ALIGN["value"] and area is None:
        align = _ALIGN["value"]
    return measure_helpers.centered_group(ctx, blocks, gap, area, align, bias)


engine.area_for, engine.background_color = area_for, background_color
for m in (L_cover, L_section, L_end):
    m.centered_group = _centered_group


def layout(template, kind):
    bg = template["backgrounds"][engine.bg_kind(template, kind)]
    _ALIGN["value"] = (bg.get("text_area") or {}).get("align")
    try:
        return engine.layout_slide(SAMPLES[kind], template, engine.theme_for(template))
    finally:
        _ALIGN["value"] = None


# ------------------------------------------------------------------ rule check (5.1)
def bg_image(template, kind):
    bg = template["backgrounds"][engine.bg_kind(template, kind)]
    if not bg.get("src"):
        return None
    return Image.open(template_dir(template["id"]) / bg["src"]).convert("RGB")


def ink_box(el):
    """Where the glyphs actually are inside the text box (the box itself is often much wider than centred text)."""
    t = el["text"]
    paras = [p["text"] for p in t["paragraphs"]]
    lines = [ln for p in paras for ln in wrap(p, t["font"], t["bold"], t["size"], el["w"])]
    tw = min(el["w"], max((width(ln, t["font"], t["bold"], t["size"]) for ln in lines), default=0))
    th = min(el["h"], paragraphs_height(paras, t["font"], t["bold"], t["size"], t["line_height"], el["w"])[0])
    x = el["x"] + {"left": 0, "center": (el["w"] - tw) / 2, "right": el["w"] - tw}.get(t.get("align", "left"), 0)
    y = el["y"] + {"top": 0, "middle": (el["h"] - th) / 2, "bottom": el["h"] - th}.get(t.get("valign", "top"), 0)
    return x, y, tw, th


def stats_under(im, busy, box):
    x, y, w, h = box
    gx0, gy0 = int(x / W * GRID_W), int(y / H * GRID_H)
    gx1, gy1 = max(gx0 + 1, int(np.ceil((x + w) / W * GRID_W))), max(gy0 + 1, int(np.ceil((y + h) / H * GRID_H)))
    busy_share = float(busy[gy0:gy1, gx0:gx1].mean())
    sx, sy = im.width / W, im.height / H
    crop = im.crop((int(x * sx), int(y * sy), max(int(x * sx) + 1, int((x + w) * sx)), max(int(y * sy) + 1, int((y + h) * sy))))
    crop = crop.resize((max(1, crop.width // 4), max(1, crop.height // 4)))
    a = np.asarray(crop, dtype=np.float32) / 255
    lin = np.where(a <= 0.03928, a / 12.92, ((a + 0.055) / 1.055) ** 2.4)
    lum = 0.2126 * lin[..., 0] + 0.7152 * lin[..., 1] + 0.0722 * lin[..., 2]
    dark_share = float((lum < 0.18).mean())
    avg = rgb_hex(*(a.reshape(-1, 3).mean(axis=0) * 255))
    return busy_share, dark_share, avg


def rule_check(template, kind, slide=None):
    im = bg_image(template, kind)
    if im is None:
        return {"skipped": True, "problems": [], "boxes": []}
    busy = busy_map(im)
    slide = slide or layout(template, kind)
    problems, boxes = [], []
    for el in slide["elements"]:
        if el.get("type") != "text" or el.get("locked") or not "".join(p["text"] for p in el["text"]["paragraphs"]).strip():
            continue
        box = ink_box(el)
        full = (el["x"], el["y"], el["w"], el["h"])
        b, d, _ = stats_under(im, busy, full if BOX_MODE == "box" else box)
        _, _, avg = stats_under(im, busy, box)
        c = contrast(el["text"]["color"], avg)
        need = CONTRAST_LARGE if el["text"]["size"] >= LARGE_PX else CONTRAST_MIN
        role = ROLE_CN.get(el.get("role"), el.get("role"))
        rec = {"role": el.get("role"), "box": [round(v) for v in box], "full": list(full), "size": el["text"]["size"], "need": need, "busy": round(b, 3), "dark": round(d, 3),
               "avg": avg, "color": el["text"]["color"], "contrast": round(c, 2), "issues": []}
        if b > BUSY_MAX:
            rec["issues"].append("busy")
            problems.append(f"{KIND_CN[kind]}的{role}压到了背景上的装饰")
        if DARK_LO <= d <= DARK_HI:
            rec["issues"].append("split")
            problems.append(f"{KIND_CN[kind]}的{role}一半落在深色、一半落在浅色上")
        if c < need:
            rec["issues"].append("contrast")
            problems.append(f"{KIND_CN[kind]}的{role}和底色对比不够（{c:.1f}），看不清")
        boxes.append(rec)
    return {"skipped": False, "problems": list(dict.fromkeys(problems)), "boxes": boxes}


# ------------------------------------------------------------------ candidates (5.2)
def tone_grid(im):
    small = im.resize((GRID_W, GRID_H), Image.BOX)
    a = np.asarray(small, dtype=np.float32) / 255
    lin = np.where(a <= 0.03928, a / 12.92, ((a + 0.055) / 1.055) ** 2.4)
    return (0.2126 * lin[..., 0] + 0.7152 * lin[..., 1] + 0.0722 * lin[..., 2]) < 0.18


def maximal_rects(blocked):
    """Every maximal all-free rectangle found by the histogram sweep (x, y, w, h in cells)."""
    h, w = blocked.shape
    heights = np.zeros(w, dtype=int)
    out = set()
    for y in range(h):
        heights = np.where(blocked[y], 0, heights + 1)
        stack = []
        for x in range(w + 1):
            cur = heights[x] if x < w else 0
            start = x
            while stack and stack[-1][1] >= cur:
                s, hh = stack.pop()
                if hh:
                    out.add((s, y - hh + 1, x - s, hh))
                start = s
            if not stack or stack[-1][1] < cur:
                stack.append((start, cur))
    return out


def overlap(a, b):
    ix = max(0, min(a[0] + a[2], b[0] + b[2]) - max(a[0], b[0]))
    iy = max(0, min(a[1] + a[3], b[1] + b[3]) - max(a[1], b[1]))
    return ix * iy / min(a[2] * a[3], b[2] * b[3])


def candidate_areas(im, kind, n=5):
    busy, dark = busy_map(im), tone_grid(im)
    mw, mh = MIN_SIZE[kind]
    found = []
    for tone in (False, True):
        for r in maximal_rects(busy | (dark != tone)):
            if r[2] >= mw * GRID_W and r[3] >= mh * GRID_H:
                found.append((r[2] * r[3], r, tone))
    found.sort(key=lambda t: -t[0])
    keep = []
    for _, r, tone in found:
        if all(overlap(r, k[0]) <= 0.70 for k in keep):
            keep.append((r, tone))
        if len(keep) == n:
            break
    return [{"x": round(r[0] / GRID_W, 3), "y": round(r[1] / GRID_H, 3), "w": round(r[2] / GRID_W, 3),
             "h": round(r[3] / GRID_H, 3), "dark": tone} for r, tone in keep]


def draw_candidates(im, cands):
    im = im.resize((W, H)).convert("RGB")
    d = ImageDraw.Draw(im)
    font = ImageFont.truetype(str(ROOT / "assets/fonts/NotoSansSC-Bold.ttf"), 40) if (ROOT / "assets/fonts/NotoSansSC-Bold.ttf").exists() else None
    colors = ["#E53935", "#1E88E5", "#43A047", "#FB8C00", "#8E24AA"]
    for i, c in enumerate(cands):
        x, y, w, h = c["x"] * W, c["y"] * H, c["w"] * W, c["h"] * H
        d.rectangle([x, y, x + w, y + h], outline=colors[i], width=5)
        d.rectangle([x + 4, y + 4, x + 52, y + 56], fill=colors[i])
        d.text((x + 14, y + 4), "ABCDE"[i], fill="#FFFFFF", font=font)
    return im


CHOOSE_INSTRUCTIONS = (
    "你在给一套 PPT 模板的某类页面挑放文字的区域。图上是这类页面的背景图，彩色框 A–E 是程序找出的干净区域。"
    "这类页面要放的文字：{what}。挑一个最适合放这些文字的框：文字放进去后不会压到图标、插画、色块边界等装饰，"
    "整块区域是同一种底色，位置符合这类页面的版面习惯（例如封面标题在视觉中心附近、目录在大块的空白里）。"
    "再定文字在框里靠左、居中还是靠右：和背景的构图协调。都不合适时 choice 填 none。")
WHAT = {"cover": "一行大标题（约 12 个字）和一行副标题", "section": "章节编号、一行章节标题和一行说明",
        "end": "一行“谢谢”之类的大字和一行副标题", "toc": "4 条目录，每条一个编号、一行标题和一行说明，从上往下排"}
SCHEMA = {"type": "object", "additionalProperties": False, "required": ["choice", "align", "reason"],
          "properties": {"choice": {"type": "string", "enum": ["A", "B", "C", "D", "E", "none"]},
                         "align": {"type": "string", "enum": ["left", "center", "right"]},
                         "reason": {"type": "string"}}}
USAGE = {"calls": 0, "input": 0, "output": 0}


def choose(im, cands, kind):
    from app.services.openai_client import get_client, image_url, text_model
    buf = io.BytesIO()
    draw_candidates(im, cands).save(buf, "JPEG", quality=85)
    letters = "ABCDE"[:len(cands)]
    content = [{"type": "input_text", "text": f"页面种类：{KIND_CN[kind]}。可选：{', '.join(letters)}。"},
               {"type": "input_image", "image_url": image_url(buf.getvalue(), "image/jpeg")}]
    r = get_client().responses.create(
        model=text_model(), instructions=CHOOSE_INSTRUCTIONS.format(what=WHAT[kind]), store=False, reasoning={"effort": "low"},
        input=[{"role": "user", "content": content}],
        text={"format": {"type": "json_schema", "name": "text_area_choice", "schema": SCHEMA, "strict": True}})
    USAGE["calls"] += 1
    USAGE["input"] += r.usage.input_tokens
    USAGE["output"] += r.usage.output_tokens
    d = json.loads(r.output_text)
    if d["choice"] != "none" and d["choice"] not in letters:
        d["choice"] = "none"
    return d


# ------------------------------------------------------------------ one template
def check_template(tid, use_model=True):
    t0 = time.time()
    calls0 = USAGE["calls"]
    t = load_template(tid)
    rep = {"id": tid, "name": t["name"], "pages": {}}
    before = {k: layout(t, k) for k in KINDS}
    for kind in KINDS:
        bk = engine.bg_kind(t, kind)
        r0 = rule_check(t, kind, before[kind])
        page = {"bg": bk, "before": r0, "status": "ok", "candidates": [], "choice": None, "after": None, "tries": []}
        rep["pages"][kind] = page
        if r0["skipped"] or not r0["problems"]:
            continue
        im = bg_image(t, kind)
        cands = candidate_areas(im, kind)
        page["candidates"] = cands
        if not cands:
            page["status"] = "problem"
            continue
        order = list(range(len(cands)))
        align = "center"
        if use_model:
            try:
                ch = choose(im, cands, kind)
                page["choice"] = ch
                if ch["choice"] != "none":
                    i = "ABCDE".index(ch["choice"])
                    order = [i] + [j for j in order if j != i]
                    align = ch["align"]
            except Exception as e:  # noqa: BLE001
                page["choice"] = {"error": f"{type(e).__name__}: {e}"[:200]}
        else:
            page["choice"] = {"no_model": True}
        orig = dict(t["backgrounds"][bk])
        for n, i in enumerate(order[:3]):  # chosen + at most 2 more by area, no model
            t["backgrounds"][bk] = {**orig, "text_area": {**{k: cands[i][k] for k in "xywh"}, "align": align if n == 0 else "center"}}
            r1 = rule_check(t, kind)
            page["tries"].append({"candidate": "ABCDE"[i], "problems": r1["problems"]})
            if not r1["problems"]:
                page["status"], page["after"] = "fixed", r1
                page["text_area"] = t["backgrounds"][bk]["text_area"]
                break
        else:
            page["status"], page["after"] = "problem", r1
            t["backgrounds"][bk] = orig
    rep["seconds"] = round(time.time() - t0, 1)
    rep["model_calls"] = USAGE["calls"] - calls0
    rep["_template"] = t
    rep["_before"] = before
    return rep


# ------------------------------------------------------------------ pictures
def render_slide(t, slide):
    """Quick raster of a slide: background image + text boxes drawn with the real font (good enough to see overlaps)."""
    bk_src = (slide.get("background") or {}).get("image")
    if bk_src:
        tid, f = bk_src.split("/assets/templates/")[1].split("/", 1)
        im = Image.open(template_dir(tid) / f).convert("RGB").resize((W, H))
    else:
        im = Image.new("RGB", (W, H), slide["background"]["color"])
    d = ImageDraw.Draw(im)
    from app.layout.measure import font as mfont
    for el in slide["elements"]:
        if el["type"] == "shape":
            s = el["shape"]
            if s.get("fill"):
                box = [el["x"], el["y"], el["x"] + el["w"], el["y"] + el["h"]]
                (d.ellipse if s.get("kind") == "ellipse" else d.rectangle)(box, fill=s["fill"])
        if el["type"] != "text":
            continue
        tx = el["text"]
        try:
            fnt = mfont(tx["font"], tx["bold"], int(tx["size"]))
        except Exception:  # noqa: BLE001
            fnt = ImageFont.load_default()
        x, y, w, h = ink_box(el)
        lines = [ln for p in tx["paragraphs"] for ln in wrap(p["text"], tx["font"], tx["bold"], tx["size"], el["w"])]
        yy = y
        for ln in lines:
            lw = width(ln, tx["font"], tx["bold"], tx["size"])
            xx = el["x"] + {"left": 0, "center": (el["w"] - lw) / 2, "right": el["w"] - lw}.get(tx.get("align", "left"), 0)
            d.text((xx, yy), ln, fill=tx["color"], font=fnt)
            yy += tx["size"] * tx["line_height"]
        d.rectangle([el["x"], el["y"], el["x"] + el["w"], el["y"] + el["h"]], outline="#FF00FF", width=1)
    return im


def sheet(rep):
    t = rep["_template"]
    cell = (480, 270)
    rows = [k for k in KINDS if not rep["pages"][k]["before"]["skipped"]] or list(KINDS)
    out = Image.new("RGB", (cell[0] * 3 + 40, (cell[1] + 34) * len(rows) + 50), "#FFFFFF")
    d = ImageDraw.Draw(out)
    f = ImageFont.truetype(str(ROOT / "assets/fonts/NotoSansSC-Regular.ttf"), 18) if (ROOT / "assets/fonts/NotoSansSC-Regular.ttf").exists() else None
    d.text((10, 10), f"{rep['name']}（{rep['id']}）  原来的排法 / 候选框 / 选中后的排法", fill="#000", font=f)
    for r, kind in enumerate(rows):
        p = rep["pages"][kind]
        y = 50 + r * (cell[1] + 34)
        a = render_slide(t, rep["_before"][kind]).resize(cell)
        out.paste(a, (10, y + 26))
        im = bg_image(t, kind)
        if im is not None and p["candidates"]:
            out.paste(draw_candidates(im, p["candidates"]).resize(cell), (20 + cell[0], y + 26))
        elif im is not None:
            out.paste(im.resize(cell), (20 + cell[0], y + 26))
        after = render_slide(t, layout(t, kind)).resize(cell) if p["status"] == "fixed" else None
        if after:
            out.paste(after, (30 + cell[0] * 2, y + 26))
        ch = p.get("choice") or {}
        label = (f"{KIND_CN[kind]}：{p['status']}；原问题 {len(p['before']['problems'])} 条"
                 + (f"；选 {ch.get('choice')} / {ch.get('align')}" if ch.get("choice") else "")
                 + (f"；试过 {','.join(x['candidate'] for x in p['tries'])}" if p["tries"] else ""))
        d.text((10, y + 2), label, fill="#000", font=f)
    return out


# ------------------------------------------------------------------ main
def prepare():
    (DATA / "templates").mkdir(parents=True, exist_ok=True)
    src = ROOT / "data" / "templates" / USER_TID
    dst = DATA / "templates" / USER_TID
    if not dst.exists():
        shutil.copytree(src, dst)  # read-only copy of the user's template
    sys.path.insert(0, str(HERE))
    from fixtures import ensure_fixtures
    return ensure_fixtures()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--no-model", action="store_true")
    a = ap.parse_args()
    fx = prepare()
    tids = [USER_TID, "deep-blue-tech", "mist-paper", "morandi-watercolor", *fx]
    reports = []
    for tid in tids:
        rep = check_template(tid, use_model=not a.no_model)
        sheet(rep).save(OUT / f"sheet-{tid}.png")
        reports.append({k: v for k, v in rep.items() if not k.startswith("_")})
        print(tid, rep["name"], {k: p["status"] for k, p in rep["pages"].items()}, rep["seconds"], "s", rep["model_calls"], "calls")
    (OUT / "results.json").write_text(json.dumps({"reports": reports, "usage": USAGE}, ensure_ascii=False, indent=1), encoding="utf-8")
    print("usage", USAGE)


if __name__ == "__main__":
    main()
