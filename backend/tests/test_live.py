"""Manual connectivity tests: python -m pytest -m live tests/test_live.py"""
import pytest

pytestmark = pytest.mark.live


def test_openai_via_proxy():
    from app.services.openai_client import plain
    assert "pong" in plain("Reply with exactly one word.", "Say pong").lower()


def test_deepseek_search_and_fetch():
    from app.services import deepseek
    results = deepseek.search("大熊猫 保护", count=3)
    assert results and results[0]["url"].startswith("http")
    page = deepseek.fetch(results[0]["url"])
    assert page.get("content")


def test_openai_structured():
    from app.services.openai_client import structured
    out = structured("Extract.", "张三今年 18 岁", "p", {"type": "object", "additionalProperties": False,
                     "required": ["name", "age"], "properties": {"name": {"type": "string"}, "age": {"type": "integer"}}})
    assert out["age"] == 18


def test_outline_with_research(client):
    """v0.2: the planning step searches first and fills sources / audience / goal / storyline / per-slide layouts."""
    import json
    cid = client.post("/api/conversations", json={}).json()["id"]
    body = client.post(f"/api/conversations/{cid}/messages",
                       json={"text": "做一份10页左右的ppt，主题为：如果rsa被ai攻破以后有什么影响，直接给大纲"}).text
    events = [(b.split("\n")[0][7:], json.loads(b.split("\n")[1][6:])) for b in body.strip().split("\n\n") if b.startswith("event:")]
    tools = [d["name"] for e, d in events if e == "tool_start"]
    outline = next((d["outline"] for e, d in events if e == "outline"), None)
    assert "web_search" in tools and outline
    assert len(outline.get("sources") or []) >= 2 and outline.get("audience") and outline.get("goal") and outline.get("storyline")
    content = [s for sec in outline["sections"] for s in sec["slides"] if s.get("layout") in
               ("bullets", "cards", "image_text", "flow", "timeline", "table", "compare", "phases", "icon_cards", "stats")]
    assert len({s["layout"] for s in content}) >= 4 and all(3 <= len(s.get("points") or []) <= 5 for s in content)


def test_template_import_classification(tmp_path, monkeypatch):
    """v0.2: the model classifies the pages of a generated template (structural thumbnails, no Office)."""
    from tests.test_template_import import make_template
    from app.services import pptx_render
    from app.services.template_build import classify, render
    from app.services.template_import import extract
    monkeypatch.setattr(pptx_render, "com_available", lambda: False)
    path = make_template(tmp_path)
    s = extract(path)
    thumbs, renderer = render(path, s)
    d = classify(s, thumbs, True)
    assert renderer == "structural" and d["by"] == "model"
    assert d["pages"]["cover"] == 1 and d["pages"]["toc"] == 2 and d["pages"]["section"] in (3, 7) and d["pages"]["content"] in (4, 5, 6)
    assert d["content"]["title_box_shape_id"] is not None


def test_template_check_with_model():
    """v0.3.2: the template check on a fixture template (icon in the middle) with the real model choosing the area."""
    import sys
    from pathlib import Path
    sys.path.insert(0, str(Path(__file__).parent))
    from test_tplcheck import bg_icon, make_tpl
    from app.layout import tplcheck
    t = make_tpl("live-icon", {"cover": bg_icon, "toc": bg_icon, "section": bg_icon})
    out, check = tplcheck.check_template(t)
    assert check["model_calls"] >= 1 and "notes" not in check
    assert all(p["status"] in ("ok", "fixed") for p in check["pages"].values())
    assert tplcheck.rule_check(out, "cover") == []
