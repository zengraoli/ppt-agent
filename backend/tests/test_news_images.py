import json
import time

from app.services import news_images as ni


def test_no_site_dropped_news_first_and_broaden(monkeypatch):
    searched = []

    def fake_search(q, count=10):
        searched.append(q)
        return [{"url": f"https://wenku.baidu.com/{q}", "title": q}, {"url": f"https://blog.example.com/{q}", "title": q},
                {"url": f"https://www.gooood.cn/{q}", "title": q}, {"url": f"https://www.thepaper.cn/{q}", "title": q},
                {"url": f"https://www.rushi.net.cn/{q}", "title": q}]
    monkeypatch.setattr(ni.deepseek, "search", fake_search)
    order = ni.search_pages(["a", "b"], set())
    hosts = [r["url"].split("/")[2] for r in order]
    assert "blog.example.com" in hosts  # round 7: no site is dropped by domain any more (other sites go through the proxy)
    assert [ni.page_rank(r["url"]) for r in order] == [0, 0, 0, 0, 0, 0, 1, 1, 2, 2]  # news / design first, libraries last

    calls = []
    searched.clear()
    monkeypatch.setattr(ni, "_collect_from", lambda results, cands, hashes, cancelled: calls.append(len(results)))
    monkeypatch.setattr(ni, "plan_queries", lambda topic: (["坎伯兰公园 景观", "坎伯兰公园"], ["滨水公园", "儿童游乐场"]))
    ni.collect("Nashville Cumberland Park Hargreaves Associates ArchDaily Landezine site plan", want=6)
    assert len(calls) == 2  # nothing found in the first pass -> searched again with broader words
    assert searched == ["坎伯兰公园 景观", "坎伯兰公园", "滨水公园", "儿童游乐场"]  # short Chinese words, not the agent's long topic


def test_plan_queries_fallback(monkeypatch):
    monkeypatch.setattr(ni, "structured", lambda *a, **k: (_ for _ in ()).throw(RuntimeError("offline")))
    q, b = ni.plan_queries("C919 首航 东航 上海")
    assert q == ["C919 首航 东航"] and b == ["C919", "首航"]


def test_time_budget_and_parallel_downloads(monkeypatch):
    """Slow pages don't hold the call beyond the budget; pages are fetched in parallel."""
    import threading
    active, peak, lock = [0], [0], threading.Lock()

    def slow_page(web, res, hashes, lk, stop, proxied=None):
        with lock:
            active[0] += 1
            peak[0] = max(peak[0], active[0])
        time.sleep(0.3)
        with lock:
            active[0] -= 1
        return [{"data": b"x", "page_url": res["url"], "page_title": "", "site_name": "s"}]
    monkeypatch.setattr(ni, "_page_images", slow_page)
    monkeypatch.setattr(ni.deepseek, "search", lambda q, count=10: [{"url": f"https://www.thepaper.cn/{q}/{i}", "title": ""} for i in range(10)])
    monkeypatch.setattr(ni, "plan_queries", lambda topic: (["a", "b", "c"], ["d"]))
    t0 = time.time()
    cands = ni.collect("x", want=6, budget=1.0)
    assert time.time() - t0 < 2.5 and peak[0] > 1 and 0 < len(cands) <= ni.MAX_CANDIDATES


def test_news_images_once_per_deck(client, monkeypatch):
    from app.agent import tools_images
    from tests.test_agent import call, run
    calls = []
    monkeypatch.setattr(tools_images, "find_news", lambda db, topic, count, cancelled, allow_figures=False, progress=None, stats=None: calls.append(topic) or
                        [{"asset_id": "a1", "caption": "c", "width": 800, "height": 450, "site_name": "s", "page_title": "t", "url": "/assets/a1.jpg"}])
    cid = client.post("/api/conversations", json={}).json()["id"]
    from tests.test_agent import OUTLINE
    steps = [[call("find_news_images", {"topic": "坎伯兰公园"}, "c1")], [call("find_news_images", {"topic": "坎伯兰公园 平面图"}, "c2")], "好"]
    _, fake = run(client, monkeypatch, steps, cid, {"outline_approval": {**OUTLINE, "image_sources": ["web"]}})
    assert calls == ["坎伯兰公园"]  # the second call didn't search again
    second = json.loads([i for i in fake.requests[2]["input"] if i.get("type") == "function_call_output"][-1]["output"])
    assert second["images"] == [] and "已经找过一次" in second["note"] and "error" not in second


