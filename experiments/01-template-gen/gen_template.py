"""V1 / V4: generate a 3-background template from a style text (and optional reference image).

usage: python gen_template.py OUT_DIR "style text" [reference.png] [--quality medium]
"""
import base64
import io
import json
import os
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import log_image_call, openai_client, image_call_count  # noqa: E402
from PIL import Image  # noqa: E402
from safe_area import detect as pixel_safe_area  # noqa: E402

TEXT_MODEL = os.environ["OPENAI_TEXT_MODEL"]
IMAGE_MODEL = os.environ["OPENAI_IMAGE_MODEL"]
SIZE = "1536x864"

NO_TEXT = ("Absolutely no text, letters, numbers, words, logos, watermarks or signatures anywhere in the image. "
           "This is an empty presentation slide background, 16:9.")

SPEC_SCHEMA = {
    "type": "object", "additionalProperties": False,
    "required": ["name", "style_brief", "palette", "font_pair", "bg_prompts"],
    "properties": {
        "name": {"type": "string", "description": "short Chinese template name, <= 8 chars"},
        "style_brief": {"type": "string", "description": "one Chinese sentence describing the style"},
        "palette": {"type": "object", "additionalProperties": False,
                    "required": ["bg", "primary", "secondary", "accent", "text", "text_muted"],
                    "properties": {k: {"type": "string", "description": "#RRGGBB"} for k in
                                   ["bg", "primary", "secondary", "accent", "text", "text_muted"]}},
        "font_pair": {"type": "object", "additionalProperties": False, "required": ["title_category", "body_category"],
                      "properties": {"title_category": {"type": "string", "enum": ["sans", "serif", "kai", "display", "brush"]},
                                     "body_category": {"type": "string", "enum": ["sans", "serif", "kai"]}}},
        "bg_prompts": {"type": "object", "additionalProperties": False, "required": ["cover", "section", "content"],
                       "properties": {k: {"type": "string"} for k in ["cover", "section", "content"]}},
    },
}

SAFE_SCHEMA = {
    "type": "object", "additionalProperties": False,
    "required": ["safe_area", "is_dark", "has_text"],
    "properties": {
        "safe_area": {"type": "object", "additionalProperties": False, "required": ["x", "y", "w", "h"],
                      "properties": {k: {"type": "number"} for k in "xywh"}},
        "is_dark": {"type": "boolean"},
        "has_text": {"type": "boolean"},
    },
}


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


def data_url(png: bytes, max_side: int | None = None) -> str:
    if max_side:
        im = Image.open(io.BytesIO(png)).convert("RGB")
        im.thumbnail((max_side, max_side))
        buf = io.BytesIO()
        im.save(buf, "PNG")
        png = buf.getvalue()
    return "data:image/png;base64," + base64.b64encode(png).decode()


def structured(client, instructions: str, content: list, name: str, schema: dict) -> dict:
    r = client.responses.create(
        model=TEXT_MODEL, instructions=instructions, store=False, reasoning={"effort": "low"},
        input=[{"role": "user", "content": content}],
        text={"format": {"type": "json_schema", "name": name, "schema": schema, "strict": True}})
    return json.loads(r.output_text)


def style_spec(client, style_text: str, ref: bytes | None) -> dict:
    content = [{"type": "input_text", "text": f"风格描述：{style_text}"}]
    if ref:
        content.append({"type": "input_image", "image_url": data_url(ref, 1024)})
    return structured(client, (
        "你是演示文稿模板设计师。根据风格描述（和参考图）提炼一套 PPT 模板的风格规格。"
        "只提炼风格（配色、笔触、材质、装饰元素、构图），绝不复述参考图里的文字、logo、水印、具体人物或品牌。"
        "bg_prompts 用英文写，分别描述三张无字背景图（cover 封面、section 章节页、content 内容页）的底色、材质、笔触、"
        "装饰元素和色彩，三张属于同一套；content 更淡更安静。不要写构图位置和占比，构图规则由程序另行追加。"
        "palette 的 text 必须与背景有足够对比度。"), content, "style_spec", SPEC_SCHEMA)


