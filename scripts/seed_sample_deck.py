"""Create conversations holding a sample deck with all 16 layouts (backend/app/layout/samples.py).

usage: python scripts/seed_sample_deck.py [--template ID ...] [--all] [--layouts cover,toc,...]
  default template: plain; --all = every template in the library. Prints "template conversation_id overflow_pages".
The image layouts use a generated placeholder picture (no image model call).
"""
import io
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
from PIL import Image, ImageDraw  # noqa: E402

from app.db import SessionLocal, init_db  # noqa: E402
from app.layout.engine import layout_deck, theme_for  # noqa: E402
from app.layout.samples import sample_contents  # noqa: E402
from app.models import Asset, Conversation, new_id  # noqa: E402
from app.services import templates as tpl  # noqa: E402
from app.services.assets import asset_url, save_asset  # noqa: E402
from app.services.deck_ops import create_deck  # noqa: E402
from app.store import add_message  # noqa: E402


def sample_image(db) -> Asset:
    row = db.query(Asset).filter(Asset.kind == "sample").first()
    if row:
        return row
    im = Image.new("RGB", (1600, 900), "#DDE3EA")
    d = ImageDraw.Draw(im)
    for i in range(0, 1600, 80):
        d.line([(i, 0), (i - 500, 900)], fill="#C9D2DC", width=24)
    d.rectangle([560, 300, 1040, 600], outline="#8A97A8", width=10)
    buf = io.BytesIO()
    im.save(buf, "PNG")
    return save_asset(db, buf.getvalue(), "sample")


def seed(db, tid: str) -> tuple[str, list[int]]:
    t = tpl.load_template(tid)
    img = sample_image(db)
    images = {"sample": {"url": asset_url(img), "width": img.width, "height": img.height}}
    contents = [dict(c, image={"asset_id": "sample"}) if "image" in c else c for c in sample_contents("sample")]
    if "--layouts" in sys.argv:
        keep = sys.argv[sys.argv.index("--layouts") + 1].split(",")
        contents = sorted((c for c in contents if c["layout"] in keep), key=lambda c: keep.index(c["layout"]))
    deck = layout_deck(contents, t, theme_for(t), images, f"16 种版式样例（{t['name']}）", new_id())
    conv = Conversation(title=f"样例：16 种版式 · {t['name']}", stage="ready", template_id=t["id"])
    db.add(conv)
    db.commit()
    create_deck(db, conv, deck, label="样例 deck")
    add_message(db, conv.id, "assistant", "deck_card", {"deck_id": deck["id"], "title": deck["title"], "pages": len(deck["slides"])})
    db.commit()
    return conv.id, [i + 1 for i, s in enumerate(deck["slides"]) if s.get("overflow")]


def main():
    init_db()
    db = SessionLocal()
    if "--all" in sys.argv:
        ids = [t["id"] for t in tpl.list_all(db)]
    else:
        ids = [a for i, a in enumerate(sys.argv) if i and sys.argv[i - 1] == "--template"] or ["plain"]
    for tid in ids:
        cid, over = seed(db, tid)
        print(tid, cid, over)


if __name__ == "__main__":
    main()
