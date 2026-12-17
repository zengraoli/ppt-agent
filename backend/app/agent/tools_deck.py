"""Deck generation and modification tools (task doc 9.2 / 9.3)."""
import json

from ..layout import richtext
from ..layout import free as free_layout
from ..layout.engine import compose_free, free_frame, layout_slide, section_indices, theme_for
from ..models import Asset, Conversation, DeckVersion, new_id
from ..schemas.content import SLIDE_CONTENT_SCHEMA, split_problems, too_little, validate
from ..services import deck_ops
from ..services import free_design as fd
from ..services.assets import asset_url
from ..services.fonts import families, manifest
from ..services.templates import PLAIN_ID, deck_template, load_template, template_dir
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
    return deck_template(deck)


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


# ------------------------------------------------------------------------------------------------- HTML free design (v0.3.1)
def skill_snapshot(ctx: ToolContext) -> dict | None:
    return Conversation.loads(ctx.conv.skill_json) if getattr(ctx.conv, "skill_json", None) else None


def skill_design(ctx: ToolContext, deck: dict | None = None) -> dict | None:
    """What the mounted skill adds to style / design calls (v0.3.2 6.4, 6.6): {"notes", "sparse"}, or None without a skill.
    Notes come from the deck once it has them (deck.style.notes), else from the snapshot; sparse always from the snapshot."""
    from ..services import skills
    snap = skill_snapshot(ctx)
    if not snap:
        return None
    style = (deck or {}).get("style") or {}
    notes = style["notes"] if "notes" in style else skills.design_notes(snap)
    out = {"notes": notes, "sparse": skills.is_sparse(snap)}
    return out if out["notes"] or out["sparse"] else None


def thin_of(ctx: ToolContext, slides: list[tuple[int, dict]]) -> str | None:
    """"Too little content" reminder, off for a skill with density: sparse (v0.3.2 6.6)."""
    from ..services import skills
    return None if skills.is_sparse(skill_snapshot(ctx)) else thin_note(slides)


def is_html(deck: dict | None) -> bool:
    return bool(deck) and deck.get("gen_mode") == "html"


def html_pages(ctx: ToolContext, contents: list[dict], images: dict, tpl: dict, theme: dict, style_brief: str, ids: list[str],
               tool: str, on_ready=None, old: list[dict] | None = None, defer: set[int] | None = None,
               skill: dict | None = None) -> tuple[list[dict] | None, list[dict], int]:
    """Lay out every page with the engine (the fallback), design the pages free_frame() accepts, and hand pages to
    on_ready(index, slide) in page order as soon as they are final. old[i] (optional) is the page's current version: a
    model-designed page with the same design hint is edited in place. Pages in defer (short fields too long) get the engine
    page marked pending_design and no design call; update_slide designs them once fixed. Returns (slides or None when the
    user stopped, fallback list, number of model-designed pages)."""
    sec = section_indices(contents)
    fallbacks = [layout_slide(c, tpl, theme, images, sec[i], ids[i], page_index=i + 1) for i, c in enumerate(contents)]
    for i in defer or ():
        fallbacks[i]["pending_design"] = True
    frames, jobs = {}, []
    for i, c in enumerate(contents):
        if i in (defer or ()):
            continue
        fr = free_frame(c, tpl, theme, images, sec[i], i + 1)
        if fr is None:
            continue
        frames[i] = fr
        cur = None
        o = (old or [None] * len(contents))[i]
        if o and o.get("free") and (o.get("content") or {}).get("design") == c.get("design"):
            cur = free_layout.to_html(o["elements"], o["free"]["body"])
        jobs.append(fd.Job(i, c, fr, fd.page_images(c, images, tpl, theme), images, sec[i], current_html=cur))
    slides: list[dict | None] = [None if i in frames else fallbacks[i] for i in range(len(contents))]
    fallback: list[dict] = []
    state = {"next": 0, "done": 0}

    def flush():
        while state["next"] < len(slides) and slides[state["next"]] is not None:
            if on_ready:
                on_ready(state["next"], slides[state["next"]])
            state["next"] += 1

    def on_done(i: int, r: dict):
        state["done"] += 1
        if r.get("elements"):
            slides[i] = compose_free(frames[i], r["elements"], contents[i], ids[i])
        else:
            slides[i] = fallbacks[i]
            fallback.append({"page": i + 1, "slide_id": ids[i], "reason": r.get("reason") or "设计失败"})
        ctx.emit("tool_progress", {"name": tool, "label": f"正在设计 {state['done']} / {len(jobs)} 页"})
        flush()

    flush()
    if jobs:
        ctx.emit("tool_progress", {"name": tool, "label": f"正在设计 0 / {len(jobs)} 页"})
        fd.design_pages(jobs, style_brief, conv_id=ctx.conv.id, cancelled=ctx.cancelled, on_done=on_done,
                        **({"skill": skill} if skill else {}))
    if ctx.cancelled():
        return None, fallback, 0
    flush()
    fallback.sort(key=lambda f: f["page"])
    return slides, fallback, sum(1 for s in slides if s.get("free"))


