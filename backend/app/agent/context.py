"""Builds the model input for each request (task doc section 10).

input = fixed state block (rebuilt from DB, never compacted) + history summary + recent messages.
History is stored in SQLite; Responses API is used statelessly (store=False).
"""
import json

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import Conversation, Deck, DeckVersion, File, Message
from ..services.templates import load_template

SLIM_CHARS = 500
BIG_TOOLS = {"web_search", "web_fetch", "read_file", "find_news_images", "get_slide", "get_deck"}


def deck_json(db: Session, deck_id: str | None) -> dict | None:
    if not deck_id:
        return None
    d = db.get(Deck, deck_id)
    if d is None or not d.current_version_id:
        return None
    v = db.get(DeckVersion, d.current_version_id)
    return json.loads(v.deck_json) if v else None


def file_lines(db: Session, conv_id: str) -> list[str]:
    out = []
    for f in db.scalars(select(File).where(File.conversation_id == conv_id).order_by(File.created_at)):
        meta = File.loads(f.meta_json) or {}
        if f.kind == "image":
            out.append(f"- [图片] {f.name}（file_id={f.id}，asset_id={meta.get('asset_id')}，{meta.get('width')}×{meta.get('height')}，"
                       f"判断用途：{f.role}）：{f.summary or ''}")
        else:
            size = meta.get("chars")
            summary = (f.summary or meta.get("error") or "")[:800].replace("\n", " ")
            out.append(f"- [文档] {f.name}（file_id={f.id}，状态 {f.status}，{size or '?'} 字，判断用途：{f.role or 'content'}）：{summary}")
    return out


def state_block(db: Session, conv: Conversation) -> str:
    parts = [f"# 当前状态（系统自动生成，始终最新）\n阶段：{conv.stage}"]
    req = Conversation.loads(conv.requirements_json)
    hint = (req or {}).pop("style_hint", None) if req else None
    if req:
        parts.append("已确认的要求：" + json.dumps(req, ensure_ascii=False))
    if hint:
        parts.append(f"风格参考（来自精品示例）：{hint}")
    skill = Conversation.loads(conv.skill_json)
    if skill:
        parts.append(f"技能：{skill.get('name')}（v{skill.get('version')}）")
    outline = Conversation.loads(conv.outline_json)
    if outline:
        parts.append("已确认的大纲：" + json.dumps(outline, ensure_ascii=False))
    deck = deck_json(db, conv.deck_id)
    mode = (deck or {}).get("gen_mode") or conv.gen_mode or "template"
    parts.append("生成方式：" + ("HTML 自由设计（不使用模板）" if mode == "html" else "模板"))
    if mode == "html":
        if deck and (deck.get("style") or {}).get("brief"):
            parts.append(f"风格：{deck['style']['brief']}")
    elif conv.template_id:
        t = load_template(conv.template_id)
        parts.append(f"模板：{t['name']}（template_id={t['id']}）")
    from .tools_flow import conv_sources, sources_text
    src = conv_sources(conv.image_mode)
    if src is not None:
        parts.append(f"配图来源：{sources_text(src)}（image_sources={json.dumps(src)}）")
    if deck:
        lines = []
        for i, s in enumerate(deck["slides"], 1):
            title = (s.get("content") or {}).get("title") or next(
                (e["text"]["paragraphs"][0]["text"] for e in s["elements"] if e.get("role") == "title" and e.get("text")), "")
            lines.append(f"  {i}. slide_id={s['id']} 版式={s['layout']}{'（模型设计）' if s.get('free') else ''} 标题={title}")
        parts.append(f"当前 PPT（deck_id={deck['id']}，共 {len(deck['slides'])} 页）：\n" + "\n".join(lines))
    files = file_lines(db, conv.id)
    if files:
        parts.append("用户上传的文件：\n" + "\n".join(files))
    return "\n\n".join(parts)


def _slim(name: str, output: str) -> str:
    if name in BIG_TOOLS and len(output) > SLIM_CHARS:
        return output[:SLIM_CHARS] + f"……（已省略，共 {len(output)} 字；需要时重新调用 {name} 读取）"
    return output


def _page_count_note(outline) -> str:
    """v0.3.2 17.2: the page count set on the card differs from the pages listed (empty when they agree)."""
    if not isinstance(outline, dict):
        return ""
    listed = sum(len(s.get("slides") or []) for s in outline.get("sections") or [] if isinstance(s, dict))
    want = outline.get("page_count")
    if not isinstance(want, int) or want == listed:
        return ""
    if want > listed:
        return (f"\n注意：我把页数定为 {want} 页，上面只列了 {listed} 页。请按 {want} 页生成，多出的 {want - listed} 页由你补在合适的位置，"
                "封面、目录和结束页不重复。")
    return (f"\n注意：我把页数定为 {want} 页，上面列了 {listed} 页。请按 {want} 页生成，合并或删掉最不重要的 {listed - want} 页，"
            "封面、目录和结束页保留。")


