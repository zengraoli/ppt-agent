"""v0.3.1 mixed-style text (task doc 5): measurement, PPTX XML, style rules."""
import pytest

from app.layout.measure import BULLET_GAP_EM, paragraphs_height, text_height, wrap
from app.services.fonts import manifest

pytestmark = pytest.mark.skipif(not manifest(), reason="fonts not downloaded")

LONG = "以常见的 RSA-2048 为例：假设 AI 能以现实可承担的成本完成分解，所有使用它的系统会同时失去信任根。"


def box(paras, **kw):
    t = {"font": "Noto Sans SC", "size": 20, "color": "#333333", "bold": False, "line_height": 1.5, "align": "left", "valign": "top",
         "paragraphs": paras}
    t.update(kw)
    return t


@pytest.mark.parametrize("bullet", [False, True])
def test_same_as_paragraphs_height_without_new_fields(bullet):
    paras = [LONG, "第二段", LONG[:30]]
    t = box([{"text": p, "bullet": bullet} for p in paras])
    h, n = text_height(t, 400)
    h0, n0 = paragraphs_height(paras, "Noto Sans SC", False, 20, 1.5, 400, bullet)
    assert n == n0 and h == pytest.approx(h0)


def test_per_paragraph_size_and_line_height():
    t = box([{"text": "小标题", "size": 26, "line_height": 1.2}, {"text": LONG}])
    lines2 = len(wrap(LONG, "Noto Sans SC", False, 20, 400))
    h, n = text_height(t, 400)
    assert n == 1 + lines2
    assert h == pytest.approx(26 * 1.2 + lines2 * 20 * 1.5)


def test_space_before_and_bullet_gap():
    t = box([{"text": "一", "bullet": True}, {"text": "二", "bullet": True}, {"text": "三", "bullet": True, "space_before": 12},
             {"text": "四"}])
    h, n = text_height(t, 400)
    assert n == 4
    assert h == pytest.approx(4 * 30 + BULLET_GAP_EM * 20 + 12)  # first: no gap; plain paragraph without space_before: no gap


def test_bullet_indent_uses_paragraph_size():
    t = box([{"text": LONG, "bullet": True, "size": 30}])
    n = text_height(t, 400)[1]
    assert n == len(wrap(LONG, "Noto Sans SC", False, 30, 400 - 1.1 * 30))


def test_bold_run_measures_whole_paragraph_bold():
    text = "加粗" * 40
    plain = box([{"text": text}])
    rich = box([{"text": text, "runs": [{"text": "加粗" * 39}, {"text": "加粗", "bold": True}]}])
    assert text_height(rich, 300)[1] == len(wrap(text, "Noto Sans SC", True, 20, 300))
    assert text_height(rich, 300)[0] >= text_height(plain, 300)[0]


def test_paragraph_font_used():
    t = box([{"text": LONG, "font": "Noto Serif SC"}])
    assert text_height(t, 300)[1] == len(wrap(LONG, "Noto Serif SC", False, 20, 300))


# ---------------------------------------------------------------------------------------------------- PPTX (task doc 5.1, 5.6)
from pathlib import Path  # noqa: E402

from lxml import etree  # noqa: E402
from pptx import Presentation  # noqa: E402
from pptx.oxml.ns import qn  # noqa: E402

from app.services.pptx_export import _add_text, deck_fonts  # noqa: E402

PINNED = Path(__file__).parent / "fixtures" / "plain_text_txbody.xml"
PINNED_V02 = Path(__file__).parent / "fixtures" / "plain_text_txbody_v02.xml"  # before hangingPunct (v0.3.1 5.6)


def txbody(t: dict):
    prs = Presentation()
    sl = prs.slides.add_slide(prs.slide_layouts[6])
    _add_text(sl, {"id": "t1", "type": "text", "role": "body", "x": 10, "y": 20, "w": 400, "h": 120, "text": t})
    return sl.shapes[0]._element.txBody


def plain_box():
    return box([{"text": "第一条", "bullet": True}, {"text": "第二条", "bullet": True}, {"text": "结尾一句"}], bold=True, color="#224466")


def test_plain_text_xml_unchanged():
    """No mixed-style fields: apart from hangingPunct="0" on every paragraph the XML is what the v0.2 exporter produced."""
    x = etree.tostring(txbody(plain_box()), encoding="unicode")
    assert x == PINNED.read_text(encoding="utf-8")
    assert x.replace(' hangingPunct="0"', "") == PINNED_V02.read_text(encoding="utf-8")
    assert x.count("<a:pPr") == x.count('hangingPunct="0"') == 3