def design_one(ctx: ToolContext, deck: dict, content: dict, slide_id: str, index: int, old: dict | None) -> tuple[dict, str | None]:
    """One page of an HTML deck: model design when possible, else the engine page. Returns (slide, fallback reason)."""
    contents = [s.get("content") or {} for s in deck["slides"]]
    contents[index] = content
    sec = section_indices(contents)[index]
    tpl, images = template_of(deck), images_for(ctx, [content])
    fr = free_frame(content, tpl, deck["theme"], images, sec, index + 1)
    fb = layout_slide(content, tpl, deck["theme"], images, sec, slide_id, page_index=index + 1)
    if fr is None:
        return fb, None
    cur = None
    if old and old.get("free") and (old.get("content") or {}).get("design") == content.get("design"):
        cur = free_layout.to_html(old["elements"], old["free"]["body"])
    cover = next((s for s in deck["slides"] if s.get("layout") == "cover" and s.get("free")), None)
    ref = free_layout.to_html(cover["elements"], cover["free"]["body"]) if (cover and fr["kind"] == "full" and content.get("layout") != "cover") else None
    job = fd.Job(index, content, fr, fd.page_images(content, images, tpl, deck["theme"]), images, sec, current_html=cur)
    sk = skill_design(ctx, deck)
    r = fd.design_pages([job], (deck.get("style") or {}).get("brief", ""), conv_id=ctx.conv.id, cancelled=ctx.cancelled, cover_html=ref,
                        **({"skill": sk} if sk else {}))[index]
    if r.get("elements"):
        return compose_free(fr, r["elements"], content, slide_id), None
    return fb, r.get("reason") or "设计失败"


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
    checked = [split_problems(validate(c, assets)) for c in contents]
    problems = [{"page": i + 1, "problems": hard} for i, (hard, _) in enumerate(checked) if hard]
    if problems:  # hard problems only (missing fields, unknown layout, missing picture ...); the rest is reported after saving
        return {"error": "有页面不符合要求，整份没有保存。请修改后重新调用 write_slides。", "problems": problems}
    too_long = {i: long for i, (_, long) in enumerate(checked) if long}  # short fields over the limit: saved, fixed afterwards (round 8)
    conv: Conversation = ctx.conv
    outline = Conversation.loads(conv.outline_json) or {}
    if (conv.gen_mode or "template") == "html":
        return write_slides_html(ctx, args, contents, outline, too_long)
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
    thin = thin_of(ctx, list(enumerate(slides)))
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
    if too_long:
        out["too_long"] = too_long_note(slides, too_long, html=False)
    return out


def too_long_note(slides: list[dict], too_long: dict[int, list[str]], html: bool) -> dict:
    """Pages saved with a short field over its limit, for the agent to fix with update_slide only on these pages."""
    pages = [{"page": i + 1, "slide_id": slides[i]["id"], "problems": list(p)} for i, p in sorted(too_long.items())]
    hint = "以下页面有字段超长，已经照常保存。请只对这几页调用 update_slide，把列出的字段缩短到上限以内，其他页面不用动。"
    if html:
        hint += "这几页先用了固定版式，没有做设计；改完后会由模型设计。"
    return {"note": hint, "pages": pages}


