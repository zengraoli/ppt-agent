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


def earlier_news_images(ctx: ToolContext) -> int | None:
    """Pictures found by an earlier find_news_images call since the last outline approval (None = not called yet)."""
    import json
    from sqlalchemy import select
    from ..models import Message
    msgs = list(ctx.db.scalars(select(Message).where(Message.conversation_id == ctx.conv.id).order_by(Message.seq)))
    start = max((m.seq for m in msgs if m.kind == "outline_approval"), default=0)
    for m in msgs:
        if m.seq > start and m.kind == "tool_result" and m.content.get("name") == "find_news_images":
            try:
                return len(json.loads(m.content.get("output") or "{}").get("images") or [])
            except ValueError:
                return 0
    return None


@tool("find_news_images", "从同主题的国内新闻和设计类网页里找可用的图片（会自动挑选并写说明，约 1 分钟）。一份 PPT 只调用一次。返回 asset_id 列表，图源会在页面上标注。",
      obj({"topic": {"type": "string", "description": "搜索主题，中文、简短（例如“坎伯兰公园 景观设计”），不要堆网站名"},
           "count": {"type": "integer", "description": "需要几张（= 适合配图的页数），默认 6，最多 10"},
           "foreign": {"type": "boolean", "description": "用户明确要国外来源时才设为 true；默认只用国内网站（快）"}}, ["topic"]),
      lambda a, c: f"从新闻里找图：{a.get('topic', '')}", available=_ready)
def find_news_images(ctx: ToolContext, args: dict):
    prev = earlier_news_images(ctx)
    if prev is not None:  # once per deck: a second round costs minutes and rarely finds better pictures
        return {"images": [], "note": f"这份 PPT 已经找过一次新闻图片（{prev} 张），不再重复找；图不够的页面用其他版式或不配图"}
    found = find_news(ctx.db, args["topic"], int(args.get("count") or 6), ctx.cancelled, bool(args.get("foreign")))
    if not found:
        return {"images": [], "note": "没有找到合适的图片，可以换个主题词再试，或改为不配图"}
    return {"images": found}
