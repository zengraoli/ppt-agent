"""Deck generation and modification tools (task doc 9.2 / 9.3)."""
import json

from ..layout.engine import layout_slide, section_indices, theme_for
from ..models import Asset, Conversation, DeckVersion, new_id
from ..schemas.content import SLIDE_CONTENT_SCHEMA, too_little, validate
from ..services import deck_ops
from ..services.assets import asset_url
from ..services.fonts import families, manifest
from ..services.templates import PLAIN_ID, load_template, template_dir
from ..store import add_message
from .tools import ToolContext, obj, tool


def images_for(ctx: ToolContext, contents: list[dict]) -> dict:
    ids = {(c.get("image") or {}).get("asset_id") for c in contents} - {None, ""}
    out = {}
    for aid in ids:
        a = ctx.db.get(Asset, aid)
        if a:
            out[aid] = {"url": asset_url(a), "width": a.width, "height": a.height,
                        **({"source": json.loads(a.source_json)} if a.kind == "news_image" and a.source_json else {})}
    return out


def known_asset_ids(ctx: ToolContext, contents: list[dict]) -> set[str]:
    return set(images_for(ctx, contents))


def load_deck(ctx: ToolContext) -> dict:
    return deck_ops.current(ctx.db, ctx.conv.deck_id)[2]


def template_of(deck: dict) -> dict:
    return load_template(deck.get("template_id"))


def commit(ctx: ToolContext, deck: dict, label: str, changed: list[str]) -> None:
    """One agent version per turn: the first change creates it, later changes in the same turn update it."""
    deck_ops.renumber(deck)
    tv = getattr(ctx, "turn_version", None)
    v = ctx.db.get(DeckVersion, tv) if tv else None
    if v is not None and v.deck_id == deck["id"]:
        deck["id"] = v.deck_id
        v.deck_json = json.dumps(deck, ensure_ascii=False)
        if label not in v.label:
            v.label = (v.label + "；" + label)[:120]
        ctx.db.commit()
    else:
        v = deck_ops.add_version(ctx.db, deck["id"], deck, "agent", label)
        ctx.turn_version = v.id
    ctx.emit("deck_updated", {"deck_id": deck["id"], "version_id": v.id, "changed_slide_ids": changed})


def relayout(ctx: ToolContext, deck: dict, content: dict, slide_id: str, index: int) -> dict:
    contents = [s.get("content") or {} for s in deck["slides"]]
    if index < len(contents):
        contents[index] = content
    else:
        contents.append(content)
    sec = section_indices(contents)[min(index, len(contents) - 1)]
    t = template_of(deck)
    return layout_slide(content, t, deck["theme"], images_for(ctx, [content]), sec, slide_id, page_index=index + 1)


def find(deck: dict, slide_id: str) -> int:
    for i, s in enumerate(deck["slides"]):
        if s["id"] == slide_id:
            return i
    raise ValueError(f"没有 slide_id={slide_id} 的页面")


def overflow_note(slides: list[tuple[int, dict]]) -> str | None:
    bad = [f"第 {i + 1} 页（slide_id={s['id']}，{s['layout']}）" for i, s in slides if s.get("overflow")]
    if not bad:
        return None
    return "以下页面文字放不下：" + "、".join(bad) + "。请用 update_slide 缩短这些页的文字（减少条数或每条字数）后重新提交。"


def thin_note(slides: list[tuple[int, dict]]) -> str | None:
    """Content pages with too little text; each page is reminded at most once (flag kept on the slide)."""
    bad = []
    for i, s in slides:
        n = too_little(s.get("content") or {})
        if n is not None and not s.get("thin_noted"):
            s["thin_noted"] = True
            bad.append(f"第 {i + 1} 页（slide_id={s['id']}，{n} 字）")
    if not bad:
        return None
    return ("以下页面内容太少：" + "、".join(bad) + "。用 update_slide 补充具体的事实、数字或例子（标题之外至少 90 字），"
            "或者改用 statement 版式。")


def _outline_ready(ctx: ToolContext) -> bool:
    return bool(ctx.conv.outline_json)


@tool("write_slides", "大纲确认后，一次性写出整份 PPT 每一页的内容（SlideContent 数组）。后端负责排版并逐页展示。",
      obj({"title": {"type": "string", "description": "PPT 标题"}, "slides": {"type": "array", "items": SLIDE_CONTENT_SCHEMA}}, ["slides"]),
      lambda a, c: f"生成 {len(a.get('slides') or [])} 页 PPT", available=_outline_ready)
