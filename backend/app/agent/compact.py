"""Context compaction (task doc section 10): when the last request's input tokens exceed the threshold,
summarise everything before the most recent KEEP_TURNS user turns and mark those messages compacted."""
import logging

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..config import get_settings
from ..models import Conversation, Message
from .context import user_text
from .prompts import COMPACT

log = logging.getLogger(__name__)
KEEP_TURNS = 6


def transcript(msgs: list[Message]) -> str:
    lines = []
    for m in msgs:
        c = m.content
        if m.role == "user":
            lines.append("用户：" + user_text(m))
        elif m.kind == "text":
            lines.append("助手：" + c.get("text", ""))
        elif m.kind == "tool_step":
            lines.append(f"（助手执行了：{c.get('label')}）")
        elif m.kind == "tool_result":
            lines.append(f"（工具 {c.get('name')} 结果摘要：{c.get('output', '')[:300]}）")
    return "\n".join(lines)


def compact(db: Session, conv: Conversation, summarize=None) -> int:
    msgs = list(db.scalars(select(Message).where(Message.conversation_id == conv.id, Message.compacted == 0)
                           .order_by(Message.seq)))
    user_seqs = [m.seq for m in msgs if m.role == "user"]
    if len(user_seqs) <= KEEP_TURNS:
        return 0
    cut = user_seqs[-KEEP_TURNS]
    old = [m for m in msgs if m.seq < cut]
    if summarize is None:
        from ..services.openai_client import plain
        summarize = lambda text: plain(COMPACT, text)  # noqa: E731
    prev = f"更早的摘要：\n{conv.summary}\n\n" if conv.summary else ""
    conv.summary = summarize(prev + transcript(old))
    for m in old:
        m.compacted = 1
    db.commit()
    return len(old)


def maybe_compact(db: Session, conv: Conversation) -> None:
    if conv.last_input_tokens and conv.last_input_tokens > get_settings().context_compact_tokens:
        try:
            n = compact(db, conv)
            log.info("compacted %d messages in %s", n, conv.id)
        except Exception:  # noqa: BLE001
            log.exception("compaction failed")
