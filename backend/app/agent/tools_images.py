"""Illustration tools: generate_image (AI), find_news_images (news pages)."""
from sqlalchemy import func, select

from ..config import get_settings
from ..models import Message
from ..services.assets import asset_url, save_asset
from ..services.news_images import find_news_images as find_news
from ..services.openai_client import generate_image as gen
from .tools import ToolContext, obj, tool

SIZES = {"16:9": "1536x864", "4:3": "1280x960", "1:1": "1024x1024", "3:4": "960x1280"}
PER_CONVERSATION = 8


def image_calls_total() -> int:
    p = get_settings().data_path / "image_calls.jsonl"
    return sum(1 for _ in p.open(encoding="utf-8")) if p.exists() else 0


def _ready(ctx: ToolContext) -> bool:
    return bool(ctx.conv.outline_json or ctx.conv.deck_id)


@tool("generate_image", "用 AI 生成一张配图（不含文字的插画或照片风格图）。返回 asset_id，写页面时放进 image.asset_id。",
      obj({"prompt": {"type": "string", "description": "画面描述（中文或英文），说明主体、风格、色调；不要要求图里出现文字"},
           "aspect": {"type": "string", "enum": list(SIZES), "description": "默认 16:9"}}, ["prompt"]),
      lambda a, c: f"生成配图：{a.get('prompt', '')[:20]}", available=_ready)
def generate_image(ctx: ToolContext, args: dict):
    used = ctx.db.scalar(select(func.count()).select_from(Message).where(
        Message.conversation_id == ctx.conv.id, Message.kind == "tool_result", Message.content_json.like('%"name": "generate_image"%'))) or 0
    if used >= PER_CONVERSATION:
        return {"error": f"这个对话已经生成了 {used} 张图，达到上限，请复用已有图片或不配图"}
    limit = get_settings().image_call_limit
    if limit and image_calls_total() >= limit:
        return {"error": "图像生成次数已达到本机设置的上限（IMAGE_CALL_LIMIT），请不配图或使用其他图片"}
    aspect = args.get("aspect") or "16:9"
    prompt = args["prompt"] + "\nNo text, letters, numbers, logos or watermarks in the image."
    png = gen(prompt, fast=True, size=SIZES.get(aspect, SIZES["16:9"]), purpose=f"slide_image:{ctx.conv.id}")
    a = save_asset(ctx.db, png, "generated_image", source={"generator": "ai"}, prompt=args["prompt"])
    return {"asset_id": a.id, "width": a.width, "height": a.height, "url": asset_url(a)}


@tool("find_news_images", "从同主题的新闻和文章网页里找可用的图片（会自动挑选并写说明）。返回 asset_id 列表，图源会在页面上标注。",
      obj({"topic": {"type": "string", "description": "搜索主题，越具体越好"}, "count": {"type": "integer", "description": "需要几张（= 适合配图的页数），默认 6，最多 10"}}, ["topic"]),
      lambda a, c: f"从新闻里找图：{a.get('topic', '')}", available=_ready)
def find_news_images(ctx: ToolContext, args: dict):
    found = find_news(ctx.db, args["topic"], int(args.get("count") or 6), ctx.cancelled)
    if not found:
        return {"images": [], "note": "没有找到合适的图片，可以换个主题词再试，或改为不配图"}
    return {"images": found}