def write_slides_html(ctx: ToolContext, args: dict, contents: list[dict], outline: dict, too_long: dict | None = None) -> dict:
    """write_slides for HTML free design (task doc 10.2): style call, engine fallback for every page, model design for the
    pages that can be designed, slide_ready in page order."""
    conv: Conversation = ctx.conv
    ctx.emit("tool_progress", {"name": "write_slides", "label": "正在确定风格"})
    sk = skill_design(ctx)
    style, info = fd.call_style(outline, conv_id=conv.id, **({"notes": sk["notes"]} if sk and sk["notes"] else {}))
    deck_id = conv.deck_id or new_id()
    title = args.get("title") or outline.get("title") or conv.title
    meta = {"title": title, "template_id": PLAIN_ID, "gen_mode": "html", "theme": fd.theme_of(style),
            "style": {"brief": style["brief"], "card": style["card"], "cover_bg": style.get("cover_bg") or ""}}
    if sk and sk["notes"]:
        meta["style"]["notes"] = sk["notes"]  # v0.3.2 4.5: re-designs later read them from the deck
    tpl = deck_template(meta)
    images = images_for(ctx, contents)
    ids = [new_id()[:10] for _ in contents]

    def ready(i: int, s: dict):
        ctx.emit("slide_ready", {"deck_id": deck_id, "index": i, "slide": s, **({"deck": {"id": deck_id, **meta}} if i == 0 else {})})

    too_long = too_long or {}
    slides, fallback, n_free = html_pages(ctx, contents, images, tpl, meta["theme"], style["brief"], ids, "write_slides", ready,
                                          defer=set(too_long), skill=sk)
    if slides is None:
        return {"error": "用户已停止"}
    deck = {"id": deck_id, **meta, "slides": slides}
    thin = thin_of(ctx, list(enumerate(slides)))
    if conv.deck_id:
        commit(ctx, deck, f"重新生成 {len(slides)} 页", [s["id"] for s in slides])
    else:
        deck_ops.create_deck(ctx.db, conv, deck, label=f"agent 生成 {len(slides)} 页")
        ctx.emit("deck_updated", {"deck_id": deck_id, "version_id": None, "changed_slide_ids": [s["id"] for s in slides]})
    conv.stage = "ready"
    conv.gen_mode, conv.template_id = "html", None
    ctx.db.commit()
    add_message(ctx.db, conv.id, "assistant", "deck_card", {"deck_id": deck_id, "title": title, "pages": len(slides)})
    out = {"ok": True, "deck_id": deck_id, "pages": len(slides), "gen_mode": "html", "style": style["brief"], "free_pages": n_free,
           "fallback": fallback,
           "slides": [{"index": i + 1, "slide_id": s["id"], "layout": s["layout"], "free": bool(s.get("free"))} for i, s in enumerate(slides)]}
    if info.get("error"):
        out["style_note"] = "风格调用失败，用了默认风格（白底蓝色）。"
    note = overflow_note(list(enumerate(slides)))
    if note:
        out["overflow"] = note
    if thin:
        out["too_little"] = thin
    if too_long:
        out["too_long"] = too_long_note(slides, too_long, html=True)
    return out


def _has_deck(ctx: ToolContext) -> bool:
    return bool(ctx.conv.deck_id)


@tool("get_deck", "查看当前 PPT 每页的 slide_id、页码、版式和标题。", obj({}), "查看 PPT", available=_has_deck)
def get_deck(ctx: ToolContext, args: dict):
    d = load_deck(ctx)
    return {"title": d["title"], "template_id": d.get("template_id"), "gen_mode": d.get("gen_mode") or "template",
            "style": (d.get("style") or {}).get("brief"), "fonts": d["theme"]["fonts"],
            "slides": [{"index": i + 1, "slide_id": s["id"], "layout": s["layout"], "title": (s.get("content") or {}).get("title", ""),
                        "free": bool(s.get("free"))} for i, s in enumerate(d["slides"])]}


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
    return {"index": i + 1, "slide_id": s["id"], "layout": s["layout"], "free": bool(s.get("free")), "content": s.get("content"),
            "notes": s.get("notes"), "elements": [element_summary(e) for e in s["elements"]]}


def _page_label(ctx, a, verb):
    try:
        return f"{verb}第 {find(load_deck(ctx), a.get('slide_id', '')) + 1} 页"
    except Exception:  # noqa: BLE001
        return f"{verb}页面"


@tool("update_slide", "用新的完整 content 重新排版一页（首选的修改方式）。content 要包含这一页全部内容和 notes。"
      "HTML 自由设计的 PPT：mode=free 由模型设计这一页（默认沿用这一页现在的方式），mode=engine 改用固定版式。",
      obj({"slide_id": {"type": "string"}, "content": SLIDE_CONTENT_SCHEMA,
           "mode": {"type": "string", "enum": ["engine", "free"], "description": "只用于 HTML 自由设计的 PPT"}}, ["slide_id", "content"]),
      lambda a, c: _page_label(c, a, "修改"), available=_has_deck)