def test_mixed_paragraph_xml():
    t = box([{"text": "小标题", "size": 26, "bold": True, "color": "#112233", "font": "Noto Serif SC", "line_height": 1.2},
             {"text": "关键词和正文", "space_before": 12, "runs": [{"text": "关键词", "bold": True, "color": "#CC3300"}, {"text": "和正文"}]},
             {"text": "要点", "bullet": True, "size": 18, "runs": [{"text": "要"}, {"text": "点", "color": "#CC3300"}]},
             {"text": "普通要点", "bullet": True}])
    ps = txbody(t).findall(qn("a:p"))
    assert len(ps) == 4
    r0 = ps[0].findall(qn("a:r"))
    assert len(r0) == 1
    rpr = r0[0].find(qn("a:rPr"))
    assert rpr.get("sz") == "1950" and rpr.get("b") == "1"  # 26 px = 19.5 pt
    assert rpr.find(qn("a:solidFill")).find(qn("a:srgbClr")).get("val") == "112233"
    assert rpr.find(qn("a:latin")).get("typeface") == "Noto Serif SC"
    assert ps[0].find(qn("a:pPr")).find(qn("a:lnSpc")).find(qn("a:spcPts")).get("val") == str(round(26 * 1.2 * 0.75 * 100))
    # paragraph 2: space_before 12 px = 9 pt; two runs, the first bold and coloured, the second inherits the box style
    ppr1 = ps[1].find(qn("a:pPr"))
    assert ppr1.find(qn("a:spcBef")).find(qn("a:spcPts")).get("val") == "900"
    r1 = ps[1].findall(qn("a:r"))
    assert [r.find(qn("a:t")).text for r in r1] == ["关键词", "和正文"]
    assert r1[0].find(qn("a:rPr")).get("b") == "1" and r1[1].find(qn("a:rPr")).get("b") == "0"
    assert r1[0].find(qn("a:rPr")).find(qn("a:solidFill"))[0].get("val") == "CC3300"
    assert r1[1].find(qn("a:rPr")).find(qn("a:solidFill"))[0].get("val") == "333333"
    # paragraph 3: bullet with a coloured run -> explicit buClr (paragraph colour) before buFont; indent by this paragraph's size
    ppr2 = ps[2].find(qn("a:pPr"))
    kids = [etree.QName(k).localname for k in ppr2]
    assert kids.index("buClr") < kids.index("buFont")
    assert ppr2.find(qn("a:buClr"))[0].get("val") == "333333"
    assert ppr2.get("marL") == str(round(1.1 * 18 * 9525))
    assert ps[2].find(qn("a:r")).find(qn("a:rPr")).get("sz") == "1350"
    # paragraph 4: plain bullet -> no buClr (same XML as before)
    assert ps[3].find(qn("a:pPr")).find(qn("a:buClr")) is None


def test_deck_fonts_counts_paragraph_font_and_bold():
    t = box([{"text": "标题", "font": "Noto Serif SC", "bold": True}, {"text": "正文加粗", "runs": [{"text": "正文"}, {"text": "加粗", "bold": True}]}])
    fams, used = deck_fonts({"slides": [{"elements": [{"type": "text", "text": t}]}]})
    assert fams == {"Noto Serif SC": {"bold"}, "Noto Sans SC": {"regular", "bold"}}
    assert used == "标题正文加粗"
    plain = {"slides": [{"elements": [{"type": "text", "text": plain_box()}]}]}
    assert deck_fonts(plain)[0] == {"Noto Sans SC": {"bold"}}


# ---------------------------------------------------------------------------------------------------- style rules (task doc 5.4, 5.5)
import copy  # noqa: E402

from app.layout import richtext  # noqa: E402


def rich_box():
    return box([{"text": "小标题", "size": 26, "bold": True, "color": "#112233", "font": "Noto Serif SC"},
                {"text": "关键词和正文", "space_before": 10, "runs": [{"text": "关键词", "bold": True, "color": "#CC3300"}, {"text": "和正文"}]},
                {"text": "要点一", "bullet": True}])


def test_set_text_plain_box_unchanged_behaviour():
    t = box([{"text": "a", "bullet": True}, {"text": "b"}])
    assert richtext.set_text(t, ["x", "y", "z"]) == [{"text": s, "bullet": True} for s in "xyz"]
    assert richtext.set_text(box([{"text": "a"}]), []) == [{"text": "", "bullet": False}]


def test_set_text_same_count():
    t = rich_box()
    out = richtext.set_text(t, ["小标题", "改过的正文", "要点一"])
    assert out[0] == t["paragraphs"][0]                       # unchanged text: whole paragraph kept
    assert out[1] == {"text": "改过的正文", "space_before": 10}  # changed: paragraph style kept, runs dropped
    assert out[2] == t["paragraphs"][2]


