"""v0.3.1 Phase 2: HTML -> elements, back to HTML, fixes and checks, style / frame, editable export (task doc 6-9)."""
import copy
import importlib.util
import json
from pathlib import Path

import pytest

from app.layout import free
from app.layout.engine import CONTENT_LAYOUTS, compose_free, free_frame, layout_slide, section_indices, theme_for
from app.layout.samples import sample_contents
from app.services.fonts import manifest
from app.services.templates import PLAIN, deck_template, load_template

pytestmark = pytest.mark.skipif(not manifest(), reason="fonts not downloaded")

ROOT = Path(__file__).resolve().parents[2]
FIX = Path(__file__).parent / "fixtures" / "free"
INDEX = json.loads((FIX / "index.json").read_text(encoding="utf-8"))
SPEC = {"text": "#222222", "rule": "#CCCCCC", "body_font": "Noto Sans SC", "title_font": "Noto Sans SC",
        "can_bold": ["Noto Sans SC", "Noto Serif SC"]}
BODY = {"x": 64, "y": 150, "w": 1152, "h": 480}
IMG = {"a1": {"url": "/assets/a1.png", "width": 1600, "height": 900}}


def page(*rows, w=1152, h=480):
    return f"<div class='page' style='width:{w}px;height:{h}px'>" + "".join(rows) + "</div>"


def text(style, *ps, valign="top"):
    return f"<div data-el='text' data-valign='{valign}' style='{style}'>" + "".join(ps) + "</div>"


def parse(html, body=BODY, images=IMG):
    return free.parse(html, SPEC, body, images)


def fixture_frame(fx):
    imgs = fx["brief"].get("images") or []
    info = {i["asset_id"]: {"url": "/assets/sample.png", "width": i["width"], "height": i["height"]} for i in imgs}
    frame = {"kind": fx["kind"], "body": fx["body"], "spec": fx["spec"], "background": {"color": fx["background"]}, "frame": []}
    return frame, imgs, info


# ================================================================================================== F1 parse
def test_each_element_type():
    els, notes, probs = parse(page(
        "<div data-el='shape' style='left:10px;top:20px;width:300px;height:200px;background:#ffffff;border:1px solid #AAB2BD;border-radius:16px;opacity:0.8'></div>",
        "<div data-el='shape' style='left:400px;top:20px;width:80px;height:80px;background:#335693;border-radius:50%'></div>",
        text("left:30px;top:40px;width:260px;height:60px;text-align:center",
             "<p style='font-size:24px;color:#3A3A3A;font-weight:700;line-height:1.3'>小标题</p>",
             "<p data-bullet style='font-size:18px;margin-top:8px'>正文 <b>加粗</b> 和 <span style='color:#CC3300'>换色</span></p>", valign="middle"),
        "<div data-el='icon' data-name='key' style='left:40px;top:120px;width:40px;height:32px;color:#335693'></div>",
        "<img data-el='image' data-asset='a1' style='left:600px;top:20px;width:320px;height:180px;object-fit:contain;border-radius:8px'>",
        "<div data-el='line' data-x1='10' data-y1='300' data-x2='310' data-y2='300' data-arrow='end' style='color:#888888;border-width:3px'></div>"))
    assert probs == [] and notes == []
    card, dot, tb, ic, im, ln = els
    assert all(e["role"] == "free" and e["id"] for e in els)
    assert (card["x"], card["y"], card["w"], card["h"]) == (74, 170, 300, 200)  # body offset added
    assert card["shape"] == {"kind": "rect", "fill": "#FFFFFF", "stroke": "#AAB2BD", "stroke_width": 1.0, "radius": 16, "opacity": 0.8}
    assert dot["shape"]["kind"] == "ellipse"
    t = tb["text"]
    assert t["align"] == "center" and t["valign"] == "middle" and t["size"] == 24 and t["bold"] is True and t["line_height"] == 1.3
    p1 = t["paragraphs"][1]
    assert p1["bullet"] and p1["space_before"] == 8 and p1["size"] == 18 and p1["bold"] is False
    assert p1["runs"] == [{"text": "正文 "}, {"text": "加粗", "bold": True}, {"text": " 和 "}, {"text": "换色", "color": "#CC3300"}]
    assert "space_before" not in t["paragraphs"][0]
    assert (ic["w"], ic["h"], ic["x"], ic["y"]) == (32, 32, 64 + 40 + 4, 150 + 120)  # square, centred
    assert im["image"] == {"src": "/assets/a1.png", "fit": "contain", "radius": 8, "asset_id": "a1"}
    assert ln["shape"] == {"kind": "line", "stroke": "#888888", "stroke_width": 3, "arrow": "end"} and (ln["w"], ln["h"]) == (300, 0)


