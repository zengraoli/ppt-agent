"""Template check (v0.3.2 task doc 5.1, 5.2): do the cover / toc / section / end texts sit clear of the decoration baked
into the background pictures, on one tone, readable? If not, pick a clean text_area (the model chooses among candidate
rectangles drawn on the picture) and lay out again. Reads the background pictures; the model call is injectable."""
import io
import json
import time
from typing import Callable

import numpy as np
from PIL import Image, ImageDraw, ImageFont

from ..services.template_gen import GRID_H, GRID_W, busy_map
from ..services.templates import template_dir
from . import engine
from .color import contrast, rgb_hex
from .layouts.base import H, W
from .measure import paragraphs_height, width, wrap
from .samples import SAMPLES

KINDS = ("cover", "toc", "section", "end")
KIND_CN = {"cover": "封面", "toc": "目录", "section": "章节页", "end": "结束页"}
ROLE_CN = {"title": "标题", "subtitle": "副标题", "number": "编号", "item_title": "条目标题", "item_text": "条目说明"}
ISSUE_CN = {"busy": "压到了背景上的装饰", "split": "一半落在深色、一半落在浅色上", "contrast": "和底色对比不够，看不清"}
BUSY_MAX = 0.05            # share of busy grid cells under a text box
DARK = 0.18                # luminance below this is a dark pixel
SPLIT = (0.20, 0.80)       # dark share in this range: half dark, half light
CONTRAST_MIN, CONTRAST_LARGE, LARGE_PX = 4.5, 3.0, 24  # >= 24 px text: 3:1 (WCAG large text, the engine's accent rule)
MIN_SIZE = {"cover": (0.34, 0.22), "section": (0.34, 0.22), "end": (0.34, 0.22), "toc": (0.34, 0.50)}
MAX_CANDIDATES, MAX_OVERLAP, MAX_FALLBACKS = 5, 0.70, 2
TOC_FULL = {**SAMPLES["toc"], "items": [{"title": f"第 {i} 部分的标题", "text": "一句话说明这一部分讲什么"} for i in range(1, 9)]}
CHECK_VERSION = 1

Chooser = Callable[[bytes, list[dict], str], dict]


# ------------------------------------------------------------------------------------------------ rule check (5.1)
def bg_of(template: dict, kind: str) -> dict:
    return template["backgrounds"][engine.bg_kind(template, kind)]


def bg_image(template: dict, kind: str) -> Image.Image | None:
    bg = bg_of(template, kind)
    d = template_dir(template["id"]) if bg.get("src") else None
    if not d or not (d / bg["src"]).exists():
        return None
    return Image.open(d / bg["src"]).convert("RGB")


def sample_slide(template: dict, kind: str, content: dict | None = None) -> dict:
    return engine.layout_slide(content or SAMPLES[kind], template, engine.theme_for(template))


def ink_box(el: dict) -> tuple[float, float, float, float]:
    """Where the glyphs of a text element actually are (a centred title's box is often much wider than the text)."""
    t = el["text"]
    paras = [p["text"] for p in t["paragraphs"]]
    lines = [ln for p in paras for ln in wrap(p, t["font"], t["bold"], t["size"], el["w"])]
    tw = min(el["w"], max((width(ln, t["font"], t["bold"], t["size"]) for ln in lines), default=0))
    th = min(el["h"], paragraphs_height(paras, t["font"], t["bold"], t["size"], t["line_height"], el["w"])[0])
    x = el["x"] + {"center": (el["w"] - tw) / 2, "right": el["w"] - tw}.get(t.get("align", "left"), 0)
    y = el["y"] + {"middle": (el["h"] - th) / 2, "bottom": el["h"] - th}.get(t.get("valign", "top"), 0)
    return x, y, tw, th


def _lum(a: np.ndarray) -> np.ndarray:
    lin = np.where(a <= 0.03928, a / 12.92, ((a + 0.055) / 1.055) ** 2.4)
    return 0.2126 * lin[..., 0] + 0.7152 * lin[..., 1] + 0.0722 * lin[..., 2]


