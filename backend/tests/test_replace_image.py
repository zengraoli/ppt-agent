"""v0.3.2 F7: replacing the page's picture also changes content.image, so re-laying out the page keeps the new picture."""
import io
import json

import pytest
from PIL import Image

from app.services.fonts import manifest

pytestmark = pytest.mark.skipif(not manifest(), reason="fonts not downloaded")
OUTLINE = {"title": "测试", "audience": "", "goal": "", "storyline": "", "style_brief": "", "template_id": "plain", "gen_mode": "template",
           "image_sources": ["user"], "page_count": 2, "sections": []}


def png(color):
    buf = io.BytesIO()
    Image.new("RGB", (800, 600), color).save(buf, "PNG")
    return buf.getvalue()


@pytest.fixture()
def setup(client):
    from app.agent import tools_deck
    from app.agent.tools import ToolContext
    from app.db import SessionLocal
    from app.models import Conversation
    from app.services.assets import save_asset
    db = SessionLocal()
    c = Conversation(outline_json=json.dumps(OUTLINE, ensure_ascii=False), stage="generating")
    db.add(c)
    db.commit()
    a, b = save_asset(db, png("#336699"), "upload"), save_asset(db, png("#996633"), "upload")
    ctx = ToolContext(db=db, conv=c, emit=lambda e, d: None, cancelled=lambda: False)
    slides = [{"layout": "cover", "title": "封面标题", "subtitle": "副标题", "notes": "开场" * 30},
              {"layout": "image_text", "title": "图文页：看图说明问题", "points": ["第一条要点写得具体一些，有事实和数字 12 项", "第二条要点写得具体一些，有例子",
                                                                    "第三条要点写得具体一些，有对比"],
               "image": {"asset_id": a.id}, "caption": "示意图", "notes": "讲图" * 30},
              {"layout": "icon_cards", "title": "图标卡片：三件事", "items": [{"title": "甲", "text": "说明文字写得具体一些", "icon": "rocket"},
                                                                  {"title": "乙", "text": "说明文字写得具体一些", "icon": "target"},
                                                                  {"title": "丙", "text": "说明文字写得具体一些", "icon": "lightbulb"}], "notes": "卡片" * 30}]
    out = tools_deck.write_slides(ctx, {"slides": slides})
    assert out["ok"], out
    yield db, ctx, a, b
    db.close()


def pic(slide):
    return next(e for e in slide["elements"] if e["type"] == "image" and e["image"]["src"].startswith("/assets/"))


def test_replaced_picture_survives_relayout(setup):
    from app.agent import tools_deck
    db, ctx, a, b = setup
    d = tools_deck.load_deck(ctx)
    s = d["slides"][1]
    el = pic(s)
    assert el["image"]["asset_id"] == a.id and s["content"]["image"]["asset_id"] == a.id
    r = tools_deck.patch_elements(ctx, {"slide_id": s["id"], "ops": [{"op": "replace_image", "element_id": el["id"], "asset_id": b.id}]})
    assert "error" not in r
    d = tools_deck.load_deck(ctx)
    assert d["slides"][1]["content"]["image"]["asset_id"] == b.id and pic(d["slides"][1])["image"]["src"].endswith(f"{b.id}.png")
    # re-layout the page from its content (update_slide with the same content, as a template switch would do)
    tools_deck.update_slide(ctx, {"slide_id": s["id"], "content": d["slides"][1]["content"]})
    d = tools_deck.load_deck(ctx)
    assert pic(d["slides"][1])["image"]["src"].endswith(f"{b.id}.png")


def test_other_images_leave_content_alone(setup):
    """A picture that isn't the page's content picture (a decoration, an extra image) is replaced alone."""
    from app.agent import tools_deck
    db, ctx, a, b = setup
    d = tools_deck.load_deck(ctx)
    extra = {"id": "extra1", "type": "image", "x": 900, "y": 40, "w": 120, "h": 90, "role": "decor",
             "image": {"src": "/assets/templates/deep-blue-tech/cover.jpg", "fit": "cover"}}
    d["slides"][1]["elements"].append(extra)
    d["slides"][2]["elements"].append({**extra, "id": "extra2", "image": {"src": f"/assets/{a.id}.png", "asset_id": a.id, "fit": "cover"}})
    tools_deck.commit(ctx, d, "加两张图", [d["slides"][1]["id"], d["slides"][2]["id"]])
    for i, eid in ((1, "extra1"), (2, "extra2")):
        before = json.loads(json.dumps(d["slides"][i]["content"]))
        tools_deck.patch_elements(ctx, {"slide_id": d["slides"][i]["id"], "ops": [{"op": "replace_image", "element_id": eid, "asset_id": b.id}]})
        after = tools_deck.load_deck(ctx)["slides"][i]
        assert after["content"] == before, i
        assert next(e for e in after["elements"] if e["id"] == eid)["image"]["asset_id"] == b.id


def test_old_elements_matched_by_file_name():
    from app.agent.tools_deck import is_content_image
    s = {"content": {"image": {"asset_id": "abc123"}}}
    assert is_content_image(s, {"type": "image", "image": {"src": "/assets/abc123.png"}})
    assert not is_content_image(s, {"type": "image", "image": {"src": "/assets/zzz.png"}})
    assert not is_content_image(s, {"type": "image", "image": {"src": "/assets/abc123.png", "asset_id": "other"}})
    assert not is_content_image({"content": {}}, {"type": "image", "image": {"src": "/assets/abc123.png"}})
    assert not is_content_image(s, {"type": "image", "image": {"src": "/icons/rocket.png?color=000000"}})