@pytest.mark.parametrize("html,check", [
    ("```html\n" + page(text("left:0;top:0;width:200px;height:40px", "<p>代码块</p>")) + "\n```\n多余的话", lambda els, n: els[0]["text"]["paragraphs"][0]["text"] == "代码块"),
    (page(text("left:0;top:0;width:200px;height:60px", "<p>  多个\n  空白&nbsp;合并  </p>")), lambda els, n: els[0]["text"]["paragraphs"][0]["text"] == "多个 空白 合并"),
    (page(text("left:0;top:0;width:200px;height:40px", "<p style='color:rgb(255,0,0)'>a</p><p style='color:#abc'>b</p><p style='color:white'>c</p>")),
     lambda els, n: [p["color"] for p in els[0]["text"]["paragraphs"]] == ["#FF0000", "#AABBCC", "#FFFFFF"]),
    (page(text("left:0;top:0;width:200px;height:40px", "<p style='color:hsl(1,2%,3%)'>a</p>")),
     lambda els, n: els[0]["text"]["paragraphs"][0]["color"] == SPEC["text"] and any("颜色认不出" in x for x in n)),
    (page(text("left:0;top:0;width:200px;height:40px", "<p style='font-size:20px;line-height:30px'>a</p><p style='line-height:1.0'>b</p><p style='line-height:3'>c</p>")),
     lambda els, n: [p["line_height"] for p in els[0]["text"]["paragraphs"]] == [1.5, 1.15, 2.0]),
    (page(text("left:0;top:0;width:200px;height:40px", "<p>a</p><p style='margin:80px 0 0 0'>b</p>")),
     lambda els, n: els[0]["text"]["paragraphs"][1]["space_before"] == 60),
    (page(text("left:0;top:0;width:200px;height:40px;letter-spacing:2px", "<p>a</p>")), lambda els, n: any("不支持" in x for x in n)),
    (page(text("left:0;top:0;width:200px;height:90px", "<h2>块</h2><li>条</li>散文字")),
     lambda els, n: [p["text"] for p in els[0]["text"]["paragraphs"]] == ["块", "条", "散文字"] and els[0]["text"]["paragraphs"][1]["bullet"]),
    (page(text("left:0;top:0;width:200px;height:60px", "<p>上<br>下 <i>斜</i></p>")),
     lambda els, n: [p["text"] for p in els[0]["text"]["paragraphs"]] == ["上", "下 斜"] and any("<br>" in x for x in n)),
    (page(text("left:0;top:0;width:200px;height:40px", "<p style='font-family:Comic Sans'>a</p>")),
     lambda els, n: els[0]["text"]["paragraphs"][0]["font"] == "Noto Sans SC" and any("不在字体库" in x for x in n)),
    (page(text("left:0;top:0;width:200px;height:40px", "<p style='font-family:Smiley Sans Oblique;font-weight:700'>无粗体 <b>字</b></p>")),
     lambda els, n: els[0]["text"]["paragraphs"][0]["bold"] is False and "runs" not in els[0]["text"]["paragraphs"][0] and any("没有粗体" in x for x in n)),
    (page("<div data-el='icon' data-name='no-such-icon' style='left:0;top:0;width:20px;height:20px'></div>"), lambda els, n: els == [] and any("图标" in x for x in n)),
    (page("<div data-el='shape' style='left:0;top:0;width:20px;height:20px'></div>",
          "<div data-el='line' data-x1='5' data-y1='5' data-x2='5' data-y2='5'></div>"), lambda els, n: els == []),
    (page("<div data-el='shape' style='left:0;top:0;width:200px;height:100px;background:#eeeeee;border-radius:20%'></div>",
          "<div data-el='shape' style='left:0;top:0;width:200px;height:100px;background:#eeeeee;border-radius:90px'></div>",
          "<div data-el='line' data-x1='0' data-y1='0' data-x2='10' data-y2='0' style='border-width:20px'></div>"),
     lambda els, n: els[0]["shape"]["radius"] == 20 and els[1]["shape"]["radius"] == 50 and els[2]["shape"]["stroke_width"] == 8),
    (page("<div data-el='shape' style='left:-5px;top:0;width:200px;height:100px;background:#eeeeee'></div>"),
     lambda els, n: els[0]["x"] == BODY["x"] and any("已收回" in x for x in n)),
])
def test_lenient_rules(html, check):
    els, notes, probs = parse(html)
    assert probs == []
    assert check(els, notes), (els, notes)