def write_slides(ctx: ToolContext, args: dict):
    contents = args.get("slides") or []
    if not contents:
        return {"error": "slides 是空的"}
    assets = known_asset_ids(ctx, contents)
    problems = [{"page": i + 1, "problems": p} for i, c in enumerate(contents) if (p := validate(c, assets))]
    if problems:  # hard problems only; overflow and "too little" are reported after saving
        return {"error": "有页面不符合要求，整份没有保存。请修改后重新调用 write_slides。", "problems": problems}
    conv: Conversation = ctx.conv
    outline = Conversation.loads(conv.outline_json) or {}
    tid = conv.template_id or outline.get("template_id") or PLAIN_ID
    if tid != PLAIN_ID and template_dir(tid) is None:
        tid = PLAIN_ID
    t = load_template(tid)
    old = load_deck(ctx) if conv.deck_id else None
    theme = old["theme"] if old and old.get("template_id") == tid else theme_for(t)
    deck_id = conv.deck_id or new_id()
    title = args.get("title") or outline.get("title") or conv.title
    images = images_for(ctx, contents)
    sec = section_indices(contents)
    slides = []
    meta = {"title": title, "template_id": tid, "theme": theme}
    for i, c in enumerate(contents):
        if ctx.cancelled():
            return {"error": "用户已停止"}
        s = layout_slide(c, t, theme, images, sec[i], page_index=i + 1)
        slides.append(s)
        ctx.emit("slide_ready", {"deck_id": deck_id, "index": i, "slide": s, **({"deck": {"id": deck_id, **meta}} if i == 0 else {})})
    deck = {"id": deck_id, **meta, "slides": slides}
    thin = thin_note(list(enumerate(slides)))
    if conv.deck_id:
        commit(ctx, deck, f"重新生成 {len(slides)} 页", [s["id"] for s in slides])
    else:
        deck_ops.create_deck(ctx.db, conv, deck, label=f"agent 生成 {len(slides)} 页")
        ctx.emit("deck_updated", {"deck_id": deck_id, "version_id": None, "changed_slide_ids": [s["id"] for s in slides]})
    conv.stage = "ready"
    conv.template_id = tid
    ctx.db.commit()
    add_message(ctx.db, conv.id, "assistant", "deck_card", {"deck_id": deck_id, "title": title, "pages": len(slides)})
    out = {"ok": True, "deck_id": deck_id, "pages": len(slides),
           "slides": [{"index": i + 1, "slide_id": s["id"], "layout": s["layout"]} for i, s in enumerate(slides)]}
    note = overflow_note(list(enumerate(slides)))
    if note:
        out["overflow"] = note
    if thin:
        out["too_little"] = thin
    return out


def _has_deck(ctx: ToolContext) -> bool:
    return bool(ctx.conv.deck_id)


@tool("get_deck", "查看当前 PPT 每页的 slide_id、页码、版式和标题。", obj({}), "查看 PPT", available=_has_deck)
def get_deck(ctx: ToolContext, args: dict):
    d = load_deck(ctx)
    return {"title": d["title"], "template_id": d.get("template_id"), "fonts": d["theme"]["fonts"],
            "slides": [{"index": i + 1, "slide_id": s["id"], "layout": s["layout"], "title": (s.get("content") or {}).get("title", "")}
                       for i, s in enumerate(d["slides"])]}


def element_summary(e: dict) -> dict:
    out = {"id": e["id"], "type": e["type"], "role": e.get("role"), "box": [e["x"], e["y"], e["w"], e["h"]]}
    if e.get("text"):
        t = e["text"]
        out.update(text=[p["text"] for p in t["paragraphs"]], font=t["font"], size=t["size"], color=t["color"], bold=t.get("bold", False))
    if e.get("image"):
        out.update(image=e["image"].get("asset_id") or e["image"]["src"])
    return out


@tool("get_slide", "查看一页的语义内容 content 和元素列表（id、角色、位置、文字、图片）。", obj({"slide_id": {"type": "string"}}, ["slide_id"]),
      lambda a, c: "查看页面", available=_has_deck)
def get_slide(ctx: ToolContext, args: dict):
    d = load_deck(ctx)
    i = find(d, args["slide_id"])
    s = d["slides"][i]
    return {"index": i + 1, "slide_id": s["id"], "layout": s["layout"], "content": s.get("content"), "notes": s.get("notes"),
            "elements": [element_summary(e) for e in s["elements"]]}