def gen_image(client, prompt: str, quality: str, purpose: str, ref: bytes | None = None) -> bytes:
    t = time.time()
    ok, usage = False, None
    try:
        kw = dict(model=IMAGE_MODEL, prompt=prompt, size=SIZE, quality=quality, n=1, output_format="png")
        if ref:
            r = client.images.edit(image=("ref.png", ref, "image/png"), **kw)
        else:
            r = client.images.generate(**kw)
        ok = True
        usage = r.usage.model_dump() if getattr(r, "usage", None) else None
        return base64.b64decode(r.data[0].b64_json)
    finally:
        log_image_call(purpose, IMAGE_MODEL, quality, time.time() - t, ok, usage)


def detect_safe(client, png: bytes, kind: str) -> dict:
    return structured(client, (
        "你在检查一张 PPT 背景图。safe_area 给出可以放文字的最大干净矩形（0–1 相对坐标，x,y 为左上角）；"
        "矩形内不能有明显装饰、笔触或高细节纹理。is_dark：背景整体是否偏暗（需要浅色文字）。"
        "has_text：图中是否出现任何文字、字母、数字、logo 或水印（哪怕模糊的伪文字也算）。"),
        [{"type": "input_text", "text": f"这是{kind}背景。"}, {"type": "input_image", "image_url": data_url(png, 1024)}],
        "safe_area", SAFE_SCHEMA)


def build(out: Path, style_text: str, ref: bytes | None, quality: str) -> dict:
    out.mkdir(parents=True, exist_ok=True)
    client = openai_client()
    timings = {}
    t0 = time.time()
    spec = style_spec(client, style_text, ref)
    timings["spec"] = round(time.time() - t0, 1)
    backgrounds = {}
    cover_png = None
    for kind in ["cover", "section", "content"]:
        extra = {k: v for k, v in LAYOUT_RULES.items()}[kind]
        prompt = f"{spec['bg_prompts'][kind]}\n{extra}\n{NO_TEXT}"
        for attempt in range(2):
            t = time.time()
            if kind == "cover":
                png = gen_image(client, prompt, quality, f"template:{kind}", ref)
            else:
                png = gen_image(client, prompt, quality, f"template:{kind}", cover_png)
            gen_s = time.time() - t
            t = time.time()
            safe = detect_safe(client, png, kind)
            timings[f"{kind}_{attempt}"] = {"image": round(gen_s, 1), "detect": round(time.time() - t, 1)}
            if not safe["has_text"]:
                break
        safe["model_safe_area"] = safe["safe_area"]
        px = pixel_safe_area(Image.open(io.BytesIO(png)))
        safe["safe_area"] = {k: px[k] for k in "xywh"}
        if kind == "cover":
            cover_png = png
        (out / f"{kind}.png").write_bytes(png)
        backgrounds[kind] = {"src": f"{kind}.png", **safe}
    tpl = {"id": out.name, "name": spec["name"], "source": "from_image" if ref else "generated",
           "style_brief": spec["style_brief"], "palette": spec["palette"], "font_pair": spec["font_pair"],
           "bg_prompts": spec["bg_prompts"], "backgrounds": backgrounds}
    (out / "template.json").write_text(json.dumps(tpl, ensure_ascii=False, indent=2), encoding="utf-8")
    timings["total"] = round(time.time() - t0, 1)
    (out / "timings.json").write_text(json.dumps(timings, indent=2), encoding="utf-8")
    return tpl


if __name__ == "__main__":
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    quality = sys.argv[sys.argv.index("--quality") + 1] if "--quality" in sys.argv else "medium"
    if "--quality" in sys.argv:
        args.remove(quality)
    out, style = Path(args[0]), args[1]
    ref = Path(args[2]).read_bytes() if len(args) > 2 else None
    print("image calls so far:", image_call_count())
    tpl = build(out, style, ref, quality)
    print(json.dumps(tpl, ensure_ascii=False, indent=2))
    print("timings:", (out / "timings.json").read_text())
    print("image calls so far:", image_call_count())
