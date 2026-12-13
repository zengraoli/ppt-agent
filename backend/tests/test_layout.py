import itertools

import pytest

from app.layout.engine import layout_slide, theme_for
from app.layout.measure import wrap
from app.schemas.content import CONTENT_LAYOUTS, too_little, validate
from app.services.fonts import manifest
from app.services.templates import load_template

pytestmark = pytest.mark.skipif(not manifest(), reason="fonts not downloaded (python scripts/fetch_fonts.py)")

ZH = "生成艺术让规则简单的代码长出丰富多变的画面每次运行结果都不同观众的参与也会改变它的形态"


def s(n: int) -> str:
    return (ZH * 5)[:n]


IMG = {"img1": {"url": "/assets/x.png", "width": 1600, "height": 900, "source": {"site_name": "新华网"}},
       "img2": {"url": "/assets/y.png", "width": 800, "height": 1000}}
ICONS = ["key", "lock", "shield-alert", "globe", "no-such-icon"]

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
    "flow": {"layout": "flow", "title": "流程", "steps": [{"title": "一"}, {"title": "二"}, {"title": "三"}], "notes": "n"},
    "timeline": {"layout": "timeline", "title": "时间线", "steps": [{"title": "一"}, {"title": "二"}, {"title": "三"}], "notes": "n"},
    "table": {"layout": "table", "title": "表格", "table": {"columns": ["A", "B"], "rows": [["1", "2"], ["3", "4"]]}, "notes": "n"},
    "compare": {"layout": "compare", "title": "对比", "columns": [{"title": "左", "items": [{"title": "a"}, {"title": "b"}]},
                                                               {"title": "右", "items": [{"title": "c"}, {"title": "d"}]}], "notes": "n"},
    "phases": {"layout": "phases", "title": "阶段", "steps": [{"title": "一"}, {"title": "二"}], "notes": "n"},
    "icon_cards": {"layout": "icon_cards", "title": "图标", "items": [{"title": "A", "text": "a"}, {"title": "B", "text": "b", "icon": "key"}], "notes": "n"},
    "stats": {"layout": "stats", "title": "数字", "stats": [{"value": "1", "label": "a"}, {"value": "2", "label": "b"}], "notes": "n"},
}
FRAME = {"lead": s(42), "takeaway": s(40), "source": "来源：" + s(30)}
MAX = {
    "cover": {"layout": "cover", "title": s(28), "subtitle": s(40), "notes": "n"},
    "toc": {"layout": "toc", "title": s(24), "points": [s(24)] * 8, "notes": "n"},
    "section": {"layout": "section", "title": s(28), "subtitle": s(40), "notes": "n"},
    "bullets": {"layout": "bullets", "title": s(28), "points": [s(70)] * 6, "notes": "n"},
    "cards": {"layout": "cards", "title": s(28), "items": [{"title": s(14), "text": s(80)}] * 4, "notes": "n"},
    "image_text": {"layout": "image_text", "title": s(28), "points": [s(60)] * 5, "image": {"asset_id": "img1"},
                   "caption": s(30), "notes": "n"},
    "big_image": {"layout": "big_image", "title": s(28), "image": {"asset_id": "img1"}, "caption": s(40), "notes": "n"},
    "statement": {"layout": "statement", "statement": s(40), "subtitle": s(40), "notes": "n"},
    "end": {"layout": "end", "title": s(28), "subtitle": s(40), "notes": "n"},
    "flow": {"layout": "flow", "title": s(28), "steps": [{"title": s(10), "text": s(40), "icon": ICONS[i]} for i in range(5)], "notes": "n"},
    "timeline": {"layout": "timeline", "title": s(28), "steps": [{"label": "2019.03", "title": s(12), "text": s(56)}] * 5, "notes": "n"},
    "table": {"layout": "table", "title": s(28), "table": {"columns": [s(8)] * 4, "rows": [[s(10), s(30), s(30), s(30)]] * 5}, "notes": "n"},
    "compare": {"layout": "compare", "title": s(28), "columns": [{"title": s(16), "items": [{"title": s(14), "text": s(44)}] * 4}] * 2, "notes": "n"},
    "phases": {"layout": "phases", "title": s(28), "steps": [{"label": s(12), "title": s(14), "points": [s(30)] * 4}] * 4, "notes": "n"},
    "icon_cards": {"layout": "icon_cards", "title": s(28), "items": [{"title": s(14), "text": s(80), "icon": ICONS[i]} for i in range(4)], "notes": "n"},
    "stats": {"layout": "stats", "title": s(28), "stats": [{"value": "2048 位", "label": s(14), "text": s(36)}] * 4, "notes": "n"},
}
# typical density (about 150-300 characters) for the lead / takeaway / source combinations
MID = {
    "bullets": {"layout": "bullets", "title": s(20), "points": [s(45)] * 4, "notes": "n"},
    "cards": {"layout": "cards", "title": s(20), "items": [{"title": s(10), "text": s(60)}] * 3, "notes": "n"},
    "image_text": {"layout": "image_text", "title": s(20), "points": [s(40)] * 4, "image": {"asset_id": "img1"}, "notes": "n"},
    "table": {"layout": "table", "title": s(20), "table": {"columns": [s(6)] * 4, "rows": [[s(8), s(18), s(18), s(18)]] * 4}, "notes": "n"},
    "flow": {"layout": "flow", "title": s(20), "steps": [{"title": s(8), "text": s(34), "icon": "key"}] * 4, "notes": "n"},
}
TEMPLATES = ["plain", "morandi-watercolor", "mist-paper", "deep-blue-tech"]
# px ranges per role on content pages (1 px = 0.75 pt): body text 12-16 pt, titles 26-30 pt
SIZE = {"title": (36, 40), "lead": (18, 20), "takeaway": (16, 19), "source": (13, 15), "page_number": (13, 15),
        "body": (16, 21.4), "item_text": (16, 21.4), "step_text": (16, 21.4), "cell": (16, 21.4), "header": (16, 24),
        "item_title": (17, 24), "step_title": (17, 24), "stat_value": (56, 96)}
