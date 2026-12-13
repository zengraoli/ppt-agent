import io
import json
import zipfile

import pytest
from pptx import Presentation

from app.services.fonts import manifest
from app.services.pptx_fonts import build_eot, subset_ttf

pytestmark = pytest.mark.skipif(not manifest(), reason="fonts not downloaded")


@pytest.fixture()
def deck_id(client):
    from app import db
    from app.models import Conversation
    from app.services.deck_ops import create_deck
    s = db.SessionLocal()
    conv = Conversation(title="t")
    s.add(conv)
    s.commit()
    deck = json.loads(open("tests/fixtures/deck_v3.json", encoding="utf-8").read())
    deck["id"] = "deckX"
    create_deck(s, conv, deck)
    s.close()
    return "deckX"


def test_export_structure(client, deck_id):
    deck = client.get(f"/api/decks/{deck_id}").json()
    r = client.get(f"/api/decks/{deck_id}/export.pptx")
    assert r.status_code == 200
    prs = Presentation(io.BytesIO(r.content))
    assert len(prs.slides) == len(deck["slides"]) and prs.slide_width == 12192000
    for slide, ds in zip(prs.slides, deck["slides"]):
        bg = slide._element.find(".//{http://schemas.openxmlformats.org/presentationml/2006/main}bg")
        assert bg is not None and bg.find(".//{http://schemas.openxmlformats.org/drawingml/2006/main}blip") is not None
        texts = sorted(sh.text_frame.text for sh in slide.shapes if sh.has_text_frame and sh.text_frame.text)
        want = sorted("\n".join(p["text"] for p in e["text"]["paragraphs"]) for e in ds["elements"] if e["type"] == "text")
        assert texts == want
        assert slide.notes_slide.notes_text_frame.text == ds["notes"]
    first = next(sh for sh in prs.slides[0].shapes if sh.has_text_frame and sh.text_frame.text)
    run = first.text_frame.paragraphs[0].runs[0]
    assert run.font.name and run._r.find(".//{http://schemas.openxmlformats.org/drawingml/2006/main}ea").get("typeface") == run.font.name
    assert first.text_frame.margin_left == 0 and first.text_frame.word_wrap
    z = zipfile.ZipFile(io.BytesIO(r.content))
    assert not any(n.startswith("ppt/fonts/") for n in z.namelist())


def test_export_embedded_fonts(client, deck_id):
    r = client.get(f"/api/decks/{deck_id}/export.pptx", params={"embed_fonts": 1})
    z = zipfile.ZipFile(io.BytesIO(r.content))
    fonts = [n for n in z.namelist() if n.endswith(".fntdata")]
    assert len(fonts) >= 2  # Noto Serif SC bold (titles) + Noto Sans SC regular (body)
    pres = z.read("ppt/presentation.xml").decode()
    assert "<p:embeddedFontLst>" in pres and 'typeface="Noto Sans SC"' in pres and 'embedTrueTypeFonts="1"' in pres
    assert "fntdata" in z.read("[Content_Types].xml").decode()
    data = z.read(fonts[0])
    assert data[34:36] == b"\x4c\x50"  # EOT magic number 0x504C
    assert len(data) < 3 * 1024 * 1024  # subset, not the full 10-15 MB font
    Presentation(io.BytesIO(r.content))  # still a valid package for python-pptx


def test_subset_keeps_codepages():
    from fontTools.ttLib import TTFont
    from app.services.fonts import font_files
    ttf = font_files("LXGW WenKai")["regular"].read_bytes()
    sub = subset_ttf(ttf, "春眠不觉晓abc")
    assert TTFont(io.BytesIO(sub))["OS/2"].ulCodePageRange1 == TTFont(io.BytesIO(ttf))["OS/2"].ulCodePageRange1
    eot = build_eot(sub, "LXGW WenKai", "Regular")
    assert int.from_bytes(eot[0:4], "little") == len(eot)