def under(im: Image.Image, busy: np.ndarray, box) -> tuple[float, float, str]:
    """(busy cell share, dark pixel share, average colour) of the background under a canvas-px box."""
    x, y, w, h = (max(0.0, v) for v in box)
    gx0, gy0 = min(GRID_W - 1, int(x / W * GRID_W)), min(GRID_H - 1, int(y / H * GRID_H))
    gx1 = max(gx0 + 1, min(GRID_W, int(np.ceil((x + w) / W * GRID_W))))
    gy1 = max(gy0 + 1, min(GRID_H, int(np.ceil((y + h) / H * GRID_H))))
    busy_share = float(busy[gy0:gy1, gx0:gx1].mean())
    sx, sy = im.width / W, im.height / H
    x0, y0 = min(im.width - 1, int(x * sx)), min(im.height - 1, int(y * sy))
    crop = im.crop((x0, y0, max(x0 + 1, min(im.width, int((x + w) * sx))), max(y0 + 1, min(im.height, int((y + h) * sy)))))
    crop = crop.resize((max(1, crop.width // 4), max(1, crop.height // 4)))
    a = np.asarray(crop, dtype=np.float32) / 255
    return busy_share, float((_lum(a) < DARK).mean()), rgb_hex(*(a.reshape(-1, 3).mean(axis=0) * 255))


def rule_check(template: dict, kind: str, slide: dict | None = None, im: Image.Image | None = None) -> list[dict]:
    """Problems of one page kind: [{"kind", "role", "issue", "value", "text"}]. Busy / split are measured on the whole
    text box (where edited text can go), contrast where the sample text actually is. Plain-colour backgrounds: []."""
    im = im if im is not None else bg_image(template, kind)
    if im is None:
        return []
    busy = busy_map(im)
    slide = slide or sample_slide(template, kind)
    out, seen = [], set()
    for el in slide["elements"]:
        if el.get("type") != "text" or el.get("locked") or not "".join(p["text"] for p in el["text"]["paragraphs"]).strip():
            continue
        b, d, _ = under(im, busy, (el["x"], el["y"], el["w"], el["h"]))
        _, _, avg = under(im, busy, ink_box(el))
        c = contrast(el["text"]["color"], avg)
        need = CONTRAST_LARGE if el["text"]["size"] >= LARGE_PX else CONTRAST_MIN
        for issue, bad, value in (("busy", b > BUSY_MAX, b), ("split", SPLIT[0] <= d <= SPLIT[1], d), ("contrast", c < need, c)):
            if bad and (el.get("role"), issue) not in seen:
                seen.add((el.get("role"), issue))
                role = ROLE_CN.get(el.get("role"), el.get("role") or "文字")
                out.append({"kind": kind, "role": el.get("role"), "issue": issue, "value": round(value, 2),
                            "text": f"{KIND_CN[kind]}的{role}{ISSUE_CN[issue]}"})
    return out


# ------------------------------------------------------------------------------------------------ candidates (5.2)
def _dark_grid(im: Image.Image) -> np.ndarray:
    return _lum(np.asarray(im.resize((GRID_W, GRID_H), Image.BOX), dtype=np.float32) / 255) < DARK


def maximal_rects(blocked: np.ndarray) -> set[tuple[int, int, int, int]]:
    """Every maximal free rectangle of a histogram sweep (x, y, w, h in grid cells)."""
    h, w = blocked.shape
    heights = np.zeros(w, dtype=int)
    out = set()
    for y in range(h):
        heights = np.where(blocked[y], 0, heights + 1)
        stack: list[tuple[int, int]] = []
        for x in range(w + 1):
            cur = int(heights[x]) if x < w else 0
            start = x
            while stack and stack[-1][1] >= cur:
                s, hh = stack.pop()
                if hh:
                    out.add((s, y - hh + 1, x - s, hh))
                start = s
            if not stack or stack[-1][1] < cur:
                stack.append((start, cur))
    return out


def _overlap(a, b) -> float:
    ix = max(0, min(a[0] + a[2], b[0] + b[2]) - max(a[0], b[0]))
    iy = max(0, min(a[1] + a[3], b[1] + b[3]) - max(a[1], b[1]))
    return ix * iy / min(a[2] * a[3], b[2] * b[3])


def candidate_areas(im: Image.Image, kind: str) -> list[dict]:
    """Clean rectangles of one tone, largest first, without near-duplicates (overlap > 70% of the smaller one).
    All of them (not just the first five): the caller drops the ones the sample text doesn't fit in."""
    busy, dark = busy_map(im), _dark_grid(im)
    mw, mh = MIN_SIZE[kind]
    found = []
    for tone in (False, True):
        for r in maximal_rects(busy | (dark != tone)):
            if r[2] >= mw * GRID_W and r[3] >= mh * GRID_H:
                found.append((r[2] * r[3], r, tone))
    found.sort(key=lambda t: (-t[0], t[1]))
    keep: list[tuple] = []
    for _, r, tone in found:
        if all(_overlap(r, k[0]) <= MAX_OVERLAP for k in keep):
            keep.append((r, tone))
    return [{"x": round(r[0] / GRID_W, 3), "y": round(r[1] / GRID_H, 3), "w": round(r[2] / GRID_W, 3),
             "h": round(r[3] / GRID_H, 3), "dark": tone} for r, tone in keep]


def with_area(template: dict, kind: str, area: dict | None) -> dict:
    """Copy of the template where this page kind has its own background entry with text_area (None: removed)."""
    t = json.loads(json.dumps(template))
    bg = dict(bg_of(t, kind))
    bg.pop("text_area", None)
    if area:
        bg["text_area"] = {k: area[k] for k in ("x", "y", "w", "h")} | {"align": area.get("align", "center")}
    t["backgrounds"][kind] = bg
    return t


def fits(template: dict, kind: str, im: Image.Image) -> bool:
    slide = sample_slide(template, kind)
    return not slide.get("overflow") and not rule_check(template, kind, slide, im)


def draw_candidates(im: Image.Image, cands: list[dict]) -> bytes:
    from ..config import get_settings
    pic = im.resize((W, H)).convert("RGB")
    d = ImageDraw.Draw(pic)
    f = get_settings().fonts_path / "NotoSansSC-Bold.ttf"
    font = ImageFont.truetype(str(f), 40) if f.exists() else None
    colors = ["#E53935", "#1E88E5", "#43A047", "#FB8C00", "#8E24AA"]
    for i, c in enumerate(cands):
        x, y, w, h = c["x"] * W, c["y"] * H, c["w"] * W, c["h"] * H
        d.rectangle([x, y, x + w, y + h], outline=colors[i], width=5)
        d.rectangle([x + 4, y + 4, x + 52, y + 56], fill=colors[i])
        d.text((x + 14, y + 4), "ABCDE"[i], fill="#FFFFFF", font=font)
    buf = io.BytesIO()
    pic.save(buf, "JPEG", quality=85)
    return buf.getvalue()


CHOOSE_INSTRUCTIONS = (
    "你在给一套 PPT 模板的某类页面挑放文字的区域。图上是这类页面的背景图，彩色框 A–E 是程序找出的干净区域。"
    "这类页面要放的文字：{what}。挑一个最适合放这些文字的框：文字放进去后不会压到图标、插画、色块边界等装饰，"
    "整块区域是同一种底色，位置符合这类页面的版面习惯（例如封面标题在视觉中心附近、目录在大块的空白里）。"
    "再定文字在框里靠左、居中还是靠右：和背景的构图协调。都不合适时 choice 填 none。")
WHAT = {"cover": "一行大标题（约 12 个字）和一行副标题", "section": "章节编号、一行章节标题和一行说明",
        "end": "一行“谢谢”之类的大字和一行副标题", "toc": "4–8 条目录，每条一个编号、一行标题和一行说明，从上往下排"}
CHOOSE_SCHEMA = {"type": "object", "additionalProperties": False, "required": ["choice", "align"],
                 "properties": {"choice": {"type": "string", "enum": ["A", "B", "C", "D", "E", "none"]},
                                "align": {"type": "string", "enum": ["left", "center", "right"]}}}


def model_chooser(picture: bytes, cands: list[dict], kind: str) -> dict:
    from ..services.openai_client import image_url, structured
    letters = "ABCDE"[:len(cands)]
    content = [{"type": "input_text", "text": f"页面种类：{KIND_CN[kind]}。可选：{', '.join(letters)}。"},
               {"type": "input_image", "image_url": image_url(picture, "image/jpeg")}]
    return structured(CHOOSE_INSTRUCTIONS.format(what=WHAT[kind]), content, "text_area_choice", CHOOSE_SCHEMA, effort="low")


# ------------------------------------------------------------------------------------------------ whole template
def check_template(template: dict, chooser: Chooser | None = model_chooser,
                   progress: Callable[[str], None] = lambda kind: None) -> tuple[dict, dict]:
    """(template with text_area written where it helped, check record 4.1). chooser=None: no model, largest candidate."""
    t = json.loads(json.dumps(template))
    for k in KINDS:  # a re-check starts from the template's own layout
        if "text_area" in (t["backgrounds"].get(k) or {}):
            t["backgrounds"][k] = {kk: vv for kk, vv in t["backgrounds"][k].items() if kk != "text_area"}
    t0, calls, notes = time.time(), 0, []
    pages: dict[str, dict] = {}
    for kind in KINDS:
        progress(kind)
        im = bg_image(t, kind)
        before = rule_check(t, kind, im=im) if im is not None else []
        if not before:
            pages[kind] = {"status": "ok", "problems": []}
            continue
        usable = []
        for c in candidate_areas(im, kind):
            if fits(with_area(t, kind, c), kind, im):
                usable.append(c)
            if len(usable) == MAX_CANDIDATES:
                break
        if not usable:
            pages[kind] = {"status": "problem", "problems": _texts(before) + [f"{KIND_CN[kind]}找不到够大的干净区域放文字"]}
            continue
        order, align = list(range(len(usable))), "center"
        if chooser:
            try:
                ch = chooser(draw_candidates(im, usable), usable, kind)
                calls += 1
                if ch.get("choice") in "ABCDE"[:len(usable)] and ch.get("choice"):
                    i = "ABCDE".index(ch["choice"])
                    order = [i] + [j for j in order if j != i]
                    align = ch.get("align") if ch.get("align") in ("left", "center", "right") else "center"
            except Exception as e:  # noqa: BLE001  (no key, network): fall back to the largest candidate
                calls += 1
                notes.append(f"{KIND_CN[kind]}：模型调用失败（{type(e).__name__}），按面积最大的区域处理")
        else:
            notes.append(f"{KIND_CN[kind]}：没用模型，按面积最大的区域处理")
        done = None
        for n, i in enumerate(order[:1 + MAX_FALLBACKS]):
            trial = with_area(t, kind, {**usable[i], "align": align if n == 0 else "center"})
            if fits(trial, kind, im):
                done = trial
                break
        if done is None:
            pages[kind] = {"status": "problem", "problems": _texts(before)}
            continue
        t = done
        problems = []
        if kind == "toc" and sample_slide(t, "toc", TOC_FULL).get("overflow"):
            problems.append("目录的文字区域较窄，写满 8 条时放不下，条目多时请减少条目或缩短文字")
        pages[kind] = {"status": "fixed", "problems": problems, "text_area": t["backgrounds"][kind]["text_area"]}
    check = {"version": CHECK_VERSION, "checked_at": time.strftime("%Y-%m-%dT%H:%M:%S"), "model_calls": calls,
             "seconds": round(time.time() - t0, 1), "pages": pages}
    if notes:
        check["notes"] = notes
    return t, check


def _texts(problems: list[dict]) -> list[str]:
    return list(dict.fromkeys(p["text"] for p in problems))
