import shutil

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..config import get_settings
from ..db import get_db
from ..models import Conversation
from ..store import conv_dict, list_messages, message_dict

router = APIRouter(prefix="/api/conversations", tags=["conversations"])


class ConvCreate(BaseModel):
    title: str | None = None


class ConvPatch(BaseModel):
    title: str


def get_conv(db: Session, conv_id: str) -> Conversation:
    c = db.get(Conversation, conv_id)
    if c is None:
        raise HTTPException(404, "对话不存在")
    return c


@router.post("")
def create(body: ConvCreate | None = None, db: Session = Depends(get_db)):
    c = Conversation(title=(body.title if body and body.title else "新对话"))
    db.add(c)
    db.commit()
    return conv_dict(c)


@router.get("")
def list_all(db: Session = Depends(get_db)):
    rows = db.scalars(select(Conversation).order_by(Conversation.updated_at.desc()))
    return [{"id": c.id, "title": c.title, "stage": c.stage, "updated_at": c.updated_at.isoformat()} for c in rows]


@router.get("/{conv_id}")
def detail(conv_id: str, db: Session = Depends(get_db)):
    c = get_conv(db, conv_id)
    from ..agent.loop import is_running
    return {**conv_dict(c), "running": is_running(conv_id),
            "messages": [message_dict(m) for m in list_messages(db, conv_id, ui_only=True)]}


@router.post("/{conv_id}/withdraw-approval")
def withdraw_approval(conv_id: str, db: Session = Depends(get_db)):
    """v0.3.2 15.2: after a stop (or an error) and before there is a deck, go back to the outline step."""
    from ..agent.loop import is_running
    from ..store import add_message
    c = get_conv(db, conv_id)
    if is_running(conv_id):
        raise HTTPException(409, "正在生成，先停止")
    if c.stage != "generating" or c.deck_id:
        raise HTTPException(400, "现在没有可以撤回的确认")
    c.outline_json = None
    c.stage = "outline"
    add_message(db, conv_id, "user", "approval_withdrawn", {})
    return detail(conv_id, db)


@router.patch("/{conv_id}")
def patch(conv_id: str, body: ConvPatch, db: Session = Depends(get_db)):
    c = get_conv(db, conv_id)
    c.title = body.title.strip()[:80] or c.title
    db.commit()
    return conv_dict(c)


@router.delete("/{conv_id}")
def delete(conv_id: str, db: Session = Depends(get_db)):
    c = get_conv(db, conv_id)
    db.delete(c)
    db.commit()
    shutil.rmtree(get_settings().data_path / "uploads" / conv_id, ignore_errors=True)
    return {"ok": True}


@router.post("/{conv_id}/skill-draft")
def skill_draft(conv_id: str, db: Session = Depends(get_db)):
    """A skill draft made from this conversation's deck (v0.3.2 8.2): one model call, nothing saved."""
    from ..services import skills
    c = get_conv(db, conv_id)
    if not c.deck_id:
        raise HTTPException(400, "还没有 PPT，生成之后才能保存为技能")
    try:
        return skills.draft(db, c)
    except Exception as e:  # noqa: BLE001
        from ..errors import describe_exception
        raise HTTPException(502, describe_exception(e).message) from None
