import itertools

import pytest

from app.layout.engine import layout_slide, theme_for
from app.layout.measure import wrap
from app.schemas.content import validate
from app.services.fonts import manifest
from app.services.templates import load_template

pytestmark = pytest.mark.skipif(not manifest(), reason="fonts not downloaded (python scripts/fetch_fonts.py)")

ZH = "生成艺术让规则简单的代码长出丰富多变的画面每次运行结果都不同观众的参与也会改变它的形态"


def s(n: int) -> str:
    return (ZH * 5)[:n]


IMG = {"img1": {"url": "/assets/x.png", "width": 1600, "height": 900, "source": {"site_name": "新华网"}},
       "img2": {"url": "/assets/y.png", "width": 800, "height": 1000}}

MIN = {
    "cover": {"layout": "cover", "title": "短标题", "notes": "n"},
    "toc": {"layout": "toc", "points": ["一"], "notes": "n"},
    "section": {"layout": "section", "title": "背景", "notes": "n"},
    "bullets": {"layout": "bullets", "title": "要点", "points": ["一条"], "notes": "n"},
    "cards": {"layout": "cards", "title": "卡片", "items": [{"title": "A", "text": "a"}, {"title": "B", "text": "b"}], "notes": "n"},
    "image_text": {"layout": "image_text", "title": "图文", "points": ["一条"], "image": {"asset_id": "img2"}, "notes": "n"},
    "big_image": {"layout": "big_image", "title": "大图", "image": {"asset_id": "img1"}, "notes": "n"},
    "statement": {"layout": "statement", "statement": "一句话", "notes": "n"},
    "end": {"layout": "end", "notes": "n"},
}
MAX = {
    "cover": {"layout": "cover", "title": s(24), "subtitle": s(40), "notes": "n"},
    "toc": {"layout": "toc", "title": s(24), "points": [s(24)] * 8, "notes": "n"},
    "section": {"layout": "section", "title": s(24), "subtitle": s(40), "notes": "n"},
    "bullets": {"layout": "bullets", "title": s(24), "points": [s(50)] * 6, "notes": "n"},
    "cards": {"layout": "cards", "title": s(24), "items": [{"title": s(12), "text": s(60)}] * 4, "notes": "n"},
    "image_text": {"layout": "image_text", "title": s(24), "points": [s(50)] * 4, "image": {"asset_id": "img1"},
                   "caption": s(30), "notes": "n"},
    "big_image": {"layout": "big_image", "title": s(24), "image": {"asset_id": "img1"}, "caption": s(40), "notes": "n"},
    "statement": {"layout": "statement", "statement": s(40), "subtitle": s(40), "notes": "n"},
    "end": {"layout": "end", "title": s(24), "subtitle": s(40), "notes": "n"},
}
TEMPLATES = ["plain", "morandi-watercolor", "mist-paper", "deep-blue-tech"]


def overlaps(a, b) -> bool:
    return a["x"] < b["x"] + b["w"] and b["x"] < a["x"] + a["w"] and a["y"] < b["y"] + b["h"] and b["y"] < a["y"] + a["h"]


@pytest.mark.parametrize("tid,kind,layout", [(t, k, l) for t, k, l in itertools.product(TEMPLATES, ["min", "max"], MIN)])
def test_layout_fits(tid, kind, layout):
    content = (MIN if kind == "min" else MAX)[layout]
    assert validate(content, set(IMG)) == []
    t = load_template(tid)
    slide = layout_slide(content, t, theme_for(t), IMG)
    assert not slide["overflow"], (tid, kind, layout)
    texts = [e for e in slide["elements"] if e["type"] == "text"]
    assert texts
    for e in slide["elements"]:
        assert 0 <= e["x"] and 0 <= e["y"] and e["x"] + e["w"] <= 1280 and e["y"] + e["h"] <= 720, (layout, e)
    for a, b in itertools.combinations(texts + [e for e in slide["elements"] if e["type"] == "image"], 2):
        assert not overlaps(a, b), (tid, kind, layout, a.get("role"), b.get("role"))
    if layout == "cards":
        shapes = [e for e in slide["elements"] if e["type"] == "shape"]
        for tx in texts[1:]:
            assert any(sh["x"] <= tx["x"] and tx["x"] + tx["w"] <= sh["x"] + sh["w"] and sh["y"] <= tx["y"]
                       and tx["y"] + tx["h"] <= sh["y"] + sh["h"] for sh in shapes)


def test_overflow_detected():
    t = load_template("plain")
    c = {"layout": "bullets", "title": "x", "points": [s(50) * 3] * 6, "notes": "n"}
    assert layout_slide(c, t, theme_for(t), IMG)["overflow"]


def test_validate_limits():
    assert validate({"layout": "bullets", "title": s(30), "points": ["a"], "notes": "n"})
    assert validate({"layout": "image_text", "title": "a", "points": ["a"], "notes": "n"})
    assert validate({"layout": "cards", "title": "a", "items": [{"title": "a", "text": "b"}], "notes": "n"})


def test_wrap_rules():
    lines = wrap("春眠不觉晓，处处闻啼鸟。夜来风雨声，花落知多少。", "Noto Sans SC", False, 24, 24 * 6 / 0.96)
    assert all(not ln.startswith(("，", "。")) for ln in lines)
    lines = wrap("hello wonderful world of generative art", "Noto Sans SC", False, 24, 200)
    assert all(" " not in ln.strip() or len(ln.split()) >= 1 for ln in lines)
    assert "wonderful" in "".join(lines)
    assert not any(ln.endswith("wonder") for ln in lines)


@pytest.mark.parametrize("tid", TEMPLATES)
def test_number_and_text_contrast(tid):
    from app.layout.color import contrast
    from app.layout.engine import background_color
    t = load_template(tid)
    for c, kind in ((MAX["toc"], "content"), (MAX["section"], "section")):
        s = layout_slide(c, t, theme_for(t), IMG, 3)
        bg = background_color(t, kind)
        for e in s["elements"]:
            if e["type"] != "text":
                continue
            ratio = contrast(e["text"]["color"], bg)
            assert ratio >= (3.0 if e["role"] == "number" else 4.5), (tid, e["role"], e["text"]["color"], bg, round(ratio, 2))


def test_density_and_vertical_distribution():
    t = load_template("morandi-watercolor")
    s = layout_slide({"layout": "bullets", "title": "为什么做生成艺术", "points": ["规则简单结果丰富", "每次运行都不同", "观众可以参与"], "notes": "n"},
                     t, theme_for(t), IMG)
    title, body = [e for e in s["elements"] if e["type"] == "text"]
    assert body["text"]["size"] >= 28
    gap_above = body["y"] - (title["y"] + title["h"])
    assert gap_above > 60  # short content is moved towards the optical centre, not stuck under the title
    c = layout_slide(MIN["cards"], t, theme_for(t), IMG)
    card = next(e for e in c["elements"] if e["type"] == "shape")
    assert card["h"] < 250  # cards shrink to their content
    assert next(e for e in c["elements"] if e.get("role") == "item_text")["text"]["size"] >= 22
