"""Create a conversation holding the V3 sample deck (9 layouts). Prints the conversation id.
usage: python scripts/seed_sample_deck.py"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
from app.db import SessionLocal, init_db  # noqa: E402
from app.models import Conversation, new_id  # noqa: E402
from app.services.deck_ops import create_deck  # noqa: E402
from app.store import add_message  # noqa: E402

init_db()
db = SessionLocal()
deck = json.loads((ROOT / "backend/tests/fixtures/deck_v3.json").read_text(encoding="utf-8"))
deck["id"] = new_id()
conv = Conversation(title="样例：9 种版式", stage="ready", template_id=deck["template_id"])
db.add(conv)
db.commit()
create_deck(db, conv, deck, label="样例 deck")
add_message(db, conv.id, "assistant", "deck_card", {"deck_id": deck["id"], "title": deck["title"], "pages": len(deck["slides"])})
conv.stage = "ready"
db.commit()
print(conv.id)
