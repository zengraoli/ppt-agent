"""create_template: build a new template from a style description and/or a reference image (task doc 8.2 / T3)."""
from ..models import File
from ..services.template_gen import generate_template
from .tools import ToolContext, obj, tool

LABELS = {"spec": "提炼风格", "cover": "绘制封面背景", "section": "绘制章节页背景", "content": "绘制内容页背景"}


@tool("create_template", "按风格描述或用户上传的参考图（图片，或当作模板的 PDF）生成一套新模板（三张无字背景 + 配色 + 字体），自动存进模板库，约 1–2 分钟。"
      "只学风格，不照抄参考图里的文字和 logo。返回 template_id；之后在大纲里用它，或对已有 PPT 调用 set_deck_style 换上。",
      obj({"style_text": {"type": "string", "description": "风格描述（中文即可）"},
           "reference_file_id": {"type": "string", "description": "参考的 file_id：模板截图，或当作模板参考的 PDF"},
           "pages": {"type": "string", "description": "参考是 PDF 时用哪几页，如 1,3,6；第一页是主要参考（通常选封面），最多 4 页，不填为第 1 页"},
           "name": {"type": "string", "description": "模板名，可不填"}}),
      lambda a, c: "按参考图生成模板" if a.get("reference_file_id") else "生成新模板")
def create_template(ctx: ToolContext, args: dict):
    ref, extra = None, []
    if args.get("reference_file_id"):
        from pathlib import Path
        from ..services import file_parts as fp
        f = ctx.db.get(File, args["reference_file_id"])
        if f is None or f.conversation_id != ctx.conv.id or f.status != "ready":
            return {"error": "没有这个参考文件"}
        if f.kind == "image":
            ref = open(f.path, "rb").read()
        elif fp.is_pdf(f):  # render the chosen PDF pages (pypdfium2); the image model needs pictures, not a PDF
            try:
                pages = fp.parse_pages(args.get("pages") or "1", fp.pdf_page_count(Path(f.path)))[:4]
                imgs = fp.render_pages(Path(f.path), pages)
            except fp.PartError as e:
                return {"error": str(e)}
            ref, extra = imgs[0], imgs[1:]
        else:
            return {"error": "参考只能是图片或 PDF；PPTX 模板请用 import_template"}
    if not ref and not (args.get("style_text") or "").strip():
        return {"error": "需要风格描述或参考图"}

    def progress(step, label, state):
        if state == "start" and step in LABELS:
            ctx.emit("tool_start", {"name": "create_template", "label": LABELS[step]})
        elif state == "done" and step in LABELS:
            ctx.emit("tool_end", {"name": "create_template", "label": LABELS[step], "ok": True})

    t = generate_template(ctx.db, args.get("style_text") or "", ref, args.get("name"), ctx.conv.id, progress, extra_refs=extra)
    ctx.conv.template_id = t["id"]
    ctx.db.commit()
    ctx.emit("template_created", {"template_id": t["id"]})
    return {"template_id": t["id"], "name": t["name"], "style_brief": t["style_brief"], "fonts": t["fonts"],
            "note": "已存进模板库，并设为这个对话的模板"}


IMPORT_LABELS = {"read": "读取模板文件", "classify": "识别页面类型", "extract": "提取部件", "preview": "生成预览"}


@tool("import_template", "把用户上传的 PPTX 模板导入模板库：取它的背景、外框、标题框、装饰图、配色，字体换成开源字体；"
      "不复刻模板里每一页的图示。导入后设为这个对话的模板，返回 template_id。",
      obj({"file_id": {"type": "string", "description": "用户上传的 .pptx 的 file_id"},
           "name": {"type": "string", "description": "模板名，可不填"}}, ["file_id"]),
      "导入 PPTX 模板")
def import_template(ctx: ToolContext, args: dict):
    from pathlib import Path
    from ..services.template_build import import_pptx
    from ..services.template_import import ImportProblem
    f = ctx.db.get(File, args.get("file_id", ""))
    if f is None or f.conversation_id != ctx.conv.id or not f.name.lower().endswith(".pptx"):
        return {"error": "没有这个 PPTX 文件"}

    def progress(step, label, state):
        if step in IMPORT_LABELS:
            ctx.emit("tool_start" if state == "start" else "tool_end",
                     {"name": "import_template", "label": IMPORT_LABELS[step], **({"ok": True} if state == "done" else {})})
    try:
        r = import_pptx(ctx.db, Path(f.path), f.name, args.get("name"), progress=progress, conversation_id=ctx.conv.id)
    except ImportProblem as e:
        return {"error": str(e)}
    t, rep = r["template"], r["report"]
    ctx.conv.template_id = t["id"]
    ctx.db.commit()
    ctx.emit("template_created", {"template_id": t["id"]})
    return {"template_id": t["id"], "name": t["name"], "style_brief": t["style_brief"], "fonts": t["fonts"],
            "pages": rep["pages"], "font_map": rep["font_map"], "notes": rep["notes"],
            "note": ("这个文件之前导入过，直接用了原来的模板，" if rep.get("reused") else "已存进模板库，")
            + "并设为这个对话的模板。出大纲时 template_id 填它。"}