def update_slide(ctx: ToolContext, args: dict):
    d = load_deck(ctx)
    i = find(d, args["slide_id"])
    content = args["content"]
    errs = validate(content, known_asset_ids(ctx, [content]))
    if errs:
        return {"error": "内容不符合要求：" + "；".join(errs)}
    mode = args.get("mode")
    reason = None
    if not is_html(d):
        if mode == "free":
            return {"error": "这份 PPT 是模板方式，不能让模型单独设计一页。要先用 set_deck_style（gen_mode=html）把整份改成 HTML 自由设计。"}
        s = relayout(ctx, d, content, args["slide_id"], i)
    elif (mode or ("free" if d["slides"][i].get("free") or d["slides"][i].get("pending_design") else "engine")) == "free":
        s, reason = design_one(ctx, d, content, args["slide_id"], i, d["slides"][i])
    else:
        s = relayout(ctx, d, content, args["slide_id"], i)
    if d["slides"][i].get("thin_noted"):
        s["thin_noted"] = True
    d["slides"][i] = s
    thin = thin_of(ctx, [(i, s)])
    commit(ctx, d, f"修改第 {i + 1} 页", [s["id"]])
    out = {"ok": True, "index": i + 1, "slide_id": s["id"], "free": bool(s.get("free"))}
    if reason:
        out["fallback_reason"] = reason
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


def is_content_image(slide: dict, el: dict) -> bool:
    """Is this image element the page's content picture (content.image)? Elements without asset_id (old decks) are matched
    by the file name in src, which is the asset id."""
    cid = (((slide.get("content") or {}).get("image")) or {}).get("asset_id")
    if not cid or el.get("type") != "image":
        return False
    img = el.get("image") or {}
    if img.get("asset_id"):
        return img["asset_id"] == cid
    return img.get("src", "").split("?")[0].rsplit("/", 1)[-1].split(".")[0] == cid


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
            old = [p["text"] for p in e["text"]["paragraphs"]]
            e["text"]["paragraphs"] = richtext.set_text(e["text"], op.get("paragraphs") or [op.get("text", "")])
            if s.get("free") and s.get("content") is not None:  # model-designed page: keep content in step (task doc 5.5)
                changes = {o: p["text"] for o, p in zip(old, e["text"]["paragraphs"]) if o and o != p["text"]}
                s["content"] = richtext.sync_content(s["content"], changes)
        elif kind == "set_style" and e.get("text"):
            fam = None
            if op.get("font"):
                fam = resolve_family(op["font"])
                if fam is None:
                    errors.append(f"字体 {op['font']} 不在字体库里")
            richtext.apply_style(e["text"], size=op.get("size"), color=op.get("color"), bold=op.get("bold"), font=fam)
            if op.get("align") is not None:
                e["text"]["align"] = op["align"]
        elif kind == "set_box":
            for k in ("x", "y", "w", "h"):
                if op.get(k) is not None:
                    e[k] = round(op[k])
        elif kind == "replace_image" and e.get("image"):
            a = ctx.db.get(Asset, op.get("asset_id", ""))
            if a is None:
                errors.append(f"图片 {op.get('asset_id')} 不存在")
                continue
            if is_content_image(s, e):  # v0.3.2 F7: the page's own picture -> later re-layouts keep the new one
                s["content"]["image"] = {**s["content"]["image"], "asset_id": a.id}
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
    reason = None
    if is_html(d):
        s, reason = design_one(ctx, d, content, new_id()[:10], idx, None)
    else:
        s = relayout(ctx, d, content, new_id()[:10], idx)
    d["slides"][idx] = s
    commit(ctx, d, f"新增第 {idx + 1} 页", [s["id"]])
    return {"ok": True, "index": idx + 1, "slide_id": s["id"], **({"overflow": overflow_note([(idx, s)])} if s.get("overflow") else {}),
            **({"free": bool(s.get("free"))} if is_html(d) else {}), **({"fallback_reason": reason} if reason else {})}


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


@tool("set_deck_style", "整份换模板或标题/正文字体，所有页面按各自 content 重新排版。HTML 自由设计：style_brief 重新确定风格并重新设计所有页面；"
      "gen_mode=html 把模板方式的 PPT 改成 HTML 自由设计；给 template_id 或 gen_mode=template 把 HTML 自由设计的 PPT 改成模板方式。",
      obj({"template_id": {"type": "string"}, "title_font": {"type": "string"}, "body_font": {"type": "string"},
           "gen_mode": {"type": "string", "enum": ["template", "html"]}, "style_brief": {"type": "string", "description": "一句话的风格说明"}}),
      "调整整体风格", available=_has_deck)
