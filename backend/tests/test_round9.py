"""v0.3.1 round 9: one background colour for the whole HTML deck; a separate cover colour only when asked for."""
import json

from app.layout import free
from app.services import free_design as fd
from app.services.templates import PLAIN, deck_template

FONTS = [{"family": "Noto Sans SC", "category": "sans", "bold": True}]
RAW = {"brief": "冷白底配午夜蓝和电光青", "palette": {"bg": "#F5F7FA", "primary": "#1F3A93", "secondary": "#5B6B8C", "accent": "#00A3C4",
                                                "text": "#1A2233", "text_muted": "#4E5A70"},
       "fonts": {"title": "Noto Sans SC", "body": "Noto Sans SC"}, "card": {"fill": "#E8EDF5", "stroke": "", "radius": 12}, "cover_bg": ""}
CANVAS = {"x": 0, "y": 0, "w": 1280, "h": 720}


def title_box(y=300):
    return {"type": "text", "role": "free", "x": 120, "y": y, "w": 800, "h": 90,
            "text": {"font": "Noto Sans SC", "size": 60, "color": "#1A2233", "bold": True, "line_height": 1.2, "align": "left", "paragraphs": [{"text": "封面标题"}]}}


def rect(w, h, fill, x=0, y=0):
    return {"type": "shape", "role": "free", "x": x, "y": y, "w": w, "h": h, "shape": {"kind": "rect", "fill": fill}}


def test_prompts_ask_for_one_background():
    from app.agent.prompts import DESIGN_FULL, STYLE_PROMPT, STYLE_SCHEMA, SYSTEM
    assert "只写一种底色" in SYSTEM and "封面单独用××底" in SYSTEM and "封面深色、正文浅色" in SYSTEM
    assert "整份 PPT 只有一种底色" in STYLE_PROMPT and "cover_bg" in STYLE_PROMPT and "封面单独用深蓝底" in STYLE_PROMPT
    assert "不要用形状盖住画布的一半以上" in DESIGN_FULL
    assert "cover_bg" in STYLE_SCHEMA["properties"] and "cover_bg" in STYLE_SCHEMA["required"]


def test_big_block_of_other_lightness_is_hard_on_full_pages():
    navy = rect(1280, 720, "#0B1B3F")
    hard, _ = free.check([navy, {**title_box(), "text": {**title_box()["text"], "color": "#FFFFFF"}}], CANVAS, "full", {"title": "封面标题"}, [], [], "#F5F7FA")
    assert any("底色已经由系统铺好，不要用大色块盖住整页" in h and "100%" in h for h in hard)
    half = rect(700, 720, "#0B1B3F")  # 53 % of the canvas
    hard, _ = free.check([half, title_box()], CANVAS, "full", {"title": "封面标题"}, [], [], "#F5F7FA")
    assert any("盖住了画布" in h for h in hard)
    ok_blocks = [rect(1280, 720, "#EEF2F8"), rect(500, 720, "#0B1B3F"), title_box()]  # same lightness as the page / under half
    hard, _ = free.check(ok_blocks, CANVAS, "full", {"title": "封面标题"}, [], [], "#F5F7FA")
    assert not any("盖住了画布" in h for h in hard)
    hard, _ = free.check([navy, title_box()], CANVAS, "full", {"title": "封面标题"}, [], [], "#0A1630")  # dark page, dark block
    assert not any("盖住了画布" in h for h in hard)
    body = {"x": 64, "y": 150, "w": 1152, "h": 470}  # content pages are not checked this way
    hard, _ = free.check([rect(1152, 470, "#0B1B3F", 64, 150)], body, "content", {}, [], [], "#F5F7FA")
    assert not any("盖住了画布" in h for h in hard)


def test_retry_after_big_block_then_fallback():
    from tests.test_free_design import job
    j = job("cover")
    seen = []

    def caller(prompt, text):
        seen.append(text)
        b = j.frame["body"]
        return {"html": f"<div class='page' style='width:{b['w']}px;height:{b['h']}px'><div data-el='shape' style='left:0;top:0;width:1280px;height:720px;background:#0B1B3F'></div></div>"}
    r = fd.design_page(j, "s", caller=caller)
    assert r["elements"] is None and len(seen) == 2 and "不要用大色块盖住整页" in seen[1]


