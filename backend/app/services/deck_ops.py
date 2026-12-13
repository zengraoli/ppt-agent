"""Deck persistence and versions. The authoritative deck is the JSON of the current version."""
import json

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..models import Conversation, Deck, DeckVersion, new_id


def _dump(d: dict) -> str:
    return json.dumps(d, ensure_ascii=False)


def create_deck(db: Session, conv: Conversation | None, deck: dict, label: str = "agent 生成") -> Deck:
    deck_id = deck.get("id") or new_id()
    deck["id"] = deck_id
    renumber(deck)
    d = Deck(id=deck_id, conversation_id=conv.id if conv else None, title=deck.get("title", ""), template_id=deck.get("template_id"))
    db.add(d)
    db.flush()
    v = DeckVersion(deck_id=deck_id, seq=1, author="agent", label=label, deck_json=_dump(deck))
    db.add(v)
    db.flush()
    d.current_version_id = v.id
    if conv:
        conv.deck_id = deck_id
    db.commit()
    return d


def current(db: Session, deck_id: str) -> tuple[Deck, DeckVersion, dict]:
    d = db.get(Deck, deck_id)
    if d is None or not d.current_version_id:
        raise KeyError(deck_id)
    v = db.get(DeckVersion, d.current_version_id)
    return d, v, json.loads(v.deck_json)


def add_version(db: Session, deck_id: str, deck: dict, author: str, label: str) -> DeckVersion:
    d = db.get(Deck, deck_id)
    seq = (db.scalar(select(func.max(DeckVersion.seq)).where(DeckVersion.deck_id == deck_id)) or 0) + 1
    deck["id"] = deck_id
    renumber(deck)
    v = DeckVersion(deck_id=deck_id, seq=seq, author=author, label=label, deck_json=_dump(deck))
    db.add(v)
    db.flush()
    d.current_version_id = v.id
    d.title = deck.get("title", d.title)
    d.template_id = deck.get("template_id", d.template_id)
    db.commit()
    return v


def save_manual(db: Session, deck_id: str, deck: dict) -> DeckVersion:
    """First manual edit after an agent version creates a '手动编辑' version; later autosaves overwrite it."""
    d, v, _ = current(db, deck_id)
    latest = db.scalar(select(func.max(DeckVersion.seq)).where(DeckVersion.deck_id == deck_id))
    if v.author == "user" and v.label == "手动编辑" and v.seq == latest:
        deck["id"] = deck_id
        v.deck_json = _dump(deck)
        d.title = deck.get("title", d.title)
        db.commit()
        return v
    return add_version(db, deck_id, deck, "user", "手动编辑")


def list_versions(db: Session, deck_id: str) -> list[dict]:
    d = db.get(Deck, deck_id)
    rows = db.scalars(select(DeckVersion).where(DeckVersion.deck_id == deck_id).order_by(DeckVersion.seq.desc()))
    return [{"id": v.id, "seq": v.seq, "author": v.author, "label": v.label, "created_at": v.created_at.isoformat(),
             "current": v.id == d.current_version_id} for v in rows]


def get_version(db: Session, deck_id: str, vid: str) -> dict:
    v = db.get(DeckVersion, vid)
    if v is None or v.deck_id != deck_id:
        raise KeyError(vid)
    return json.loads(v.deck_json)


def restore(db: Session, deck_id: str, vid: str) -> DeckVersion:
    v = db.get(DeckVersion, vid)
    if v is None or v.deck_id != deck_id:
        raise KeyError(vid)
    return add_version(db, deck_id, json.loads(v.deck_json), "user", f"回退到版本 {v.seq}")


def renumber(deck: dict) -> dict:
    """Page numbers (role = page_number) follow the slide order: 01, 02, ... (after add / delete / move)."""
    for i, s in enumerate(deck.get("slides") or []):
        for e in s.get("elements") or []:
            if e.get("role") == "page_number" and e.get("text"):
                paras = e["text"]["paragraphs"] or [{"text": ""}]
                paras[0]["text"] = f"{i + 1:02d}"
                e["text"]["paragraphs"] = paras[:1]
    return deck
