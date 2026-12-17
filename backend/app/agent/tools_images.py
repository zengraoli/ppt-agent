"""Illustration tools: generate_image (AI), find_news_images (web pages; the name is kept, old conversations have it)."""
from sqlalchemy import func, select

from ..config import get_settings
from ..models import Message
from ..services.assets import asset_url, save_asset
from ..services.news_images import find_news_images as find_news
from ..services.openai_client import generate_image as gen
from .tools import ToolContext, obj, tool

SIZES = {"16:9": "1536x864", "4:3": "1280x960", "1:1": "1024x1024", "3:4": "960x1280"}
PER_CONVERSATION = 8
PER_DECK = 4  # AI pictures per generation (since the last outline approval), v0.3.1 round 7


def image_calls_total() -> int:
    p = get_settings().data_path / "image_calls.jsonl"
    return sum(1 for _ in p.open(encoding="utf-8")) if p.exists() else 0


def _ready(ctx: ToolContext) -> bool:
    return bool(ctx.conv.outline_json or ctx.conv.deck_id)


def _source_ready(source: str):
    """While generating, only the image sources picked on the outline card are offered; after the deck exists the user
    may ask for any kind of picture in a modification."""
    def ok(ctx: ToolContext) -> bool:
        from .tools_flow import conv_sources
        if ctx.conv.deck_id:
            return True
        src = conv_sources(ctx.conv.image_mode)
        return bool(ctx.conv.outline_json) and (src is None or source in src)
    return ok


def _since_approval(ctx: ToolContext, name: str) -> int:
    """Calls of a tool since the last outline approval."""
    start = ctx.db.scalar(select(func.max(Message.seq)).where(Message.conversation_id == ctx.conv.id, Message.kind == "outline_approval")) or 0
    return ctx.db.scalar(select(func.count()).select_from(Message).where(
        Message.conversation_id == ctx.conv.id, Message.seq > start, Message.kind == "tool_result",
        Message.content_json.like(f'%"name": "{name}"%'))) or 0


@tool("generate_image", "用 AI 生成一张配图（不含文字的插画或照片风格图）。返回 asset_id，写页面时放进 image.asset_id。",
      obj({"prompt": {"type": "string", "description": "画面描述（中文或英文），说明主体、风格、色调；不要要求图里出现文字"},
           "aspect": {"type": "string", "enum": list(SIZES), "description": "默认 16:9"}}, ["prompt"]),
      lambda a, c: f"生成配图：{a.get('prompt', '')[:20]}", available=_source_ready("ai"))
def generate_image(ctx: ToolContext, args: dict):
    if not ctx.conv.deck_id and _since_approval(ctx, "generate_image") >= PER_DECK:
        return {"error": f"这份 PPT 已经生成了 {PER_DECK} 张图，达到每份的上限；其余页面用别的图或不带图的版式"}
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
                out = json.loads(m.content.get("output") or "{}")
            except ValueError:
                return 0
            if isinstance(out, dict) and out.get("stopped"):  # stopped by the user: doesn't count as searched (15.2)
                continue
            return len((out or {}).get("images") or []) if isinstance(out, dict) else 0
    return None


@tool("find_news_images", "网上找图：搜索同主题的网页（新闻、官网、文档、设计网站，国内外都可以），自动挑图并写说明，约 1–1.5 分钟。"
      "一份 PPT 只调用一次。返回 asset_id 列表和每一步的统计，图源会在页面上标注。",
      obj({"topic": {"type": "string", "description": "搜索主题，简短，保留产品名、版本号、项目名、地名这类专名（例如“DeepSeek-V4.1 Flash 评测”），不要堆网站名"},
           "count": {"type": "integer", "description": "需要几张（= 还缺图的 photo / figure 页数），默认 6，最多 10"},
           "allow_figures": {"type": "boolean", "description": "待配图的页面里有 figure（图表、对比表、界面截图）时设为 true：与主题直接相关的官方图表、对比表、产品截图也可以选"}},
          ["topic"]),
      lambda a, c: f"网上找图：{a.get('topic', '')}", available=_source_ready("web"))
def find_news_images(ctx: ToolContext, args: dict):
    prev = earlier_news_images(ctx)
    if prev is not None:  # once per deck: a second round costs minutes and rarely finds better pictures
        return {"images": [], "note": f"这份 PPT 已经找过一次网上的图片（{prev} 张），不再重复找；图不够的页面用其他版式或不配图"}
    stats: dict = {}
    found = find_news(ctx.db, args["topic"], int(args.get("count") or 6), ctx.cancelled, bool(args.get("allow_figures")),
                      progress=lambda label: ctx.emit("tool_progress", {"name": "find_news_images", "label": label}), stats=stats)
    if ctx.cancelled():
        return {"images": [], "stopped": True, "note": "这次找图被停止，没有找完，不算找过；接着生成时如果还要网上的图，重新调用 find_news_images"}
    st = {"pages_found": stats.get("pages", 0), "candidates": stats.get("candidates", 0), "picked": len(found),
          "queries": stats.get("queries", []), "seconds": stats.get("seconds")}
    if not found:
        why = "没有下载到可用的候选图（网页打不开或图太小）" if not st["candidates"] else f"下载到 {st['candidates']} 张候选图，都被排除了（无关、广告、logo、带水印等）"
        return {"images": [], "stats": st, "note": f"没有找到合适的图片：搜到 {st['pages_found']} 个网页，{why}。缺图的页面换成不带图的版式"}
    return {"images": found, "stats": st}