@pytest.mark.parametrize("embed", [0, 1])
def test_all_xml_parts_well_formed(client, deck_id, embed):
    """No real PowerPoint on the dev machine: at least make sure every XML part parses strictly
    and embeddedFontLst sits right after notesSz (ECMA-376 element order)."""
    from lxml import etree
    z = zipfile.ZipFile(io.BytesIO(client.get(f"/api/decks/{deck_id}/export.pptx", params={"embed_fonts": embed}).content))
    for n in z.namelist():
        if n.endswith((".xml", ".rels")):
            etree.fromstring(z.read(n))
    root = etree.fromstring(z.read("ppt/presentation.xml"))
    sz = root.find("{http://schemas.openxmlformats.org/presentationml/2006/main}sldSz")
    assert sz.get("cx") == "12192000" and sz.get("cy") == "6858000" and sz.get("type") is None
    tags = [c.tag.rsplit("}", 1)[1] for c in root]
    if embed:
        assert tags[tags.index("notesSz") + 1] == "embeddedFontLst"


@pytest.fixture()
def deck16(client):
    """All 16 layouts (app/layout/samples.py) plus one locked decor element, stored as a deck."""
    import base64
    from app import db
    from app.layout.engine import layout_deck, theme_for
    from app.layout.samples import sample_contents
    from app.models import Conversation
    from app.services.assets import asset_url, save_asset
    from app.services.deck_ops import create_deck
    from app.services.templates import load_template
    png = base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg==")
    s = db.SessionLocal()
    a = save_asset(s, png, "sample")
    t = load_template("mist-paper")
    images = {"sample": {"url": asset_url(a), "width": 1, "height": 1}}
    deck = layout_deck(sample_contents("sample"), t, theme_for(t), images, "16 版式", "deck16")
    deck["slides"][3]["elements"].insert(0, {"id": "frame1", "type": "shape", "x": 12, "y": 12, "w": 1256, "h": 696, "locked": True,
                                             "role": "decor", "shape": {"kind": "rect", "fill": None, "stroke": "#8E9B03", "stroke_width": 2}})
    conv = Conversation(title="t")
    s.add(conv)
    s.commit()
    create_deck(s, conv, deck)
    s.close()
    return deck


@pytest.mark.parametrize("embed", [0, 1])
def test_export_16_layouts(client, deck16, embed):
    from lxml import etree
    r = client.get("/api/decks/deck16/export.pptx", params={"embed_fonts": embed})
    assert r.status_code == 200
    z = zipfile.ZipFile(io.BytesIO(r.content))
    for n in z.namelist():
        if n.endswith((".xml", ".rels")):
            etree.fromstring(z.read(n))
    prs = Presentation(io.BytesIO(r.content))
    deck = client.get("/api/decks/deck16").json()
    assert len(prs.slides) == 16
    for slide, ds in zip(prs.slides, deck["slides"]):
        # every text element is its own editable text box with the same text
        texts = sorted(sh.text_frame.text for sh in slide.shapes if sh.has_text_frame and sh.text_frame.text)
        want = sorted("\n".join(p["text"] for p in e["text"]["paragraphs"]) for e in ds["elements"] if e["type"] == "text")
        assert texts == want, ds["layout"]
        names = [sh.name for sh in slide.shapes]
        icons = [e for e in ds["elements"] if e["type"] == "icon"]
        assert sum(1 for sh in slide.shapes if sh.name.startswith("icon:") and sh.shape_type == 13) == len(icons)  # 13 = PICTURE
        arrows = [e for e in ds["elements"] if (e.get("shape") or {}).get("arrow") == "end"]
        tails = slide._element.findall(".//{http://schemas.openxmlformats.org/drawingml/2006/main}tailEnd")
        assert len(tails) == len(arrows) and all(t.get("type") == "triangle" for t in tails)
        if ds["layout"] == "table":
            assert sum(1 for n in names if n.startswith("cell:")) == 16 and not any(sh.has_table for sh in slide.shapes if hasattr(sh, "has_table"))
    flow = deck["slides"][[s["layout"] for s in deck["slides"]].index("flow")]
    assert len([e for e in flow["elements"] if e["type"] == "icon"]) == 4
    assert "decor:frame1" in [sh.name for sh in prs.slides[3].shapes]
