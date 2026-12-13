import io
import json

import pytest
from PIL import Image

from app.services.fonts import manifest

pytestmark = pytest.mark.skipif(not manifest(), reason="fonts not downloaded")


def png(color, draw_corners=True) -> bytes:
    im = Image.new("RGB", (1536, 864), color)
    if draw_corners:
        for x, y in ((0, 0), (1336, 0), (0, 664), (1336, 664)):
            im.paste((40, 90, 160), (x, y, x + 200, y + 200))
    buf = io.BytesIO()
    im.save(buf, "PNG")
    return buf.getvalue()


def test_library_and_builtin_protection(client):
    items = client.get("/api/templates").json()
    ids = [t["id"] for t in items]
    assert ids[0] == "plain" and "morandi-watercolor" in ids and "mist-paper" in ids
    m = next(t for t in items if t["id"] == "morandi-watercolor")
    assert m["source"] == "builtin" and m["previews"]["cover"].startswith("/assets/templates/morandi-watercolor/")
    assert client.get(m["previews"]["cover"]).status_code == 200
    assert len(client.get("/api/templates/morandi-watercolor/samples").json()) == 6
    assert client.delete("/api/templates/morandi-watercolor").status_code == 403
    assert client.delete("/api/templates/plain").status_code == 403


def test_generate_save_delete(client, monkeypatch):
    from app.services import template_gen
    calls = []
    monkeypatch.setattr(template_gen, "generate_image", lambda prompt, **kw: calls.append(kw.get("reference") is not None) or png("#F4F1EA"))

    def fake_structured(instr, content, name, schema, effort=None):
        if name == "style_spec":
            return {"name": "测试模板", "style_brief": "一句话", "palette": {k: "#334455" for k in ["bg", "primary", "secondary", "accent", "text", "text_muted"]},
                    "font_pair": {"title_category": "serif", "body_category": "sans"}, "bg_prompts": {"cover": "a", "section": "b", "content": "c"}}
        return {"is_dark": False, "has_text": False}
    monkeypatch.setattr(template_gen, "structured", fake_structured)
    body = b""
    with client.stream("POST", "/api/templates/generate", json={"style_text": "清新"}) as r:
        for chunk in r.iter_text():
            body += chunk.encode()
    events = [line[7:] for line in body.decode().split("\n") if line.startswith("event: ")]
    assert events[-1] == "done" and "progress" in events
    done = json.loads(body.decode().split("event: done\ndata: ")[1].split("\n")[0])
    t = done["template"]
    assert calls == [False, True, True]  # cover from text, section/content from the cover
    assert t["fonts"] == {"title": "Noto Serif SC", "body": "Noto Sans SC"}
    sa = t["backgrounds"]["content"]["safe_area"]
    assert sa["w"] * sa["h"] > 0.5  # pixel safe area found the clean middle
    assert len(done["samples"]) == 6 and t["version"] == 2
    assert t["id"] in [x["id"] for x in client.get("/api/templates").json()]
    assert client.patch(f"/api/templates/{t['id']}", json={"name": "改名"}).json()["name"] == "改名"
    assert client.delete(f"/api/templates/{t['id']}").json()["ok"]
    assert t["id"] not in [x["id"] for x in client.get("/api/templates").json()]


V2 = {
    "version": 2, "name": "v2 测试", "source": "imported", "style_brief": "",
    "palette": {"bg": "#F7F6F1", "primary": "#5E7A02", "secondary": "#8E9B03", "accent": "#B85C4B", "text": "#263022", "text_muted": "#4F5A48"},
    "fonts": {"title": "Noto Sans SC", "body": "Noto Sans SC"},
    "backgrounds": {"cover": {"src": "cover.png", "color": "#F7F6F1", "is_dark": False, "safe_area": {"x": 0.1, "y": 0.1, "w": 0.8, "h": 0.8}},
                    "section": {"src": None, "color": "#EEF0E6", "is_dark": False},
                    "content": {"src": None, "color": "#F7F6F1", "is_dark": False, "safe_area": {"x": 0.03, "y": 0.04, "w": 0.94, "h": 0.92}},
                    "end": {"src": "end.png", "color": "#F7F6F1", "is_dark": False}},
    "decor": {"content": [
        {"type": "shape", "x": 12, "y": 12, "w": 1256, "h": 696, "shape": {"kind": "rect", "fill": None, "stroke": "#8E9B03", "stroke_width": 2}},
        {"type": "image", "x": 1090, "y": 560, "w": 166, "h": 140, "image": {"src": "decor/plant-1.png", "fit": "contain"}}]},
    "slots": {"content": {
        "title": {"x": 46, "y": 32, "w": 900, "h": 78, "align": "left", "color": "#49600B",
                  "box": {"fill": "#E9EEDF", "stroke": "#8E9B03", "stroke_width": 2, "radius": 14, "pad_x": 28, "hug": True}},
        "page_number": {"x": 1150, "y": 44, "w": 70, "h": 28, "align": "right"},
        "body": {"x": 70, "y": 140, "w": 1000, "h": 520}}},
    "components": {"card": {"fill": "#FFFFFF", "stroke": "#B5C18A", "stroke_width": 2, "radius": 24}, "band": {"fill": "#5E7A02", "text": "#FFFFFF"},
                   "callout": {"fill": "#DCE3D2", "radius": 14}, "accents": ["#5E7A02", "#B85C4B", "#C3913C"]},
}


