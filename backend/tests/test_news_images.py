import json
import time

from app.services import news_images as ni


def test_domestic_sites_first_and_broaden(monkeypatch):
    searched = []

    def fake_search(q, count=10):
        searched.append(q)
        return [{"url": f"https://wenku.baidu.com/{q}", "title": q}, {"url": f"https://blog.example.com/{q}", "title": q},
                {"url": f"https://www.gooood.cn/{q}", "title": q}, {"url": f"https://www.thepaper.cn/{q}", "title": q},
                {"url": f"https://www.rushi.net.cn/{q}", "title": q}]
    monkeypatch.setattr(ni.deepseek, "search", fake_search)
    order = ni.search_pages(["a", "b"], set())
    hosts = [r["url"].split("/")[2] for r in order]
    assert "blog.example.com" not in hosts  # foreign sites are dropped by default (slow over a direct connection)
    assert [ni.page_rank(r["url"]) for r in order] == [0, 0, 0, 0, 0, 0, 2, 2]  # news / design first, libraries last
    assert any("example.com" in r["url"] for r in ni.search_pages(["c"], set(), foreign=True))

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

    def slow_page(web, res, hashes, lk, stop):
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
    monkeypatch.setattr(tools_images, "_ready", lambda ctx: True)
    monkeypatch.setattr(tools_images, "find_news", lambda db, topic, count, cancelled, foreign=False: calls.append(topic) or
                        [{"asset_id": "a1", "caption": "c", "width": 800, "height": 450, "site_name": "s", "page_title": "t", "url": "/assets/a1.jpg"}])
    cid = client.post("/api/conversations", json={}).json()["id"]
    from tests.test_agent import OUTLINE
    steps = [[call("find_news_images", {"topic": "坎伯兰公园"}, "c1")], [call("find_news_images", {"topic": "坎伯兰公园 平面图"}, "c2")], "好"]
    _, fake = run(client, monkeypatch, steps, cid, {"outline_approval": {**OUTLINE, "image_mode": "news"}})
    assert calls == ["坎伯兰公园"]  # the second call didn't search again
    second = json.loads([i for i in fake.requests[2]["input"] if i.get("type") == "function_call_output"][-1]["output"])
    assert second["images"] == [] and "已经找过一次" in second["note"] and "error" not in second


def test_choose_uses_pick_schema(monkeypatch):
    import io
    from PIL import Image
    buf = io.BytesIO()
    Image.new("RGB", (800, 450), "#336699").save(buf, "JPEG")
    seen = {}
    monkeypatch.setattr(ni, "structured", lambda instr, content, name, schema: seen.update(schema=schema, instr=instr) or
                        {"picks": [{"index": 0, "caption": "河岸公园"}, {"index": 0, "caption": "重复"}, {"index": 9, "caption": "越界"}]})
    picks = ni.choose("坎伯兰公园", [{"data": buf.getvalue(), "page_title": "t", "page_url": "u", "site_name": "s"}], 3)
    assert [p["caption"] for p in picks] == ["河岸公园"] and seen["schema"] is ni.PICK_SCHEMA and "设计图纸可以选" in seen["instr"]