def _page_label(ctx, a, verb):
    try:
        return f"{verb}第 {find(load_deck(ctx), a.get('slide_id', '')) + 1} 页"
    except Exception:  # noqa: BLE001
        return f"{verb}页面"


@tool("update_slide", "用新的完整 content 重新排版一页（首选的修改方式）。content 要包含这一页全部内容和 notes。",
      obj({"slide_id": {"type": "string"}, "content": SLIDE_CONTENT_SCHEMA}, ["slide_id", "content"]),
      lambda a, c: _page_label(c, a, "修改"), available=_has_deck)
def update_slide(ctx: ToolContext, args: dict):
    d = load_deck(ctx)
    i = find(d, args["slide_id"])
    content = args["content"]
    errs = validate(content, known_asset_ids(ctx, [content]))
    if errs:
        return {"error": "内容不符合要求：" + "；".join(errs)}
    s = relayout(ctx, d, content, args["slide_id"], i)
    if d["slides"][i].get("thin_noted"):
        s["thin_noted"] = True
    d["slides"][i] = s
    thin = thin_note([(i, s)])
    commit(ctx, d, f"修改第 {i + 1} 页", [s["id"]])
    out = {"ok": True, "index": i + 1, "slide_id": s["id"]}
    if s.get("overflow"):
        out["overflow"] = overflow_note([(i, s)])
    if thin:
        out["too_little"] = thin
    return out


PATCH_OPS = {"type": "array", "items": {"type": "object", "properties": {
    "op": {"type": "string", "enum": ["set_text", "set_style", "set_box", "replace_image", "delete_element", "set_notes"]},
    "element_id": {"type": "string"},
    "paragraphs": {"type": "array", "items": {"type": "string"}},
    "font": {"type": "string"}, "size": {"type": "number"}, "color": {"type": "string"}, "bold": {"type": "boolean"},
    "align": {"type": "string", "enum": ["left", "center", "right"]},
    "x": {"type": "number"}, "y": {"type": "number"}, "w": {"type": "number"}, "h": {"type": "number"},
    "asset_id": {"type": "string"}, "text": {"type": "string"}}, "required": ["op"]}}


def resolve_family(name: str | None) -> str | None:
    if not name:
        return None
    if name in families():
        return name
    for f in manifest():
        if f["display_name"] == name or f["family"].lower() == name.lower():
            return f["family"]
    return None


@tool("patch_elements", "元素级微调：set_text / set_style / set_box / replace_image / delete_element / set_notes。",
      obj({"slide_id": {"type": "string"}, "ops": PATCH_OPS}, ["slide_id", "ops"]),
      lambda a, c: _page_label(c, a, "调整"), available=_has_deck)
def patch_elements(ctx: ToolContext, args: dict):
    d = load_deck(ctx)
    i = find(d, args["slide_id"])
    s = d["slides"][i]
    els = {e["id"]: e for e in s["elements"]}
    done, errors = [], []
    for op in args.get("ops") or []:
        kind, eid = op.get("op"), op.get("element_id")
        if kind == "set_notes":
            s["notes"] = op.get("text", "")
            if s.get("content") is not None:
                s["content"]["notes"] = s["notes"]
            done.append(kind)
            continue
        e = els.get(eid)
        if e is None:
            errors.append(f"{kind}: 没有元素 {eid}")
            continue
        if kind == "set_text" and e.get("text"):
            bullet = any(p.get("bullet") for p in e["text"]["paragraphs"])
            e["text"]["paragraphs"] = [{"text": t, "bullet": bullet} for t in op.get("paragraphs") or [op.get("text", "")]]
        elif kind == "set_style" and e.get("text"):
            if op.get("font"):
                fam = resolve_family(op["font"])
                if fam is None:
                    errors.append(f"字体 {op['font']} 不在字体库里")
                else:
                    e["text"]["font"] = fam
            for k in ("size", "color", "bold", "align"):
                if op.get(k) is not None:
                    e["text"][k] = op[k]
        elif kind == "set_box":
            for k in ("x", "y", "w", "h"):
                if op.get(k) is not None:
                    e[k] = round(op[k])
        elif kind == "replace_image" and e.get("image"):
            a = ctx.db.get(Asset, op.get("asset_id", ""))
            if a is None:
                errors.append(f"图片 {op.get('asset_id')} 不存在")
                continue
            e["image"].update(src=asset_url(a), asset_id=a.id)
            e["image"].pop("source", None)
            if a.kind == "news_image" and a.source_json:
                e["image"]["source"] = json.loads(a.source_json)
        elif kind == "delete_element":
            s["elements"] = [x for x in s["elements"] if x["id"] != eid]
        else:
            errors.append(f"{kind} 不适用于元素 {eid}")
            continue
        done.append(kind)
    if done:
        commit(ctx, d, f"调整第 {i + 1} 页", [s["id"]])
    return {"ok": not errors, "applied": done, **({"errors": errors} if errors else {})}