def test_sanitize_and_style_call_cover_bg():
    s, _ = free.sanitize_style(RAW, PLAIN["palette"], FONTS)
    assert s["cover_bg"] == ""
    s, notes = free.sanitize_style({**RAW, "cover_bg": "navy"}, PLAIN["palette"], FONTS)
    assert s["cover_bg"] == "" and any("cover_bg" in n for n in notes)
    s, _ = free.sanitize_style({**RAW, "cover_bg": "#0b1b3f"}, PLAIN["palette"], FONTS)
    assert s["cover_bg"] == "#0B1B3F"
    outline = {"title": "t", "style_brief": "冷白底配午夜蓝"}
    style, info = fd.call_style(outline, caller=lambda p: {"raw": {**RAW, "cover_bg": "#0B1B3F"}})
    assert style["cover_bg"] == "" and any("没有要求" in n for n in info["notes"])  # the brief did not ask for it
    style, _ = fd.call_style({**outline, "style_brief": "冷白底配午夜蓝，封面单独用深蓝底"}, caller=lambda p: {"raw": {**RAW, "cover_bg": "#0B1B3F"}})
    assert style["cover_bg"] == "#0B1B3F"
    assert fd.default_style()["cover_bg"] == ""


def test_deck_template_cover_and_end_follow_cover_bg():
    from app.layout.engine import background_color, free_frame, layout_slide, make_ctx, theme_for
    style, _ = free.sanitize_style({**RAW, "cover_bg": "#0B1B3F"}, PLAIN["palette"], FONTS)
    deck = {"gen_mode": "html", "theme": fd.theme_of(style), "style": {"brief": style["brief"], "card": style["card"], "cover_bg": style["cover_bg"]}}
    t = deck_template(deck)
    assert background_color(t, "cover") == "#0B1B3F" and background_color(t, "end") == "#0B1B3F"
    assert background_color(t, "content") == "#F5F7FA" and background_color(t, "section") == "#F5F7FA" and background_color(t, "toc") == "#F5F7FA"
    ctx = make_ctx(t, deck["theme"], "cover", {}, 1, None)
    assert ctx.dark and ctx.text.upper() in ("#FFFFFF",)  # text worked out for the dark cover
    cover = {"layout": "cover", "title": "DeepSeek V4.1 Flash", "subtitle": "1214 更新", "notes": "n"}
    end = {"layout": "end", "title": "谢谢", "notes": "n"}
    fr = free_frame(cover, t, deck["theme"], {}, 1, 1)
    assert fr["background"]["color"] == "#0B1B3F" and fr["spec"]["dark"]
    assert free_frame(end, t, deck["theme"], {}, 1, 9)["background"]["color"] == "#0B1B3F"
    fb = layout_slide(cover, t, deck["theme"], {}, 1)  # the fallback page too
    assert fb["background"]["color"] == "#0B1B3F"
    assert layout_slide({"layout": "bullets", "title": "要点", "points": ["a"], "notes": "n"}, t, deck["theme"], {}, 1, page_index=2)["background"]["color"] == "#F5F7FA"
    old = deck_template({**deck, "style": {"brief": "x", "card": None}})  # old decks: no cover_bg -> one colour everywhere
    assert {background_color(old, k) for k in ("cover", "end", "content")} == {"#F5F7FA"}