def set_deck_style(ctx: ToolContext, args: dict):
    d = load_deck(ctx)
    if args.get("template_id") and args.get("gen_mode") == "html":
        return {"error": "template_id 和 gen_mode=html 不能同时给：HTML 自由设计不使用模板。"}
    tf, bf = resolve_family(args.get("title_font")), resolve_family(args.get("body_font"))
    if (args.get("title_font") and not tf) or (args.get("body_font") and not bf):
        return {"error": "字体不在字体库里。可用：" + "、".join(sorted({f"{f['display_name']}({f['family']})" for f in manifest()}))}
    to_html_mode = args.get("gen_mode") == "html" or (is_html(d) and not args.get("template_id") and args.get("gen_mode") != "template")
    if to_html_mode:
        return restyle_html(ctx, d, args, tf, bf)
    tid = args.get("template_id") or (PLAIN_ID if is_html(d) else d.get("template_id")) or PLAIN_ID
    if tid != PLAIN_ID and template_dir(tid) is None:
        return {"error": f"模板 {tid} 不存在"}
    t = load_template(tid)
    switched = is_html(d)
    base = theme_for(t) if (args.get("template_id") or switched) else d["theme"]
    theme = {"palette": dict(t["palette"]) if (args.get("template_id") or switched) else base["palette"],
             "fonts": {"title": tf or base["fonts"]["title"], "body": bf or base["fonts"]["body"]}}
    contents = [s.get("content") or {} for s in d["slides"]]
    images = images_for(ctx, contents)
    sec = section_indices(contents)
    d["slides"] = [layout_slide(c, t, theme, images, sec[i], d["slides"][i]["id"], page_index=i + 1) for i, c in enumerate(contents)]
    d["template_id"], d["theme"] = tid, theme
    if switched:  # HTML free design -> template mode (task doc 10.3)
        d.pop("gen_mode", None)
        d.pop("style", None)
        ctx.conv.gen_mode = "template"
    ctx.conv.template_id = tid
    commit(ctx, d, "调整整体风格", [s["id"] for s in d["slides"]])
    return {"ok": True, "template_id": tid, "gen_mode": "template", "fonts": theme["fonts"],
            **({"overflow": n} if (n := overflow_note(list(enumerate(d["slides"])))) else {})}


def restyle_html(ctx: ToolContext, d: dict, args: dict, tf: str | None, bf: str | None) -> dict:
    """HTML free design for the whole deck: a new style (or only new fonts), then every page designed again (10.3)."""
    outline = Conversation.loads(ctx.conv.outline_json) or {"title": d.get("title", "")}
    sk = skill_design(ctx, d)
    if is_html(d) and not args.get("style_brief") and (tf or bf):  # fonts only: no style call
        style = {"brief": (d.get("style") or {}).get("brief", ""), "palette": dict(d["theme"]["palette"]),
                 "fonts": dict(d["theme"]["fonts"]), "card": (d.get("style") or {}).get("card"),
                 "cover_bg": (d.get("style") or {}).get("cover_bg") or ""}  # keep a separate cover colour (round 9)
        info = {}
    else:
        ctx.emit("tool_progress", {"name": "set_deck_style", "label": "正在确定风格"})
        style, info = fd.call_style(outline, style_brief=args.get("style_brief") if args.get("style_brief") is not None else (d.get("style") or {}).get("brief"),
                                    conv_id=ctx.conv.id, **({"notes": sk["notes"]} if sk and sk["notes"] else {}))
    if tf:
        style["fonts"]["title"] = tf
    if bf:
        style["fonts"]["body"] = bf
    d.update(template_id=PLAIN_ID, gen_mode="html", theme=fd.theme_of(style), style={"brief": style["brief"], "card": style["card"], "cover_bg": style.get("cover_bg") or ""})
    if sk and sk["notes"]:
        d["style"]["notes"] = sk["notes"]
    contents = [s.get("content") or {} for s in d["slides"]]
    images = images_for(ctx, contents)
    slides, fallback, n_free = html_pages(ctx, contents, images, deck_template(d), d["theme"], style["brief"],
                                          [s["id"] for s in d["slides"]], "set_deck_style", skill=sk)
    if slides is None:
        return {"error": "用户已停止"}
    d["slides"] = slides
    ctx.conv.gen_mode, ctx.conv.template_id = "html", None
    commit(ctx, d, "重新设计整份 PPT", [s["id"] for s in slides])
    out = {"ok": True, "gen_mode": "html", "style": style["brief"], "fonts": d["theme"]["fonts"], "free_pages": n_free, "fallback": fallback}
    if info.get("error"):
        out["style_note"] = "风格调用失败，用了默认风格（白底蓝色）。"
    return out