@pytest.mark.parametrize("html,want", [
    ("没有任何标签", "没有根元素"),
    ("<div class='other'><div data-el='shape'></div></div>", "根元素不是"),
    (page("<section>文字</section>"), "类型不认识"),
    (page("<div data-el='shape' style='left:0;top:0;background:#eee'></div>"), "缺少位置"),
    (page("<div data-el='shape' style='left:0;top:0;width:1200px;height:100px;background:#eee'></div>"), "超出正文区域"),
    (page("<img data-el='image' data-asset='zz' style='left:0;top:0;width:100px;height:100px'>"), "不在这一页给出的图片里"),
])
def test_hard_parse_problems(html, want):
    _, _, probs = parse(html)
    assert any(want in p for p in probs), probs


@pytest.mark.parametrize("fx", INDEX, ids=[f["file"] for f in INDEX])
def test_phase0_fixtures_parse_as_in_the_experiment(fx):
    frame, imgs, info = fixture_frame(fx)
    r = free.process((FIX / fx["file"]).read_text(encoding="utf-8"), frame, fx["brief"]["content"], imgs, info)
    p0 = fx["phase0"]
    assert len(r["elements"]) == p0["elements"]
    later = [x for x in r["soft"] if "太小看不清" in x]  # round 8 added the "picture too small" check; Phase 0 had none
    assert r["hard"] == p0["hard"] and [x for x in r["soft"] if x not in later] == p0["soft"]
    assert r["notes"] == p0["notes"]
    assert r["stats"] == p0["stats"]


# ================================================================================================== F2 to_html
@pytest.mark.parametrize("fx", INDEX, ids=[f["file"] for f in INDEX])
def test_roundtrip_fixtures(fx):
    frame, imgs, info = fixture_frame(fx)
    els, _, _ = free.parse((FIX / fx["file"]).read_text(encoding="utf-8"), fx["spec"], fx["body"], info)
    again, notes, probs = free.parse(free.to_html(els, fx["body"]), fx["spec"], fx["body"], info)
    strip = lambda xs: [{k: v for k, v in e.items() if k != "id"} for e in xs]  # noqa: E731
    assert probs == [] and strip(again) == strip(els)


def test_roundtrip_after_manual_edits():
    from app.layout import richtext
    fx = next(f for f in INDEX if f["kind"] == "content")
    _, _, info = fixture_frame(fx)
    els, _, _ = free.parse((FIX / fx["file"]).read_text(encoding="utf-8"), fx["spec"], fx["body"], info)
    els[0]["x"] += 13
    els[0]["y"] += 7
    t = next(e for e in els if e["type"] == "text")
    t["text"]["paragraphs"] = richtext.set_text(t["text"], ["手动改过的文字 & <符号>"] + [p["text"] for p in t["text"]["paragraphs"][1:]])
    richtext.apply_style(t["text"], size=t["text"]["size"] + 2, color="#123456")
    again, _, probs = free.parse(free.to_html(els, fx["body"]), fx["spec"], fx["body"], info)
    assert probs == [] and effective(again) == effective(els)


