"""create_template: build a new template from a style description and/or a reference image (task doc 8.2 / T3)."""
from ..models import File
from ..services.template_gen import generate_template
from .tools import ToolContext, obj, tool

LABELS = {"spec": "提炼风格", "cover": "绘制封面背景", "section": "绘制章节页背景", "content": "绘制内容页背景"}


@tool("create_template", "按风格描述或用户上传的参考图生成一套新模板（三张无字背景 + 配色 + 字体），自动存进模板库，约 1–2 分钟。"
      "只学风格，不照抄参考图里的文字和 logo。返回 template_id；之后在大纲里用它，或对已有 PPT 调用 set_deck_style 换上。",
      obj({"style_text": {"type": "string", "description": "风格描述（中文即可）"},
           "reference_file_id": {"type": "string", "description": "参考图的 file_id（用户上传的模板截图）"},
           "name": {"type": "string", "description": "模板名，可不填"}}),
      lambda a, c: "按参考图生成模板" if a.get("reference_file_id") else "生成新模板")
def create_template(ctx: ToolContext, args: dict):
    ref = None
    if args.get("reference_file_id"):
        f = ctx.db.get(File, args["reference_file_id"])
        if f is None or f.conversation_id != ctx.conv.id or f.kind != "image":
            return {"error": "没有这张参考图"}
        ref = open(f.path, "rb").read()
    if not ref and not (args.get("style_text") or "").strip():
        return {"error": "需要风格描述或参考图"}

    def progress(step, label, state):
        if state == "start" and step in LABELS:
            ctx.emit("tool_start", {"name": "create_template", "label": LABELS[step]})
        elif state == "done" and step in LABELS:
            ctx.emit("tool_end", {"name": "create_template", "label": LABELS[step], "ok": True})

    t = generate_template(ctx.db, args.get("style_text") or "", ref, args.get("name"), ctx.conv.id, progress)
    ctx.conv.template_id = t["id"]
    ctx.db.commit()
    ctx.emit("template_created", {"template_id": t["id"]})
    return {"template_id": t["id"], "name": t["name"], "style_brief": t["style_brief"], "fonts": t["fonts"],
            "note": "已存进模板库，并设为这个对话的模板"}