def test_choose_uses_pick_schema(monkeypatch):
    import io
    from PIL import Image
    buf = io.BytesIO()
    Image.new("RGB", (800, 450), "#336699").save(buf, "JPEG")
    seen = {}
    monkeypatch.setattr(ni, "structured", lambda instr, content, name, schema, effort=None: seen.update(schema=schema, instr=instr) or
                        {"picks": [{"index": 0, "caption": "河岸公园"}, {"index": 0, "caption": "重复"}, {"index": 9, "caption": "越界"}]})
    picks = ni.choose("坎伯兰公园", [{"data": buf.getvalue(), "page_title": "t", "page_url": "u", "site_name": "s"}], 3)
    assert [p["caption"] for p in picks] == ["河岸公园"] and seen["schema"] is ni.PICK_SCHEMA and "设计图纸可以选" in seen["instr"]


# ================================================================================================== round 7 (task doc 16.4)
def test_pick_rules_with_and_without_figures():
    strict, figures = ni.pick_rules(3, False), ni.pick_rules(3, True)
    assert "数据图表" in strict and "只选与主题相关、清晰的照片" in strict
    assert "官方图表" in figures and "对比表" in figures and "界面截图" in figures and "数据图表、信息图" not in figures
    for r in (strict, figures):  # always excluded
        assert all(w in r for w in ("广告", "logo", "二维码", "头像", "水印", "无关的文章"))


def test_choose_passes_allow_figures_and_caps_candidates(monkeypatch):
    import io
    from PIL import Image
    buf = io.BytesIO()
    Image.new("RGB", (800, 450), "#336699").save(buf, "JPEG")
    seen = {}
    monkeypatch.setattr(ni, "structured", lambda instr, content, name, schema, effort=None: seen.update(instr=instr, n=sum(1 for c in content if c["type"] == "input_image"), effort=effort) or {"picks": []})
    ni.choose("DeepSeek-V4.1 Flash", [{"data": buf.getvalue(), "page_title": "t", "page_url": "u", "site_name": "s"}] * 20, 3, allow_figures=True)
    assert "官方图表" in seen["instr"] and seen["n"] == ni.MAX_CANDIDATES == 12 and seen["effort"] == "low"


def test_find_news_images_stats_and_progress(monkeypatch, client):
    from app.db import SessionLocal
    labels = []
    monkeypatch.setattr(ni, "plan_queries", lambda topic: (["DeepSeek-V4.1 Flash 评测", "DeepSeek-V4.1 Flash"], ["大模型评测"]))
    monkeypatch.setattr(ni.deepseek, "search", lambda q, count=10: [{"url": f"https://x.example.com/{q}/{i}", "title": "t"} for i in range(3)])
    monkeypatch.setattr(ni, "_collect_from", lambda results, cands, hashes, cancelled: cands.extend(
        [{"data": b"x", "page_url": "u", "page_title": "t", "site_name": "s"}] * 2))
    monkeypatch.setattr(ni, "choose", lambda topic, cands, count, allow_figures=False: [])
    st = {}
    out = ni.find_news_images(SessionLocal(), "DeepSeek-V4.1 Flash", 3, progress=labels.append, stats=st)
    assert out == [] and st["pages"] == 9 and len(st["queries"]) == 3 and st["candidates"] == 4  # few candidates: searched again with the broader word and st["picked"] == 0 and "seconds" in st
    assert labels[:2] == ["正在搜索", "正在下载"] and "正在挑图" in labels


def test_find_news_images_tool_reports_why_nothing(client, monkeypatch):
    from app.agent import tools_images
    from tests.test_agent import OUTLINE, call, run

    def fake(db, topic, count, cancelled, allow_figures=False, progress=None, stats=None):
        progress("正在搜索")
        stats.update(pages=30, candidates=14, queries=["a"], seconds=80.0)
        return []
    monkeypatch.setattr(tools_images, "find_news", fake)
    cid = client.post("/api/conversations", json={}).json()["id"]
    events, fake_client = run(client, monkeypatch, [[call("find_news_images", {"topic": "DeepSeek", "count": 3, "allow_figures": True}, "c1")], "好"],
                              cid, {"outline_approval": {**OUTLINE, "image_sources": ["web"]}})
    out = json.loads([i for i in fake_client.requests[1]["input"] if i.get("type") == "function_call_output"][-1]["output"])
    assert out["stats"]["pages_found"] == 30 and out["stats"]["candidates"] == 14 and out["stats"]["picked"] == 0
    assert "都被排除" in out["note"] and "14" in out["note"]
    assert any("tool_progress" in str(e) and "正在搜索" in str(e) for e in events)