def effective(els):
    """Elements with every paragraph's style resolved against its box: toolbar edits drop paragraph fields (5.4) that
    to_html() writes out in full, so after an edit the round trip is equal in effect, not in which fields are set."""
    out = []
    for e in els:
        e = {k: copy.deepcopy(v) for k, v in e.items() if k != "id"}
        if e["type"] == "text":
            t = e["text"]
            for p in t["paragraphs"]:
                for k in ("size", "color", "bold", "font", "line_height"):
                    p.setdefault(k, t[k])
                p.setdefault("bullet", False)
                for r in p.get("runs") or []:
                    for k in ("bold", "color"):
                        if r.get(k) == p[k]:
                            r.pop(k)
        out.append(e)
    return out


# ================================================================================================== F3 fit / contrast / check
def box_el(x, y, w, h, txt, size=18):
    return {"id": "t", "type": "text", "role": "free", "x": x, "y": y, "w": w, "h": h,
            "text": {"font": "Noto Sans SC", "size": size, "color": "#222222", "bold": False, "line_height": 1.5, "align": "left", "valign": "top",
                     "paragraphs": [{"text": txt, "size": size, "color": "#222222", "bold": False, "font": "Noto Sans SC", "line_height": 1.5}]}}


def card_el(x, y, w, h, fill="#F5F5F5"):
    return {"id": "c", "type": "shape", "role": "free", "x": x, "y": y, "w": w, "h": h, "shape": {"kind": "rect", "fill": fill}}


LONG = "以常见的 RSA-2048 为例：假设 AI 能以现实可承担的成本完成分解，所有使用它的系统会同时失去信任根。" * 2


def test_fit_grows_box():
    els, stats, probs = free.fit([card_el(64, 150, 400, 400), box_el(84, 170, 360, 27, LONG)], BODY)
    assert probs == [] and stats == {"grown": 1, "scale": 1.0} and els[1]["h"] > 27


def test_fit_shrinks_text():
    # needs ~5 lines of 27 px = 135; the card leaves 160-12-... room only after shrinking
    from app.layout.measure import text_height
    t = box_el(84, 170, 360, 40, LONG, size=20)
    need = text_height(t["text"], 360)[0]
    card = card_el(64, 150, 400, int(need * 0.93) + 32)
    els, stats, probs = free.fit([card, t], BODY)
    assert probs == [] and stats["scale"] < 1.0 and els[1]["text"]["paragraphs"][0]["size"] < 20


def test_fit_cannot_fit():
    els, stats, probs = free.fit([card_el(64, 150, 400, 80), box_el(84, 170, 360, 40, LONG * 3)], BODY)
    assert stats["scale"] == 0.85 and len(probs) == 1 and "放不下" in probs[0]


def test_contrast_fixed_on_card_only():
    light = box_el(84, 170, 300, 40, "浅色字")
    for p in light["text"]["paragraphs"]:
        p["color"] = "#EEEEEE"
    ok = box_el(84, 300, 300, 40, "深色字")
    els = [card_el(64, 150, 400, 100, fill="#FFFFFF"), light, ok]
    assert free.fix_contrast(els, "#FFFFFF") == 1 and els[1]["text"]["paragraphs"][0]["color"] != "#EEEEEE"
    assert els[2]["text"]["paragraphs"][0]["color"] == "#222222"


def chk(els, dcontent=None, kind="content", body=BODY, images=()):
    return free.check(els, body, kind, dcontent or {}, list(images), [])


def test_check_overlap():
    a, b = box_el(64, 150, 300, 300, "甲"), box_el(300, 400, 300, 220, "乙")
    hard, _ = chk([a, b], {"x": ["甲", "乙"]})
    assert any("重叠" in h for h in hard)
    b["x"] = 362  # 2 px overlap: allowed
    assert not any("重叠" in h for h in chk([a, b], {"x": ["甲", "乙"]})[0])


