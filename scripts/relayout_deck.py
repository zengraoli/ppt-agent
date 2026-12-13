"""Re-lay out a deck from its stored SlideContent with the current layout engine (saved as a new version).

usage: python scripts/relayout_deck.py DECK_ID [--template TEMPLATE_ID] [--copy]
  --copy   put the result into a new conversation instead of a new version of the same deck
Prints the conversation id that holds the result.
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
from app.agent.tools_deck import images_for  # noqa: E402
from app.db import SessionLocal, init_db  # noqa: E402
from app.layout.engine import layout_slide, section_indices, theme_for  # noqa: E402
from app.models import Conversation, Deck, new_id  # noqa: E402
from app.services import deck_ops  # noqa: E402
from app.services.templates import load_template  # noqa: E402
from app.store import add_message  # noqa: E402


class _Ctx:
    def __init__(self, db):
        self.db = db


init_db()
db = SessionLocal()
deck_id = sys.argv[1]
_, _, deck = deck_ops.current(db, deck_id)
tid = sys.argv[sys.argv.index("--template") + 1] if "--template" in sys.argv else deck.get("template_id")
t = load_template(tid)
theme = theme_for(t) if "--template" in sys.argv else deck["theme"]
contents = [s.get("content") or {} for s in deck["slides"]]
images = images_for(_Ctx(db), contents)
sec = section_indices(contents)
slides = [layout_slide(c, t, theme, images, sec[i], deck["slides"][i]["id"]) for i, c in enumerate(contents)]
new = {**deck, "template_id": t["id"], "theme": theme, "slides": slides}
if "--copy" in sys.argv:
    conv = Conversation(title=f"重新排版：{deck['title']}", stage="ready", template_id=t["id"])
    db.add(conv)
    db.commit()
    new["id"] = new_id()
    deck_ops.create_deck(db, conv, new, label="重新排版")
    add_message(db, conv.id, "assistant", "deck_card", {"deck_id": new["id"], "title": new["title"], "pages": len(slides)})
    print(conv.id)
else:
    deck_ops.add_version(db, deck_id, new, "agent", "重新排版")
    print(db.get(Deck, deck_id).conversation_id)
print("overflow pages:", [i + 1 for i, s in enumerate(slides) if s.get("overflow")])