IN_CARD = {"cards", "flow", "phases", "compare", "icon_cards"}


def overlaps(a, b) -> bool:
    return a["x"] < b["x"] + b["w"] and b["x"] < a["x"] + a["w"] and a["y"] < b["y"] + b["h"] and b["y"] < a["y"] + a["h"]


def inside(a, b) -> bool:
    return b["x"] <= a["x"] and a["x"] + a["w"] <= b["x"] + b["w"] and b["y"] <= a["y"] and a["y"] + a["h"] <= b["y"] + b["h"]


def check(slide, layout, tag):
    assert not slide["overflow"], tag
    texts = [e for e in slide["elements"] if e["type"] == "text"]
    assert texts
    for e in slide["elements"]:
        if e["type"] == "shape" and e["shape"]["kind"] == "line":
            xs, ys = sorted([e["x"], e["x"] + e["w"]]), sorted([e["y"], e["y"] + e["h"]])
            assert 0 <= xs[0] and xs[1] <= 1280 and 0 <= ys[0] and ys[1] <= 720, (tag, e)
        else:
            assert 0 <= e["x"] and 0 <= e["y"] and e["x"] + e["w"] <= 1280 and e["y"] + e["h"] <= 720, (tag, e)
    solid = texts + [e for e in slide["elements"] if e["type"] in ("image", "icon")]
    for a, b in itertools.combinations(solid, 2):
        assert not overlaps(a, b), (tag, a.get("role"), b.get("role"), a.get("text", {}).get("paragraphs"), b.get("text", {}).get("paragraphs"))
    if layout in CONTENT_LAYOUTS:
        for e in texts:
            lo, hi = SIZE.get(e["role"], (0, 999))
            assert lo <= e["text"]["size"] <= hi, (tag, e["role"], e["text"]["size"])
        assert sum(1 for e in texts if e["role"] == "page_number") == 1, tag
    if layout in IN_CARD:
        cards = [e for e in slide["elements"] if e.get("role") == "card"]
        for tx in texts:
            if tx["role"] in ("item_title", "item_text", "step_title", "step_text", "number", "header", "label"):
                assert any(inside(tx, c) for c in cards), (tag, tx["role"])