@pytest.fixture()
def v2_template(client):
    from app.config import get_settings
    d = get_settings().data_path / "templates" / "v2test"
    (d / "decor").mkdir(parents=True)
    for name in ("cover.png", "end.png"):
        Image.new("RGB", (160, 90), "#F7F6F1").save(d / name)
    Image.new("RGBA", (166, 140), (90, 140, 60, 200)).save(d / "decor" / "plant-1.png")
    (d / "template.json").write_text(json.dumps(V2, ensure_ascii=False), encoding="utf-8")
    return "v2test"


def test_template_v2_engine(client, v2_template):
    from app.layout.engine import layout_slide, theme_for
    from app.layout.samples import SAMPLES
    from app.services.templates import load_template
    t = load_template(v2_template)
    th = theme_for(t)
    s = layout_slide({**SAMPLES["cards"], "takeaway": "结论"}, t, th, {}, page_index=5)
    decor = [e for e in s["elements"] if e.get("role") == "decor"]
    assert len(decor) == 2 and all(e["locked"] for e in decor) and s["elements"][:2] == decor  # drawn first, locked
    assert decor[1]["image"]["src"] == "/assets/templates/v2test/decor/plant-1.png"
    assert client.get(decor[1]["image"]["src"]).status_code == 200  # template sub-directory is served
    box = next(e for e in s["elements"] if e.get("role") == "title_box")
    title = next(e for e in s["elements"] if e.get("role") == "title")
    assert box["x"] == 46 and box["y"] == 32 and 240 <= box["w"] < 900  # hugs a short title
    assert box["shape"]["fill"] == "#E9EEDF" and box["shape"]["stroke"] == "#8E9B03"
    assert box["x"] + 28 == title["x"] and title["y"] > box["y"] and title["y"] + title["h"] <= box["y"] + box["h"]
    assert title["text"]["color"] == "#49600B"
    pn = next(e for e in s["elements"] if e.get("role") == "page_number")
    assert (pn["x"], pn["y"], pn["text"]["paragraphs"][0]["text"]) == (1150, 44, "05")
    cards = [e for e in s["elements"] if e.get("role") == "card"]
    assert cards and all(c["shape"]["fill"] == "#FFFFFF" and c["shape"]["stroke"] == "#B5C18A" and c["shape"]["radius"] == 24 for c in cards)
    assert all(70 <= c["x"] and c["x"] + c["w"] <= 1070 and c["y"] >= 140 for c in cards)  # inside the body slot
    assert next(e for e in s["elements"] if e.get("role") == "takeaway_box")["shape"]["fill"] == "#DCE3D2"
    table = layout_slide(SAMPLES["table"], t, th, {})
    assert next(e for e in table["elements"] if e.get("role") == "header_band")["shape"]["fill"] == "#5E7A02"
    stats = layout_slide(SAMPLES["stats"], t, th, {})
    from app.layout.color import contrast
    vals = [e["text"]["color"] for e in stats["elements"] if e.get("role") == "stat_value"]
    assert vals[:2] == ["#5E7A02", "#B85C4B"] and vals[2] != "#C3913C" and contrast(vals[2], "#F7F6F1") >= 3  # 2.4:1 -> darkened
    # a long title goes to two lines and the box grows
    long = layout_slide({**SAMPLES["bullets"], "title": "很长的标题" * 6}, t, th, {})
    lbox = next(e for e in long["elements"] if e.get("role") == "title_box")
    assert lbox["w"] == 900 and lbox["h"] > 78 and not long["overflow"]
    # backgrounds: end uses its own, toc falls back to content; cover / section / end get no decor and no page number
    assert layout_slide(SAMPLES["end"], t, th, {})["background"]["image"] == "/assets/templates/v2test/end.png"
    toc = layout_slide(SAMPLES["toc"], t, th, {})
    assert toc["background"]["image"] is None and toc["background"]["color"] == "#F7F6F1"
    for k in ("cover", "section", "end"):
        assert not any(e.get("role") in ("decor", "page_number") for e in layout_slide(SAMPLES[k], t, th, {})["elements"])
    info = client.get("/api/templates").json()
    v2 = next(x for x in info if x["id"] == "v2test") if any(x["id"] == "v2test" for x in info) else None
    from app.services.templates import info as tinfo
    data = tinfo(t)
    assert data["version"] == 2 and data["decor"] and data["slots"] and data["components"] and "end" in data["previews"]
    assert v2 is None or v2["version"] == 2


def test_template_v1_unchanged(client):
    from app.layout.engine import layout_slide, theme_for
    from app.layout.samples import SAMPLES
    from app.services.templates import load_template
    t = load_template("mist-paper")
    assert "version" not in t or t.get("version") in (1, 2)
    s = layout_slide(SAMPLES["end"], t, theme_for(t), {})
    assert s["background"]["image"] == "/assets/templates/mist-paper/cover.jpg"  # end -> cover
    assert layout_slide(SAMPLES["toc"], t, theme_for(t), {})["background"]["image"] == "/assets/templates/mist-paper/content.jpg"