def test_check_text_over_icon_or_image():
    a = box_el(64, 150, 300, 400, "甲")
    icon = {"id": "i", "type": "icon", "role": "free", "x": 100, "y": 200, "w": 40, "h": 40, "icon": {"name": "key", "color": "#000000"}}
    assert any("压住了图标" in h for h in chk([a, icon], {"x": "甲"})[0])
    icon["x"] = 500
    assert not any("压住" in h for h in chk([a, icon], {"x": "甲"})[0])


def test_check_box_across_card_edge():
    card = card_el(64, 150, 300, 400)
    across = box_el(200, 200, 300, 100, "甲")
    assert any("横跨" in h for h in chk([card, across, box_el(64, 600, 10, 10, "乙")], {"x": ["甲"]})[0])
    inside = box_el(84, 200, 200, 100, "甲")
    assert not any("横跨" in h for h in chk([card, inside], {"x": "甲"})[0])


def test_check_missing_content_and_caption():
    hard, _ = chk([box_el(64, 150, 1152, 470, "第一条")], {"items": ["第一条", "第二条"]}, images=[{"asset_id": "a1", "caption": "图源：新华网"}])
    assert sum("缺少内容" in h for h in hard) == 2
    hard, _ = chk([box_el(64, 150, 1152, 470, "第一条 第二条 图源：新华网")], {"items": ["第一条", "第二条"], "layout": "cards", "icon": "key"},
                  images=[{"asset_id": "a1", "caption": "图源：新华网"}])
    assert not any("缺少" in h for h in hard)


def test_check_small_text_and_too_many_elements():
    assert any("小于 13" in h for h in chk([box_el(64, 150, 1152, 470, "甲", size=12)], {"x": "甲"})[0])
    assert not any("小于" in h for h in chk([box_el(64, 150, 1152, 470, "甲", size=13)], {"x": "甲"})[0])
    many = [card_el(64 + i, 150, 10, 470) for i in range(61)]
    assert any("超过 60" in h for h in chk(many)[0])
    assert not any("超过 60" in h for h in chk(many[:60])[0])


def test_check_empty_page():
    assert chk([])[0] == ["页面上没有任何元素"]


def test_check_soft_blank_bottom():
    _, soft = chk([box_el(64, 150, 1152, 300, "甲")], {"x": "甲"})
    assert any("下方空着" in s for s in soft)
    _, soft = chk([box_el(64, 150, 1152, 380, "甲")], {"x": "甲"})
    assert not any("下方空着" in s for s in soft)


def test_check_soft_edge_on_full_pages():
    full = {"x": 0, "y": 0, "w": 1280, "h": 720}
    _, soft = chk([box_el(20, 300, 600, 80, "甲")], {"x": "甲"}, kind="full", body=full)
    assert any("边缘" in s for s in soft)
    _, soft = chk([box_el(80, 300, 600, 80, "甲")], {"x": "甲"}, kind="full", body=full)
    assert not soft


def test_check_soft_extra_text():
    _, soft = chk([box_el(64, 150, 1152, 470, "甲" + "多出来的文字" * 5)], {"x": "甲"})
    assert any("多出了" in s for s in soft)
    _, soft = chk([box_el(64, 150, 1152, 470, "步骤 1 甲")], {"x": "甲"})
    assert not any("多出了" in s for s in soft)


# ================================================================================================== F4 style, template, frame
FONTS = [{"family": "Noto Sans SC", "category": "sans", "bold": True}, {"family": "Ma Shan Zheng", "category": "brush", "bold": False},
         {"family": "LXGW WenKai", "category": "kai", "bold": False}]