@pytest.mark.parametrize("tid,kind,layout", [(t, k, l) for t, k, l in itertools.product(TEMPLATES, ["min", "max"], MIN)])
def test_layout_fits(tid, kind, layout):
    content = (MIN if kind == "min" else MAX)[layout]
    assert validate(content, set(IMG)) == [], validate(content, set(IMG))
    t = load_template(tid)
    check(layout_slide(content, t, theme_for(t), IMG, page_index=4), layout, (tid, kind, layout))


@pytest.mark.parametrize("layout,combo", [(l, c) for l in ("bullets", "cards", "image_text", "table", "flow")
                                          for c in itertools.product([0, 1], repeat=3)])
def test_page_frame_combinations(layout, combo):
    """Every combination of lead / takeaway / source with the most content: no overlap, inside the canvas."""
    c = dict(MID[layout])
    for on, key in zip(combo, ("lead", "takeaway", "source")):
        if on:
            c[key] = FRAME[key]
    t = load_template("mist-paper")
    slide = layout_slide(c, t, theme_for(t), IMG, page_index=2)
    check(slide, layout, (layout, combo))
    roles = {e.get("role") for e in slide["elements"]}
    assert ("lead" in roles) == bool(combo[0]) and ("takeaway" in roles) == bool(combo[1]) and ("source" in roles) == bool(combo[2])
    body = [e for e in slide["elements"] if e.get("role") not in ("title", "page_number", "lead", "takeaway", "takeaway_box", "source")]
    tk = next((e for e in slide["elements"] if e.get("role") == "takeaway_box"), None)
    src = next((e for e in slide["elements"] if e.get("role") == "source"), None)
    for e in body:
        bottom = e["y"] + max(e["h"], 0)
        if tk:
            assert bottom <= tk["y"], (layout, combo, e.get("role"))
        if src:
            assert bottom <= src["y"], (layout, combo, e.get("role"))


def test_unknown_icon_is_dropped():
    t = load_template("plain")
    c = dict(MAX["icon_cards"])
    slide = layout_slide(c, t, theme_for(t), IMG)
    names = [e["icon"]["name"] for e in slide["elements"] if e["type"] == "icon"]
    assert names == ["key", "lock", "shield-alert", "globe"]
    flow = layout_slide(MAX["flow"], t, theme_for(t), IMG)
    assert len([e for e in flow["elements"] if e["type"] == "icon"]) == 4
    arrows = [e for e in flow["elements"] if e.get("role") == "arrow"]
    assert len(arrows) == 4 and all(a["shape"].get("arrow") == "end" for a in arrows)


def test_table_cells_and_column_widths():
    t = load_template("plain")
    slide = layout_slide(MAX["table"], t, theme_for(t), IMG)
    cells = [e for e in slide["elements"] if e.get("role") == "cell"]
    assert len(cells) == 20 and len([e for e in slide["elements"] if e.get("role") == "header"]) == 4
    assert all(e["text"]["size"] == cells[0]["text"]["size"] for e in cells)  # one size for the whole table
    assert cells[0]["w"] < cells[1]["w"]  # the short first column is narrower
    assert all(cells[i]["text"]["bold"] for i in range(0, 20, 4))


def test_page_numbers_only_on_content_pages():
    t = load_template("plain")
    for lay in ("cover", "section", "end"):
        sl = layout_slide(MIN[lay], t, theme_for(t), IMG, page_index=3)
        assert not any(e.get("role") == "page_number" for e in sl["elements"])
    sl = layout_slide(MIN["bullets"], t, theme_for(t), IMG, page_index=7)
    assert next(e for e in sl["elements"] if e.get("role") == "page_number")["text"]["paragraphs"][0]["text"] == "07"


def test_renumber_after_edits():
    from app.services.deck_ops import renumber
    t = load_template("plain")
    contents = [MIN["cover"], MIN["bullets"], MIN["flow"], MIN["table"], MIN["end"]]
    deck = {"slides": [layout_slide(c, t, theme_for(t), IMG, page_index=i + 1) for i, c in enumerate(contents)]}
    deck["slides"].insert(1, deck["slides"].pop(3))  # move table to position 2
    deck["slides"].pop(3)  # delete the flow page
    renumber(deck)
    nums = [[e["text"]["paragraphs"][0]["text"] for e in s["elements"] if e.get("role") == "page_number"] for s in deck["slides"]]
    assert nums == [[], ["02"], ["03"], []]


