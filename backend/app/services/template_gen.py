"""Template generation (task doc 8.2, validated in Phase 0 / V1, V4).

style spec (text model) -> cover (image model) -> section + content (edits, cover as reference)
-> safe area (pixel analysis) + is_dark/has_text (text model looks at the image) -> fonts by category -> save.
"""
import io
import json
import time
from collections.abc import Callable
from pathlib import Path

import numpy as np
from PIL import Image, ImageFilter
from sqlalchemy.orm import Session

from ..config import get_settings
from ..errors import UserFacingError
from ..models import Template, new_id
from .fonts import family_for_category
from .openai_client import generate_image, image_url, structured

NO_TEXT = ("Absolutely no text, letters, numbers, words, logos, watermarks or signatures anywhere in the image. "
           "This is an empty presentation slide background, 16:9.")
LAYOUT_RULES = {
    "cover": ("Composition rule: decoration ONLY as small clusters tucked into the four corners. Each corner cluster stays "
              "within 20% of the image width and 30% of the image height measured from its corner. The middle of every "
              "edge and the whole central area are completely empty, plain, low-detail background."),
    "section": ("Same palette, brushwork and materials as the reference image. Decoration ONLY in two opposite corners "
                "(top-left and bottom-right), each cluster within 22% of the width and 35% of the height. "
                "Everything else is plain empty background for a large title."),
    "content": ("Same palette, brushwork and materials as the reference image but much lighter and quieter. Decoration ONLY "
                "as tiny faint accents in the four corners, each within 9% of the width and 12% of the height from its "
                "corner. No border, no frame lines along the edges. Over 92% of the canvas is uniform empty background."),
}
STEPS = [("spec", "提炼风格"), ("cover", "绘制封面背景"), ("section", "绘制章节页背景"), ("content", "绘制内容页背景"),
         ("safe", "识别留白区域"), ("save", "保存到模板库")]

COLOR = {"type": "string", "description": "#RRGGBB"}
SPEC_SCHEMA = {
    "type": "object", "additionalProperties": False,
    "required": ["name", "style_brief", "palette", "font_pair", "bg_prompts"],
    "properties": {
        "name": {"type": "string", "description": "简短的中文模板名，不超过 6 个字"},
        "style_brief": {"type": "string", "description": "一句话中文风格说明"},
        "palette": {"type": "object", "additionalProperties": False, "required": ["bg", "primary", "secondary", "accent", "text", "text_muted"],
                    "properties": {k: COLOR for k in ["bg", "primary", "secondary", "accent", "text", "text_muted"]}},
        "font_pair": {"type": "object", "additionalProperties": False, "required": ["title_category", "body_category"],
                      "properties": {"title_category": {"type": "string", "enum": ["sans", "serif", "kai", "display", "brush"]},
                                     "body_category": {"type": "string", "enum": ["sans", "serif", "kai"]}}},
        "bg_prompts": {"type": "object", "additionalProperties": False, "required": ["cover", "section", "content"],
                       "properties": {k: {"type": "string"} for k in ["cover", "section", "content"]}},
    },
}
CHECK_SCHEMA = {"type": "object", "additionalProperties": False, "required": ["is_dark", "has_text"],
                "properties": {"is_dark": {"type": "boolean"}, "has_text": {"type": "boolean"}}}

SPEC_INSTRUCTIONS = (
    "你是演示文稿模板设计师。根据风格描述（和参考图）提炼一套 PPT 模板的风格规格。"
    "只提炼风格（配色、笔触、材质、装饰元素），绝不复述参考图里的文字、logo、水印、具体人物或品牌。"
    "bg_prompts 用英文写，分别描述三张无字背景图（cover 封面、section 章节页、content 内容页）的底色、材质、笔触、装饰元素和色彩，"
    "三张属于同一套；content 更淡更安静。不要写构图位置和占比，构图规则由程序另行追加。"
    "palette.text 必须与背景有足够对比度；深色背景时 text 用浅色。"
    "字体类别：sans 黑体（商务、科技、简约）、serif 宋体（学术、文艺、清新）、kai 楷体（国风、人文）、display 创意标题字（活泼）、brush 毛笔字（国风标题）。")