def test_sources_conversion():
    from app.agent.tools_flow import clean_outline, conv_sources, outline_sources, sources_text
    assert outline_sources({"image_mode": "news"}) == ["web"] and outline_sources({"image_mode": "none"}) == []
    assert outline_sources({"image_mode": "user"}) == ["user"] and outline_sources({"image_mode": "ai"}) == ["ai"]
    assert outline_sources({"image_sources": ["ai", "user", "bogus"]}) == ["user", "ai"] and outline_sources({}) is None
    assert conv_sources(None) is None and conv_sources("") == [] and conv_sources("user,web") == ["user", "web"]
    assert conv_sources("news") == ["web"] and conv_sources("none") == []
    assert sources_text([]) == "不配图" and sources_text(["user", "web"]) == "我上传的图片、网上找图"
    o = clean_outline({"title": "t", "image_mode": "news", "sections": [{"title": "", "slides": [
        {"title": "a", "visual": "官方跑分对比表", "visual_kind": "figure"}, {"title": "b", "visual_kind": "photo"}, {"title": "c", "visual": "x", "visual_kind": "chart"}]}]})
    assert o["image_sources"] == ["web"] and "image_mode" not in o
    assert [s.get("visual_kind") for s in o["sections"][0]["slides"]] == ["figure", None, None]


def test_outline_schema_and_prompt_rules():
    from app.agent.prompts import SYSTEM
    from app.agent.tools_flow import OUTLINE, OUTLINE_SLIDE
    assert "image_sources" in OUTLINE["required"] and "image_mode" not in OUTLINE["properties"]
    assert OUTLINE["properties"]["image_sources"]["items"]["enum"] == ["user", "web", "ai"]
    assert OUTLINE_SLIDE["properties"]["visual_kind"]["enum"] == ["photo", "figure", "illustration"]
    for rule in ("visual_kind", "三分之一到一半", "allow_figures=true", "每份最多 4 张", "还是没有图的页面换成不带图的版式", "用了几张图"):
        assert rule in SYSTEM, rule


def test_approval_stores_sources_and_tools_follow_them(client, monkeypatch):
    from app.agent import tools_images
    from app.agent.tools import REGISTRY, ToolContext
    from app.db import SessionLocal
    from app.models import Conversation
    from tests.test_agent import OUTLINE, run
    cid = client.post("/api/conversations", json={}).json()["id"]
    run(client, monkeypatch, ["好"], cid, {"outline_approval": {**OUTLINE, "image_sources": ["user", "web"]}})
    db = SessionLocal()
    c = db.get(Conversation, cid)
    assert c.image_mode == "user,web"
    ctx = ToolContext(db=db, conv=c, emit=lambda *a: None, cancelled=lambda: False)
    assert REGISTRY["find_news_images"].available(ctx) and not REGISTRY["generate_image"].available(ctx)
    from app.agent.context import state_block
    assert "配图来源：我上传的图片、网上找图" in state_block(db, c)
    db.close()
    cid2 = client.post("/api/conversations", json={}).json()["id"]
    run(client, monkeypatch, ["好"], cid2, {"outline_approval": {**OUTLINE, "image_sources": []}})
    db = SessionLocal()
    c2 = db.get(Conversation, cid2)
    ctx = ToolContext(db=db, conv=c2, emit=lambda *a: None, cancelled=lambda: False)
    assert c2.image_mode == "" and not REGISTRY["find_news_images"].available(ctx) and not REGISTRY["generate_image"].available(ctx)
    assert "配图来源：不配图" in state_block(db, c2)
    db.close()
    cid3 = client.post("/api/conversations", json={}).json()["id"]  # an old outline with image_mode only
    run(client, monkeypatch, ["好"], cid3, {"outline_approval": {**OUTLINE, "image_mode": "ai"}})
    db = SessionLocal()
    assert db.get(Conversation, cid3).image_mode == "ai"
    db.close()


def test_generate_image_at_most_four_per_deck(client, monkeypatch):
    from app.agent import tools_images
    from tests.test_agent import OUTLINE, call, run
    import io
    from PIL import Image
    buf = io.BytesIO()
    Image.new("RGB", (64, 36), "#888888").save(buf, "PNG")
    monkeypatch.setattr(tools_images, "gen", lambda *a, **k: buf.getvalue())
    cid = client.post("/api/conversations", json={}).json()["id"]
    steps = [[call("generate_image", {"prompt": f"p{i}"}, f"c{i}") for i in range(5)], "好"]
    _, fake = run(client, monkeypatch, steps, cid, {"outline_approval": {**OUTLINE, "image_sources": ["ai"]}})
    outs = [json.loads(i["output"]) for i in fake.requests[1]["input"] if i.get("type") == "function_call_output"]
    assert sum(1 for o in outs if "asset_id" in o) == 4 and "上限" in outs[-1]["error"]