def test_set_text_more_and_fewer():
    t = rich_box()
    more = richtext.set_text(t, ["小标题", "关键词和正文", "要点一", "要点二"])
    assert more[3] == {"text": "要点二", "bullet": True}        # extra paragraph takes the last original's style
    fewer = richtext.set_text(t, ["新标题"])
    assert fewer == [{"text": "新标题", "size": 26, "bold": True, "color": "#112233", "font": "Noto Serif SC"}]
    first_changed = richtext.set_text(t, ["关键词和正文"])
    assert "space_before" not in first_changed[0]


def test_apply_style_size_shifts_every_paragraph():
    t = richtext.apply_style(rich_box(), size=24)
    assert t["size"] == 24 and t["paragraphs"][0]["size"] == 30
    t = richtext.apply_style(rich_box(), size=4)
    assert t["paragraphs"][0]["size"] == 10 and t["size"] == 4
    t = richtext.apply_style(box([{"text": "a", "size": 10}]), size=12)   # delta -8 -> 2, clamped to 8
    assert t["paragraphs"][0]["size"] == 8
    t = richtext.apply_style(box([{"text": "a", "size": 10}]), size=28)
    assert t["paragraphs"][0]["size"] == 18


def test_apply_style_color_bold_font_override_local():
    t = richtext.apply_style(rich_box(), color="#000000")
    assert t["color"] == "#000000" and "color" not in t["paragraphs"][0]
    assert t["paragraphs"][1]["runs"] == [{"text": "关键词", "bold": True}, {"text": "和正文"}]
    t = richtext.apply_style(rich_box(), bold=False)
    assert t["bold"] is False and "bold" not in t["paragraphs"][0]
    assert t["paragraphs"][1]["runs"] == [{"text": "关键词", "color": "#CC3300"}, {"text": "和正文"}]
    t = richtext.apply_style(richtext.apply_style(rich_box(), bold=True), color="#000000")
    assert "runs" not in t["paragraphs"][1] and t["paragraphs"][1]["text"] == "关键词和正文"  # no styled runs left
    t = richtext.apply_style(rich_box(), font="Noto Sans SC")
    assert all("font" not in p for p in t["paragraphs"])


def test_apply_style_plain_box_same_as_before():
    t = box([{"text": "a", "bullet": True}])
    before = copy.deepcopy(t)
    richtext.apply_style(t, size=30, color="#123456", bold=True, font="Noto Serif SC")
    before.update(size=30, color="#123456", bold=True, font="Noto Serif SC")
    assert t == before


def test_clean_runs_merges():
    p = richtext.clean_runs({"text": "", "runs": [{"text": "a", "bold": True}, {"text": "b", "bold": True}, {"text": ""}, {"text": "c"}]})
    assert p == {"text": "abc", "runs": [{"text": "ab", "bold": True}, {"text": "c"}]}


def test_sync_content_exact_only():
    c = {"layout": "cards", "items": [{"title": "历史密文", "text": "旧的正文"}, {"title": "历史密文二", "text": "其他"}]}
    out = richtext.sync_content(c, {"历史密文": "历史数据"})
    assert out["items"][0]["title"] == "历史数据" and out["items"][1]["title"] == "历史密文二"


def test_patch_elements_rich_and_free_page(monkeypatch):
    from app.agent import tools_deck
    page = {"id": "s1", "layout": "cards", "free": {"body": {"x": 64, "y": 150, "w": 1152, "h": 500}},
            "content": {"layout": "cards", "title": "标题", "items": [{"title": "历史密文", "text": "关键词和正文"}]},
            "elements": [{"id": "e1", "type": "text", "role": "free", "x": 0, "y": 0, "w": 300, "h": 100, "text": rich_box()},
                         {"id": "e2", "type": "text", "role": "free", "x": 0, "y": 100, "w": 300, "h": 40, "text": box([{"text": "历史密文"}])}],
            "notes": "", "background": {}}
    deck = {"slides": [page]}
    saved = {}
    monkeypatch.setattr(tools_deck, "load_deck", lambda ctx: deck)
    monkeypatch.setattr(tools_deck, "commit", lambda ctx, d, label, changed: saved.update(d=d, changed=changed))
    out = tools_deck.patch_elements(None, {"slide_id": "s1", "ops": [
        {"op": "set_text", "element_id": "e2", "paragraphs": ["历史数据"]},
        {"op": "set_style", "element_id": "e1", "size": 24, "color": "#000000"}]})
    assert out == {"ok": True, "applied": ["set_text", "set_style"]}
    s = saved["d"]["slides"][0]
    assert s["content"]["items"][0]["title"] == "历史数据"             # content follows the edit on a model-designed page
    t = s["elements"][0]["text"]
    assert t["size"] == 24 and t["paragraphs"][0]["size"] == 30 and "color" not in t["paragraphs"][0]
    assert t["paragraphs"][1]["runs"][0] == {"text": "关键词", "bold": True}