def test_sanitize_style_rules():
    raw = {"brief": "", "palette": {"bg": "#111111", "primary": "blue", "secondary": "#6B7A99", "accent": "#F2A33A", "text": "#333333", "text_muted": "#222222"},
           "fonts": {"title": "Ma Shan Zheng", "body": "Ma Shan Zheng"}, "card": {"fill": "#222222", "stroke": "", "radius": 99}}
    s, notes = free.sanitize_style(raw, PLAIN["palette"], FONTS)
    assert s["brief"] == "默认风格"
    assert s["palette"]["primary"] == PLAIN["palette"]["primary"]
    from app.layout.color import contrast
    assert contrast(s["palette"]["text"], "#111111") >= 7 and contrast(s["palette"]["text_muted"], "#111111") >= 4.5
    assert s["fonts"] == {"title": "Ma Shan Zheng", "body": "Noto Sans SC"}
    assert s["card"] == {"fill": "#222222", "stroke": None, "radius": 24}
    s, _ = free.sanitize_style({"fonts": {"title": "Nope", "body": "LXGW WenKai"}, "card": {"fill": "x"}}, PLAIN["palette"], FONTS)
    assert s["fonts"] == {"title": "Noto Sans SC", "body": "LXGW WenKai"} and s["card"] is None and s["palette"] == PLAIN["palette"]


def test_style_call_does_not_use_smiley_sans():
    fonts = FONTS + [{"family": "Smiley Sans Oblique", "category": "display", "bold": False}]
    s, notes = free.sanitize_style({"fonts": {"title": "Smiley Sans Oblique", "body": "Noto Sans SC"}}, PLAIN["palette"], fonts)
    assert s["fonts"] == {"title": "Noto Sans SC", "body": "Noto Sans SC"} and any("WPS" in n for n in notes)
    from app.services import free_design as fd
    from app.services.fonts import families
    assert "Smiley Sans Oblique" in families() or not families()  # the library still has it (template mode keeps it)
    sent = [f["family"] for f in fd.style_input({"title": "t"})["fonts"]]
    assert "Smiley Sans Oblique" not in sent and ("Noto Sans SC" in sent or not families())


LIGHT = {"palette": {"bg": "#F6F0E4", "primary": "#304D3B", "secondary": "#786044", "accent": "#9E482F", "text": "#25281F", "text_muted": "#646050"},
         "fonts": {"title": "Noto Serif SC", "body": "Noto Sans SC"}, "card": {"fill": "#ECE5D5", "stroke": "#C9BDA6", "radius": 10}}
DARK = {"palette": {"bg": "#101721", "primary": "#8DB8DD", "secondary": "#758C9F", "accent": "#E9B65C", "text": "#EDF2F6", "text_muted": "#A9B6C3"},
        "fonts": {"title": "Noto Sans SC", "body": "Noto Sans SC"}, "card": {"fill": "#1B2634", "stroke": None, "radius": 6}}


def html_deck(style):
    return {"gen_mode": "html", "template_id": "plain", "theme": {"palette": style["palette"], "fonts": style["fonts"]},
            "style": {"brief": "x", "card": style["card"]}}


def test_deck_template_both_modes():
    before = copy.deepcopy(PLAIN)
    assert deck_template({"template_id": "deep-blue-tech"}) == load_template("deep-blue-tech")
    assert deck_template({"template_id": None}) is PLAIN
    t = deck_template(html_deck(DARK))
    assert t["palette"] == DARK["palette"] and all(b["color"] == "#101721" and b["is_dark"] for b in t["backgrounds"].values())
    assert t["decor"]["content"][0]["shape"]["fill"] == "#8DB8DD"
    assert t["components"] == {"card": {"fill": "#1B2634", "radius": 6}}
    t = deck_template(html_deck(LIGHT))
    assert t["components"]["card"]["stroke"] == "#C9BDA6" and not t["backgrounds"]["content"]["is_dark"]
    assert PLAIN == before


SYSTEM = {"decor", "title", "page_number", "lead", "takeaway", "takeaway_box", "source"}


def norm(els):
    return sorted(({k: v for k, v in e.items() if k != "id"} for e in els), key=lambda e: (e.get("role") or "", e["y"], e["x"]))