@tool("add_slide", "在某页之后插入新的一页（after_slide_id 为空时插到最前面）。",
      obj({"after_slide_id": {"type": "string"}, "content": SLIDE_CONTENT_SCHEMA}, ["content"]),
      "新增页面", available=_has_deck)
def add_slide(ctx: ToolContext, args: dict):
    d = load_deck(ctx)
    content = args["content"]
    errs = validate(content, known_asset_ids(ctx, [content]))
    if errs:
        return {"error": "内容不符合要求：" + "；".join(errs)}
    idx = find(d, args["after_slide_id"]) + 1 if args.get("after_slide_id") else 0
    d["slides"].insert(idx, {"id": "tmp", "content": content, "layout": content["layout"], "elements": [], "background": {}, "notes": ""})
    s = relayout(ctx, d, content, new_id()[:10], idx)
    d["slides"][idx] = s
    commit(ctx, d, f"新增第 {idx + 1} 页", [s["id"]])
    return {"ok": True, "index": idx + 1, "slide_id": s["id"], **({"overflow": overflow_note([(idx, s)])} if s.get("overflow") else {})}


@tool("delete_slide", "删除一页。", obj({"slide_id": {"type": "string"}}, ["slide_id"]), lambda a, c: _page_label(c, a, "删除"), available=_has_deck)
def delete_slide(ctx: ToolContext, args: dict):
    d = load_deck(ctx)
    i = find(d, args["slide_id"])
    if len(d["slides"]) <= 1:
        return {"error": "至少要保留一页"}
    d["slides"].pop(i)
    commit(ctx, d, f"删除第 {i + 1} 页", [])
    return {"ok": True, "pages": len(d["slides"])}


@tool("move_slide", "把一页移动到第 to_index 页的位置（从 1 开始）。", obj({"slide_id": {"type": "string"}, "to_index": {"type": "integer"}}, ["slide_id", "to_index"]),
      lambda a, c: "调整页面顺序", available=_has_deck)
def move_slide(ctx: ToolContext, args: dict):
    d = load_deck(ctx)
    i = find(d, args["slide_id"])
    s = d["slides"].pop(i)
    to = max(0, min(len(d["slides"]), int(args["to_index"]) - 1))
    d["slides"].insert(to, s)
    commit(ctx, d, f"把第 {i + 1} 页移到第 {to + 1} 页", [s["id"]])
    return {"ok": True}


@tool("set_deck_style", "整份换模板或标题/正文字体，所有页面按各自 content 重新排版。",
      obj({"template_id": {"type": "string"}, "title_font": {"type": "string"}, "body_font": {"type": "string"}}),
      "调整整体风格", available=_has_deck)
def set_deck_style(ctx: ToolContext, args: dict):
    d = load_deck(ctx)
    tid = args.get("template_id") or d.get("template_id") or PLAIN_ID
    if tid != PLAIN_ID and template_dir(tid) is None:
        return {"error": f"模板 {tid} 不存在"}
    t = load_template(tid)
    tf, bf = resolve_family(args.get("title_font")), resolve_family(args.get("body_font"))
    if (args.get("title_font") and not tf) or (args.get("body_font") and not bf):
        return {"error": "字体不在字体库里。可用：" + "、".join(sorted({f"{f['display_name']}({f['family']})" for f in manifest()}))}
    base = theme_for(t) if args.get("template_id") else d["theme"]
    theme = {"palette": dict(t["palette"]) if args.get("template_id") else base["palette"],
             "fonts": {"title": tf or base["fonts"]["title"], "body": bf or base["fonts"]["body"]}}
    contents = [s.get("content") or {} for s in d["slides"]]
    images = images_for(ctx, contents)
    sec = section_indices(contents)
    d["slides"] = [layout_slide(c, t, theme, images, sec[i], d["slides"][i]["id"], page_index=i + 1) for i, c in enumerate(contents)]
    d["template_id"], d["theme"] = tid, theme
    ctx.conv.template_id = tid
    commit(ctx, d, "调整整体风格", [s["id"] for s in d["slides"]])
    return {"ok": True, "template_id": tid, "fonts": theme["fonts"],
            **({"overflow": n} if (n := overflow_note(list(enumerate(d["slides"])))) else {})}
