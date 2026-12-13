"""L1 acceptance: run the V3 browser-vs-WPS comparison on decks produced by the layout engine (max-length content)."""
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / "backend"))
sys.path.insert(0, str(ROOT / "backend" / "tests"))
from app.layout.engine import layout_deck, theme_for  # noqa: E402
from app.services.templates import load_template  # noqa: E402
from test_layout import MAX, MIN  # noqa: E402

tid = sys.argv[1] if len(sys.argv) > 1 else "morandi-watercolor"
which = sys.argv[2] if len(sys.argv) > 2 else "max"
t = load_template(tid)
tdir = ROOT / "assets/templates" / tid
img = str((tdir / "section.jpg").relative_to(HERE, walk_up=True)).replace("\\", "/") if t["id"] != "plain" else "../01-template-gen/out/v1b-morandi/section.png"
images = {"img1": {"url": img, "width": 1536, "height": 864, "source": {"site_name": "示例网站"}},
          "img2": {"url": img, "width": 1536, "height": 864}}
src = MAX if which == "max" else MIN
deck = layout_deck(list(src.values()), t, theme_for(t), images, "engine " + which)
for s in deck["slides"]:
    if s["background"]["image"]:
        name = s["background"]["image"].rsplit("/", 1)[1]
        s["background"]["image"] = str((tdir / name).relative_to(HERE, walk_up=True)).replace("\\", "/")
    assert not s["overflow"]
(HERE / "out").mkdir(exist_ok=True)
(HERE / "out" / "deck_v3.json").write_text(json.dumps(deck, ensure_ascii=False, indent=1), encoding="utf-8")
print("wrote engine deck", tid, which, len(deck["slides"]), "slides")