@pytest.mark.parametrize("style", [LIGHT, DARK], ids=["light", "dark"])
def test_frame_matches_fallback(style):
    deck = html_deck(style)
    tpl, theme = deck_template(deck), deck["theme"]
    contents = sample_contents("sample")
    images = {"sample": {"url": "/assets/sample.png", "width": 1600, "height": 900}}
    sec = section_indices(contents)
    seen = set()
    for i, c in enumerate(contents):
        fr = free_frame(c, tpl, theme, images, sec[i], i + 1)
        if c["layout"] == "big_image":
            assert fr is None
            continue
        if c["layout"] in free.FULL_LAYOUTS:
            assert fr["kind"] == "full" and fr["body"] == {"x": 0, "y": 0, "w": 1280, "h": 720} and fr["frame"] == []
            continue
        seen.add(c["layout"])
        fb = layout_slide(c, tpl, theme, images, sec[i], page_index=i + 1)
        assert fr["kind"] == "content"
        assert norm(fr["frame"]) == norm([e for e in fb["elements"] if e.get("role") in SYSTEM or e.get("locked")]), c["layout"]
        assert all(isinstance(v, int) for v in fr["body"].values())
        assert fr["background"]["color"] == style["palette"]["bg"]
        page_ = compose_free(fr, [], c, "s1")
        assert page_["free"]["body"] == fr["body"] and page_["overflow"] is False and page_["layout"] == c["layout"]
    assert seen == set(CONTENT_LAYOUTS)


def test_frame_none_for_small_body():
    tpl = copy.deepcopy(PLAIN)  # a template whose body slot is narrower than 480 px (a too small safe area falls back to the default)
    tpl["slots"]["content"]["body"] = {"x": 400, "y": 160, "w": 460, "h": 480}
    c = next(x for x in sample_contents("sample") if x["layout"] == "cards")
    assert free_frame(c, tpl, theme_for(tpl), {}, 1, 3) is None


