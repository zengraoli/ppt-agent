"""Clarify / outline tools: ask_user, list_templates, propose_outline."""
import json

from sqlalchemy import select

from ..models import File
from ..schemas.content import LAYOUTS
from ..services import templates as tpl
from ..store import add_message
from .tools import ToolContext, obj, tool

QUESTION = obj({
    "id": {"type": "string"},
    "question": {"type": "string"},
    "options": {"type": "array", "items": obj({"label": {"type": "string"}, "value": {"type": "string"}}, ["label", "value"])},
    "default": {"type": "string", "description": "默认选项的 value"},
    "allow_custom": {"type": "boolean"},
}, ["id", "question", "options", "default"])

OUTLINE_SLIDE = obj({
    "title": {"type": "string", "description": "结论式标题：主题：结论，或一句完整的判断；不用问句和“概述/背景”这类空标题"},
    "layout": {"type": "string", "enum": LAYOUTS, "description": "建议版式"},
    "points": {"type": "array", "items": {"type": "string"}, "description": "内容页 3–5 条具体要点（带事实、数字、例子或对比）；封面、目录、章节页、结束页可以为空"},
    "visual": {"type": "string", "description": "需要配图时写明配什么图"},
}, ["title"])

OUTLINE = obj({
    "title": {"type": "string"},
    "audience": {"type": "string", "description": "给谁听"},
    "goal": {"type": "string", "description": "听完要记住什么，一句话"},
    "storyline": {"type": "string", "description": "一句话主线"},
    "page_count": {"type": "integer"},
    "template_id": {"type": "string"},
    "image_mode": {"type": "string", "enum": ["ai", "news", "none", "user"]},
    "sources": {"type": "array", "items": obj({"title": {"type": "string"}, "url": {"type": "string"}, "site_name": {"type": "string"}}, ["title"]),
                "description": "出大纲时实际用到的来源（搜索或用户资料），最多 8 条"},
    "sections": {"type": "array", "items": obj({
        "title": {"type": "string", "description": "章节名；封面、目录、结束页所在的组可以留空"},
        "slides": {"type": "array", "items": OUTLINE_SLIDE},
    }, ["title", "slides"])},
}, ["title", "audience", "goal", "storyline", "page_count", "template_id", "image_mode", "sections"])


def clean_outline(o: dict) -> dict:
    """Drop unknown layouts; de-duplicate sources and keep at most 8."""
    for sec in o.get("sections") or []:
        for sl in sec.get("slides") or []:
            if sl.get("layout") not in LAYOUTS:
                sl.pop("layout", None)
    seen, srcs = set(), []
    for src in o.get("sources") or []:
        if not isinstance(src, dict) or not (src.get("title") or src.get("url")):
            continue
        key = (src.get("url") or "").strip().rstrip("/") or src.get("title", "").strip()
        if key in seen:
            continue
        seen.add(key)
        srcs.append(src)
    if srcs:
        o["sources"] = srcs[:8]
    else:
        o.pop("sources", None)
    return o


def user_images(ctx: ToolContext) -> list[File]:
    rows = ctx.db.scalars(select(File).where(File.conversation_id == ctx.conv.id, File.kind == "image", File.status == "ready"))
    return [f for f in rows if f.role != "template_ref"]


def _can_ask(ctx: ToolContext) -> bool:
    return not ctx.conv.asked and not ctx.conv.outline_json and not ctx.conv.deck_id


@tool("ask_user", "向用户提问以澄清要求。整个对话在大纲确认前只能用一次，最多 3 题，每题 2–4 个选项并给默认值。调用后本轮结束。",
      obj({"intro": {"type": "string", "description": "提问前的一句话，例如：开始前确认三件事。"},
           "questions": {"type": "array", "items": QUESTION, "maxItems": 3}}, ["questions"]),
      "提问", terminal=True, available=_can_ask)
def ask_user(ctx: ToolContext, args: dict):
    qs = (args.get("questions") or [])[:3]
    for i, q in enumerate(qs):
        q.setdefault("id", f"q{i + 1}")
        q["options"] = q.get("options", [])[:4]
        if q.get("default") not in {o["value"] for o in q["options"]} and q["options"]:
            q["default"] = q["options"][0]["value"]
    m = add_message(ctx.db, ctx.conv.id, "assistant", "questions", {"questions": qs, "intro": args.get("intro") or ""})
    ctx.conv.asked = 1
    ctx.conv.stage = "clarify"
    ctx.db.commit()
    ctx.emit("questions", {"message_id": m.id, "questions": qs})
    return "问题已展示给用户，等待用户回答。本轮到此结束。"


@tool("list_templates", "列出模板库里的模板（id、名称、风格说明）。", obj({}), "查看模板库")
def list_templates(ctx: ToolContext, args: dict):
    return [{"id": t["id"], "name": t["name"], "style_brief": t["style_brief"], "fonts": t["fonts"]} for t in tpl.list_all(ctx.db)]


@tool("propose_outline", "给出大纲卡片让用户确认。调用后本轮结束，用户确认（可能修改）后才能生成。",
      obj({"outline": OUTLINE}, ["outline"]), "规划大纲", terminal=True, available=lambda ctx: not ctx.conv.deck_id)
def propose_outline(ctx: ToolContext, args: dict):
    o = clean_outline(args["outline"])
    if not o.get("template_id") or (o["template_id"] != tpl.PLAIN_ID and tpl.template_dir(o["template_id"]) is None):
        o["template_id"] = ctx.conv.template_id or tpl.PLAIN_ID
    o["has_user_images"] = bool(user_images(ctx))
    if o["has_user_images"] and not o.get("image_mode"):
        o["image_mode"] = "user"
    o["page_count"] = sum(len(s.get("slides", [])) for s in o.get("sections", []))
    m = add_message(ctx.db, ctx.conv.id, "assistant", "outline", {"outline": o})
    ctx.conv.stage = "outline"
    ctx.db.commit()
    ctx.emit("outline", {"message_id": m.id, "outline": o})
    return "大纲已展示给用户，等待确认。本轮到此结束。" + json.dumps({"page_count": o["page_count"]})