def test_overflow_detected():
    t = load_template("plain")
    c = {"layout": "bullets", "title": "x", "points": [s(70) * 3] * 6, "notes": "n"}
    assert layout_slide(c, t, theme_for(t), IMG)["overflow"]


def test_validate_hard_and_soft():
    # soft: up to 20 % over the reference limit is accepted by validation
    assert validate({"layout": "bullets", "title": s(33), "points": [s(84)], "notes": "n"}) == []
    # hard: more than 20 % over, wrong counts, missing fields, ragged table rows
    assert validate({"layout": "bullets", "title": s(34), "points": ["a"], "notes": "n"})
    assert validate({"layout": "image_text", "title": "a", "points": ["a"], "notes": "n"})
    assert validate({"layout": "cards", "title": "a", "items": [{"title": "a", "text": "b"}], "notes": "n"})
    assert validate({"layout": "flow", "title": "a", "steps": [{"title": "x"}] * 6, "notes": "n"})
    assert validate({"layout": "compare", "title": "a", "columns": [{"title": "x", "items": [{"title": "a"}, {"title": "b"}]}], "notes": "n"})
    errs = validate({"layout": "table", "title": "a", "table": {"columns": ["a", "b", "c"], "rows": [["1", "2", "3"], ["1", "2"]]}, "notes": "n"})
    assert any("不一致" in e for e in errs)
    assert validate({"layout": "stats", "title": "a", "notes": "n"})
    assert validate({"layout": "pyramid", "notes": "n"})


def test_too_little():
    assert too_little({"layout": "bullets", "title": "很长的标题" * 10, "points": ["短"]}) == 1
    assert too_little({"layout": "cover", "title": "x"}) is None
    assert too_little(MAX["table"]) is None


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
    for c, kind in ((MAX["toc"], "toc"), (MAX["section"], "section")):
        s_ = layout_slide(c, t, theme_for(t), IMG, 3)
        bg = background_color(t, kind)
        for e in s_["elements"]:
            if e["type"] != "text":
                continue
            ratio = contrast(e["text"]["color"], bg)
            assert ratio >= (3.0 if e["role"] == "number" else 4.5), (tid, e["role"], e["text"]["color"], bg, round(ratio, 2))


def test_vertical_distribution():
    t = load_template("morandi-watercolor")
    sl = layout_slide({"layout": "bullets", "title": "为什么做生成艺术", "points": ["规则简单结果丰富", "每次运行都不同", "观众可以参与"], "notes": "n"},
                      t, theme_for(t), IMG)
    title = next(e for e in sl["elements"] if e.get("role") == "title")
    body = next(e for e in sl["elements"] if e.get("role") == "body")
    assert body["text"]["size"] == 21
    assert body["y"] - (title["y"] + title["h"]) > 60  # short content is moved towards the optical centre
    c = layout_slide(MIN["cards"], t, theme_for(t), IMG)
    card = next(e for e in c["elements"] if e.get("role") == "card")
    assert card["h"] < 250  # cards shrink to their content


@pytest.mark.parametrize("tid", TEMPLATES)
def test_component_contrast(tid):
    """Bands, cards, callouts and accents of the built-in templates (incl. the dark one) are readable."""
    from app.layout.color import contrast
    from app.layout.engine import make_ctx
    t = load_template(tid)
    c = make_ctx(t, theme_for(t), "content", {}, 1, 1)
    assert contrast(c.band_text, c.band) >= 4.5
    assert contrast(c.text_on(c.card), c.card) >= 4.5 and contrast(c.text_on(c.card, True), c.card) >= 4.5
    assert contrast(c.text_on(c.callout), c.callout) >= 4.5
    assert all(contrast(a, c.bg) >= 3 for a in c.accents) and all(contrast(a, c.card) >= 3 for a in c.accents)
    assert t.get("version") == 2 and t.get("components") and t["slots"]["content"].get("page_number")