# ================================================================================================== F5 editable export
def load_checker():
    spec = importlib.util.spec_from_file_location("check_pptx_editable", ROOT / "scripts" / "check_pptx_editable.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m.problems


def fixture_deck():
    from app.layout.engine import compose_free
    slides = []
    for fx in INDEX:
        if fx["file"].startswith(("light-01", "dark-18", "light-05", "dark-11", "dark-06")):
            frame, imgs, info = fixture_frame(fx)
            r = free.process((FIX / fx["file"]).read_text(encoding="utf-8"), frame, fx["brief"]["content"], imgs, info)
            slides.append(compose_free(frame, r["elements"], fx["brief"]["content"], f"s{len(slides) + 1}"))
    return {"id": "fx", "title": "fx", "template_id": "plain", "gen_mode": "html", "theme": {"palette": PLAIN["palette"], "fonts": PLAIN["fonts"]},
            "slides": slides}


def sample_png(tmp_path):
    from PIL import Image
    p = tmp_path / "sample.png"
    Image.new("RGB", (160, 90), "#DDE3EA").save(p)
    return p


def test_fixture_pages_export_editable(tmp_path):
    from app.services.pptx_export import export_deck
    deck = fixture_deck()
    assert sum(1 for s in deck["slides"] if s["free"]["body"]["w"] == 1280) >= 2 and len(deck["slides"]) >= 4
    png = sample_png(tmp_path)
    from app.services.assets import resolve_src
    out = tmp_path / "fx.pptx"
    export_deck(deck, out, lambda src: png if "sample" in src else resolve_src(src))
    assert load_checker()(deck, out) == []


def test_checker_reports_pictures_and_lost_text_boxes(tmp_path):
    from pptx import Presentation
    from pptx.util import Emu
    from app.services.assets import resolve_src
    from app.services.pptx_export import export_deck
    deck = fixture_deck()
    png = sample_png(tmp_path)
    out = tmp_path / "fx.pptx"
    export_deck(deck, out, lambda src: png if "sample" in src else resolve_src(src))
    prs = Presentation(str(out))
    sl = prs.slides[0]
    pic = sl.shapes.add_picture(str(png), 0, 0, prs.slide_width, prs.slide_height)
    pic.name = "image:whole-page"
    from pptx.enum.shapes import MSO_SHAPE_TYPE
    box = next(x for x in sl.shapes if x.shape_type == MSO_SHAPE_TYPE.TEXT_BOX and x.name.startswith("free:"))
    name, left, top = box.name, box.left, box.top
    box._element.getparent().remove(box._element)
    sl.shapes.add_picture(str(png), left, top, Emu(100000), Emu(100000)).name = name
    bad = tmp_path / "bad.pptx"
    prs.save(str(bad))
    probs = load_checker()(deck, bad)
    assert any("占满整页的图片" in p for p in probs)
    assert any("不是文本框" in p for p in probs)
    assert any("图片对象" in p for p in probs)


def test_template_sample_deck_passes_checker(tmp_path):
    from app.layout.engine import layout_deck
    from app.services.pptx_export import export_deck
    png = sample_png(tmp_path)
    for tid in ("plain", "deep-blue-tech"):
        t = load_template(tid)
        contents = [dict(c, image={"asset_id": "sample"}) if "image" in c else c for c in sample_contents("sample")]
        deck = layout_deck(contents, t, theme_for(t), {"sample": {"url": "/assets/sample.png", "width": 160, "height": 90}}, tid, tid)
        out = tmp_path / f"{tid}.pptx"
        from app.services.assets import resolve_src
        export_deck(deck, out, lambda src: png if src.endswith("sample.png") else resolve_src(src))
        assert load_checker()(deck, out) == [], tid


# ================================================================================================== Phase 5 review fixes
def test_cover_that_crops_much_becomes_contain():
    imgs = {"a": {"url": "/assets/a.png", "width": 1600, "height": 900}}
    body = {"x": 64, "y": 150, "w": 1152, "h": 470}

    def one(w, h, fit=""):
        html = f"<div class='page' style='width:1152px;height:470px'><img data-el='image' data-asset='a' style='left:0;top:0;width:{w}px;height:{h}px;{fit}'></div>"
        els, notes, probs = free.parse(html, SPEC, body, imgs)
        return els[0]["image"]["fit"], notes

    assert one(640, 360)[0] == "cover"                      # same ratio, nothing cut
    assert one(600, 360)[0] == "cover"                      # cuts about 6 %
    fit, notes = one(400, 400)
    assert fit == "contain" and any("contain" in n for n in notes)   # a 16:9 picture in a square box loses 44 %
    assert one(400, 400, "object-fit:contain")[0] == "contain"


def test_style_brief_limited_to_60_characters():
    long = "深墨绿底配苔绿和湖蓝，呈现夜雨初歇的社区花园气质，沉静清爽；" + "第4页用上下分叉因果图分别呈现两条风险线，保留正文和演讲备注" * 2
    s, notes = free.sanitize_style({"brief": long}, PLAIN["palette"], FONTS)
    assert len(s["brief"]) <= 60 and s["brief"].startswith("深墨绿底配苔绿和湖蓝") and any("60" in n for n in notes)
    s, notes = free.sanitize_style({"brief": "米白底配墨绿"}, PLAIN["palette"], FONTS)
    assert s["brief"] == "米白底配墨绿" and not any("brief" in n for n in notes)


def test_prompts_keep_style_brief_to_colours_fonts_mood():
    from app.agent.prompts import STYLE_PROMPT, SYSTEM
    assert "不要写版面" in STYLE_PROMPT and "60 个字" in STYLE_PROMPT
    assert "不要写版面" in SYSTEM and "60 个字" in SYSTEM



def test_page_given_a_picture_must_use_it():
    body = {"x": 64, "y": 150, "w": 1152, "h": 470}
    text = {"type": "text", "role": "free", "x": 64, "y": 150, "w": 500, "h": 100,
            "text": {"font": "Noto Sans SC", "size": 18, "color": "#222222", "bold": False, "line_height": 1.4, "align": "left",
                     "paragraphs": [{"text": "要点"}]}}
    img = {"type": "image", "role": "free", "x": 600, "y": 150, "w": 500, "h": 300, "image": {"src": "/assets/a.png", "fit": "cover", "asset_id": "a"}}
    hard, _ = free.check([text], body, "content", {"points": ["要点"]}, [{"asset_id": "a"}], [])
    assert any("没有用到" in h and "a" in h for h in hard)
    hard, _ = free.check([text, img], body, "content", {"points": ["要点"]}, [{"asset_id": "a"}], [])
    assert not any("没有用到" in h for h in hard)