# ---------- safe area (deterministic, pixel based; Phase 0 / V1) ----------
GRID_W, GRID_H = 128, 72


def busy_map(im: Image.Image, color_tol: float = 22, edge_tol: float = 14) -> np.ndarray:
    small = im.convert("RGB").resize((GRID_W * 4, GRID_H * 4), Image.LANCZOS).filter(ImageFilter.GaussianBlur(2))
    a = np.asarray(small, dtype=np.float32)
    # local background estimate (heavy blur) so smooth gradients / vignettes don't count as decoration
    bg = np.asarray(small.filter(ImageFilter.GaussianBlur(24)), dtype=np.float32)
    diff = np.sqrt(((a - bg) ** 2).sum(axis=2))
    edges = np.asarray(small.convert("L").filter(ImageFilter.FIND_EDGES), dtype=np.float32)
    cells = ((diff > color_tol) | (edges > edge_tol)).reshape(GRID_H, 4, GRID_W, 4).mean(axis=(1, 3)) > 0.05
    pad = np.pad(cells, 1)
    return pad[:-2, 1:-1] | pad[2:, 1:-1] | pad[1:-1, :-2] | pad[1:-1, 2:] | cells


def largest_rect(busy: np.ndarray) -> tuple[int, int, int, int]:
    h, w = busy.shape
    heights = np.zeros(w, dtype=int)
    best = (0, 0, 0, 0, 0)
    for y in range(h):
        heights = np.where(busy[y], 0, heights + 1)
        stack: list[int] = []
        for x in range(w + 1):
            cur = heights[x] if x < w else 0
            while stack and heights[stack[-1]] >= cur:
                top = stack.pop()
                left = stack[-1] + 1 if stack else 0
                area = int(heights[top]) * (x - left)
                if area > best[0]:
                    best = (area, left, y - int(heights[top]) + 1, x - left, int(heights[top]))
            stack.append(x)
    return best[1:]


def safe_area(png: bytes) -> dict:
    x, y, w, h = largest_rect(busy_map(Image.open(io.BytesIO(png))))
    return {"x": round(x / GRID_W, 3), "y": round(y / GRID_H, 3), "w": round(w / GRID_W, 3), "h": round(h / GRID_H, 3)}


def _small(png: bytes, side: int = 1024) -> str:
    im = Image.open(io.BytesIO(png)).convert("RGB")
    im.thumbnail((side, side))
    buf = io.BytesIO()
    im.save(buf, "JPEG", quality=85)
    return image_url(buf.getvalue(), "image/jpeg")


def image_calls_total() -> int:
    p = get_settings().data_path / "image_calls.jsonl"
    return sum(1 for _ in p.open(encoding="utf-8")) if p.exists() else 0


def check_budget(n: int) -> None:
    limit = get_settings().image_call_limit
    if limit and image_calls_total() + n > limit:
        raise UserFacingError("图像生成次数已达到本机设置的上限（IMAGE_CALL_LIMIT），无法再生成模板。", "image_limit", False)


