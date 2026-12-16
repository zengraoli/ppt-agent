from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse
from pydantic import BaseModel
from sqlalchemy.orm import Session

from ..agent.loop import cancel_run, run_turn
from ..db import get_db
from ..models import Conversation

router = APIRouter(prefix="/api/conversations", tags=["messages"])


class MessageIn(BaseModel):
    text: str | None = None
    file_ids: list[str] | None = None
    answers: list[dict] | None = None
    outline_approval: dict | None = None
    annotations: list[dict] | None = None
    snapshots: list[dict] | None = None
    template_id: str | None = None
    gen_mode: str | None = None  # template | html, chosen on the home page (v0.3.1)
    retry: bool = False


@router.post("/{conv_id}/messages")
def send(conv_id: str, body: MessageIn, db: Session = Depends(get_db)):
    if db.get(Conversation, conv_id) is None:
        raise HTTPException(404, "对话不存在")
    if not (body.text or body.answers or body.outline_approval or body.annotations or body.file_ids or body.retry):
        raise HTTPException(400, "消息是空的")
    return StreamingResponse(run_turn(conv_id, body.model_dump()), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


@router.post("/{conv_id}/cancel")
def cancel(conv_id: str):
    return {"cancelled": cancel_run(conv_id)}
