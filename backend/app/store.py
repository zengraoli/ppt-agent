"""Small persistence helpers shared by routers and the agent."""
import json

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .models import Conversation, Message

UI_KINDS = {"text", "questions", "answers", "outline", "outline_approval", "annotations", "deck_card", "error",
            "tool_step", "sources", "approval_withdrawn"}


def add_message(db: Session, conv_id: str, role: str, kind: str, content, tokens: int = 0) -> Message:
    seq = (db.scalar(select(func.max(Message.seq)).where(Message.conversation_id == conv_id)) or 0) + 1
    m = Message(conversation_id=conv_id, seq=seq, role=role, kind=kind,
                content_json=json.dumps(content, ensure_ascii=False), tokens=tokens)
    db.add(m)
    conv = db.get(Conversation, conv_id)
    if conv is not None:
        conv.updated_at = m.created_at or conv.updated_at
    db.commit()
    return m


def list_messages(db: Session, conv_id: str, ui_only: bool = False) -> list[Message]:
    q = select(Message).where(Message.conversation_id == conv_id).order_by(Message.seq)
    msgs = list(db.scalars(q))
    return [m for m in msgs if m.kind in UI_KINDS] if ui_only else msgs


def message_dict(m: Message) -> dict:
    return {"id": m.id, "seq": m.seq, "role": m.role, "kind": m.kind, "content": m.content,
            "created_at": m.created_at.isoformat() if m.created_at else None}


def _skill_brief(c: Conversation) -> dict | None:
    """The mounted skill for the conversation page (v0.3.2 4.4): no rule text."""
    s = Conversation.loads(c.skill_json)
    return {k: s.get(k) for k in ("id", "name", "version", "category")} if s else None


def conv_dict(c: Conversation) -> dict:
    return {"id": c.id, "title": c.title, "stage": c.stage, "deck_id": c.deck_id, "template_id": c.template_id, "gen_mode": c.gen_mode,
            "image_mode": c.image_mode, "outline": Conversation.loads(c.outline_json),
            "requirements": Conversation.loads(c.requirements_json),
            "skill": _skill_brief(c),
            "created_at": c.created_at.isoformat() if c.created_at else None,
            "updated_at": c.updated_at.isoformat() if c.updated_at else None}