def generate_template(db: Session, style_text: str, reference: bytes | None = None, name: str | None = None,
                      conversation_id: str | None = None, progress: Callable[[str, str, str], None] = lambda *a: None,
                      extra_refs: list[bytes] | None = None) -> dict:
    """progress(step, label, state) with state in {start, done}. Returns the template info dict."""
    from .templates import info, load_template
    check_budget(3)
    t0 = time.time()
    progress("spec", "提炼风格", "start")
    content = [{"type": "input_text", "text": f"风格描述：{style_text or '按参考图的风格'}"}]
    if reference:
        content.append({"type": "input_image", "image_url": _small(reference)})
    for extra in extra_refs or []:  # more pages of the same reference (style only; the first one guides the backgrounds)
        content.append({"type": "input_image", "image_url": _small(extra)})
    spec = structured(SPEC_INSTRUCTIONS, content, "style_spec", SPEC_SCHEMA)
    progress("spec", "提炼风格", "done")
    tid = new_id()
    out_dir = get_settings().data_path / "templates" / tid
    out_dir.mkdir(parents=True, exist_ok=True)
    backgrounds, cover_png = {}, None
    for kind in ("cover", "section", "content"):
        label = dict(STEPS)[kind]
        progress(kind, label, "start")
        prompt = f"{spec['bg_prompts'][kind]}\n{LAYOUT_RULES[kind]}\n{NO_TEXT}"
        ref = reference if kind == "cover" else cover_png
        png, check = None, {"is_dark": False, "has_text": False}
        for attempt in range(2):
            if attempt:
                check_budget(1)
            png = generate_image(prompt, size="1536x864", reference=ref, purpose=f"template:{kind}")
            check = structured("检查这张 PPT 背景图。is_dark：背景整体是否偏暗（需要浅色文字）。has_text：图中是否出现任何文字、字母、数字、logo 或水印（模糊的伪文字也算）。",
                               [{"type": "input_image", "image_url": _small(png)}], "bg_check", CHECK_SCHEMA)
            if not check["has_text"]:
                break
        if kind == "cover":
            cover_png = png
        im = Image.open(io.BytesIO(png)).convert("RGB")
        im.save(out_dir / f"{kind}.jpg", "JPEG", quality=90)
        backgrounds[kind] = {"src": f"{kind}.jpg", "safe_area": safe_area(png), "is_dark": check["is_dark"], "has_text": check["has_text"]}
        progress(kind, label, "done")
    progress("safe", "识别留白区域", "done")
    tpl = {"version": 2, "id": tid, "name": (name or spec["name"]).strip()[:20], "source": "from_image" if reference else "generated",
           "style_brief": spec["style_brief"], "palette": spec["palette"],
           "fonts": {"title": family_for_category(spec["font_pair"]["title_category"]),
                     "body": family_for_category(spec["font_pair"]["body_category"])},
           "backgrounds": backgrounds, "font_pair": spec["font_pair"], "bg_prompts": spec["bg_prompts"],
           "style_text": style_text, "seconds": round(time.time() - t0, 1)}
    (out_dir / "template.json").write_text(json.dumps(tpl, ensure_ascii=False, indent=2), encoding="utf-8")
    if reference:
        (out_dir / "reference.jpg").write_bytes(reference if reference[:3] == b"\xff\xd8\xff" else _jpeg(reference))
    progress("check", "检查封面和目录", "start")
    from .template_check import run_check
    run_check(tid)  # v0.3.2: errors are recorded in the template, generation still succeeds
    progress("check", "检查封面和目录", "done")
    row = Template(id=tid, name=tpl["name"], source=tpl["source"], style_brief=tpl["style_brief"], dir_path=str(out_dir),
                   origin_conversation_id=conversation_id)
    db.add(row)
    db.commit()
    progress("save", "保存到模板库", "done")
    return {**info(load_template(tid), row), "seconds": tpl["seconds"]}


def _jpeg(data: bytes) -> bytes:
    buf = io.BytesIO()
    Image.open(io.BytesIO(data)).convert("RGB").save(buf, "JPEG", quality=90)
    return buf.getvalue()


def sample_slides(t: dict) -> list[dict]:
    """Six sample pages rendered with a template: cover, toc, section, flow, icon_cards, table."""
    from ..layout.engine import layout_slide, theme_for
    from ..layout.samples import SAMPLES
    theme = theme_for(t)
    return [layout_slide(SAMPLES[k], t, theme, {}, page_index=i + 1) for i, k in enumerate(("cover", "toc", "section", "flow", "icon_cards", "table"))]


def template_path(tid: str) -> Path | None:
    from .templates import template_dir
    return template_dir(tid)