def user_text(m: Message) -> str:
    c = m.content
    if m.kind == "text":
        t = c.get("text", "")
        if c.get("files"):
            t += "\n（本条附带文件：" + "、".join(f"{f['name']}（file_id={f['id']}）" for f in c["files"]) + "）"
        return t
    if m.kind == "answers":
        return "我对问题的回答：\n" + "\n".join(f"- {a['question']}：{a['answer']}" for a in c.get("answers", [])) + (
            f"\n补充：{c['text']}" if c.get("text") else "")
    if m.kind == "outline_approval":
        return ("我确认了大纲（以这里为准，可能有我的修改），请开始生成：\n" + json.dumps(c.get("outline"), ensure_ascii=False)
                + _page_count_note(c.get("outline")) + (f"\n补充：{c['text']}" if c.get("text") else ""))
    if m.kind == "approval_withdrawn":
        return "我撤回了对大纲的确认，先不要生成。等我修改并重新确认大纲后再开始。"
    if m.kind == "annotations":
        lines = [f"我在页面上做了 {len(c.get('items', []))} 处标注，请按标注修改（只改标注涉及的内容）："]
        for i, a in enumerate(c.get("items", []), 1):
            el = a.get("element")
            target = f"，命中元素 element_id={el['id']}（{el.get('role') or el.get('type')}：{el.get('text', '')[:40]}）" if el else ""
            lines.append(f"{i}. 第 {a.get('slide_index')} 页（slide_id={a['slide_id']}），位置 x={a['x']:.2f} y={a['y']:.2f}{target}：{a['text']}")
        if c.get("text"):
            lines.append(f"补充说明：{c['text']}")
        return "\n".join(lines)
    return json.dumps(c, ensure_ascii=False)


def history_items(db: Session, conv: Conversation, current_from_seq: int, images: list[dict]) -> list[dict]:
    """Convert stored messages to Responses API input items (without item ids)."""
    items: list[dict] = []
    msgs = list(db.scalars(select(Message).where(Message.conversation_id == conv.id, Message.compacted == 0)
                           .order_by(Message.seq)))
    for m in msgs:
        c = m.content
        if m.role == "user":
            content = [{"type": "input_text", "text": user_text(m)}]
            if m.seq >= current_from_seq:
                content += [{"type": "input_image", "image_url": img["url"]} for img in images if img.get("seq") == m.seq]
            items.append({"role": "user", "content": content})
        elif m.role == "assistant" and m.kind == "text" and c.get("text"):
            items.append({"role": "assistant", "content": [{"type": "output_text", "text": c["text"]}]})
        elif m.kind == "tool_call":
            items.append({"type": "function_call", "call_id": c["call_id"], "name": c["name"], "arguments": c["arguments"]})
        elif m.kind == "tool_result":
            current = m.seq >= current_from_seq
            out = c["output"] if current else _slim(c.get("name", ""), c["output"])
            if c.get("attach"):
                from ..services.file_parts import describe, parts_for
                if current:  # this turn: the images / PDF pages themselves
                    out = [{"type": "input_text", "text": out}, *parts_for(db, c["attach"])]
                else:  # older turns: a note only (re-read when needed), so big files aren't paid for on every request
                    out = out + describe(c["attach"])
            items.append({"type": "function_call_output", "call_id": c["call_id"], "output": out})
    return items


def build_input(db: Session, conv: Conversation, current_from_seq: int, images: list[dict]) -> list[dict]:
    head = [{"role": "developer", "content": state_block(db, conv)}]
    skill = Conversation.loads(conv.skill_json)
    if skill:  # v0.3.2 6.3: after the state block, before the summary; SYSTEM itself is never changed
        from .prompts import SKILL_PREFACE
        head.append({"role": "developer", "content": SKILL_PREFACE + "\n" + json.dumps(skill, ensure_ascii=False)})
    if conv.summary:
        head.append({"role": "developer", "content": "# 之前对话的摘要（更早的消息已压缩）\n" + conv.summary})
    return head + paired(history_items(db, conv, current_from_seq, images))


def paired(items: list[dict]) -> list[dict]:
    """Drop function calls without outputs and outputs without calls (e.g. after a crash mid-tool)."""
    calls = {i["call_id"] for i in items if i.get("type") == "function_call"}
    outs = {i["call_id"] for i in items if i.get("type") == "function_call_output"}
    ok = calls & outs
    return [i for i in items if i.get("type") not in ("function_call", "function_call_output") or i["call_id"] in ok]