def test_write_slides_stores_cover_bg(html_conv, monkeypatch):
    from app.agent import tools_deck
    from app.agent.tools import ToolContext
    from tests.test_free_design import good_html
    db, c = html_conv
    c.outline_json = json.dumps({**json.loads(c.outline_json), "style_brief": "冷白底配午夜蓝，封面单独用深蓝底"}, ensure_ascii=False)
    db.commit()
    monkeypatch.setattr(fd, "call_style_model", lambda payload: {"raw": {**RAW, "cover_bg": "#0B1B3F"}})
    real = fd.design_page
    monkeypatch.setattr(fd, "design_page", lambda job, sb, cover_html=None, conv_id=None, caller=None:
                        real(job, sb, cover_html, conv_id, caller=lambda p, t: {"html": good_html(job)}))
    pages = [{"layout": "cover", "title": "大熊猫保护", "subtitle": "数量回升之后", "notes": "开场。" * 20},
             {"layout": "bullets", "title": "现状", "points": ["野外种群约 1900 只", "保护区 67 个"], "notes": "讲现状。" * 20},
             {"layout": "end", "title": "谢谢", "notes": "结束。" * 20}]
    ctx = ToolContext(db=db, conv=c, emit=lambda *a: None, cancelled=lambda: False)
    out = tools_deck.write_slides(ctx, {"slides": pages})
    deck = tools_deck.load_deck(ctx)
    assert out["ok"] and deck["style"]["cover_bg"] == "#0B1B3F"
    assert [s["background"]["color"] for s in deck["slides"]] == ["#0B1B3F", "#F5F7FA", "#0B1B3F"]


def test_faint_overlay_is_not_a_second_background():
    """Only shapes with opacity >= 0.5 count: a faint dark wash over a light page is decoration."""
    veil = {**rect(1280, 720, "#0B1B3F"), "shape": {"kind": "rect", "fill": "#0B1B3F", "opacity": 0.12}}
    hard, _ = free.check([veil, title_box()], CANVAS, "full", {"title": "封面标题"}, [], [], "#F5F7FA")
    assert not any("盖住了画布" in h for h in hard)
    half = {**veil, "shape": {**veil["shape"], "opacity": 0.5}}  # from 0.5 on it counts
    hard, _ = free.check([half, title_box()], CANVAS, "full", {"title": "封面标题"}, [], [], "#F5F7FA")
    assert any("盖住了画布" in h for h in hard)
    els, _, _ = free.parse("<div class='page' style='width:1280px;height:720px'><div data-el='shape' style='left:0;top:0;width:1280px;height:720px;"
                           "background:#0B1B3F;opacity:0.15'></div></div>", {"text": "#1A2233"}, CANVAS, {})
    assert els[0]["shape"]["opacity"] == 0.15  # the opacity the model writes is kept by the parser


def test_fonts_only_restyle_keeps_cover_bg(html_conv, monkeypatch):
    from app.agent import tools_deck
    from app.agent.tools import ToolContext
    from tests.test_free_design import good_html
    db, c = html_conv
    c.outline_json = json.dumps({**json.loads(c.outline_json), "style_brief": "冷白底配午夜蓝，封面单独用深蓝底"}, ensure_ascii=False)
    db.commit()
    monkeypatch.setattr(fd, "call_style_model", lambda payload: {"raw": {**RAW, "cover_bg": "#0B1B3F"}})
    real = fd.design_page
    monkeypatch.setattr(fd, "design_page", lambda job, sb, cover_html=None, conv_id=None, caller=None:
                        real(job, sb, cover_html, conv_id, caller=lambda p, t: {"html": good_html(job)}))
    pages = [{"layout": "cover", "title": "大熊猫保护", "subtitle": "数量回升之后", "notes": "开场。" * 20},
             {"layout": "bullets", "title": "现状", "points": ["野外种群约 1900 只", "保护区 67 个"], "notes": "讲现状。" * 20},
             {"layout": "end", "title": "谢谢", "notes": "结束。" * 20}]
    ctx = ToolContext(db=db, conv=c, emit=lambda *a: None, cancelled=lambda: False)
    tools_deck.write_slides(ctx, {"slides": pages})

    def no_style_call(payload):
        raise AssertionError("fonts only: no style call")
    monkeypatch.setattr(fd, "call_style_model", no_style_call)
    out = tools_deck.set_deck_style(ctx, {"title_font": "Noto Serif SC"})
    deck = tools_deck.load_deck(ctx)
    assert out["ok"] and deck["theme"]["fonts"]["title"] == "Noto Serif SC" and deck["style"]["cover_bg"] == "#0B1B3F"
    assert [s["background"]["color"] for s in deck["slides"]] == ["#0B1B3F", "#F5F7FA", "#0B1B3F"]


from tests.test_free_design import html_conv  # noqa: E402,F401  (fixture)
