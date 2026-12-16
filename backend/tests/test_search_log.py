"""Every DeepSeek search / fetch is recorded in data/search_calls.jsonl (usage / credit accounting)."""
import json

import httpx
import pytest

from tests.test_agent import call, run


def records(client) -> list[dict]:
    from app.config import get_settings
    p = get_settings().data_path / "search_calls.jsonl"
    return [json.loads(line) for line in p.read_text(encoding="utf-8").splitlines()] if p.exists() else []


@pytest.fixture()
def fake_deepseek(monkeypatch):
    from app.services import deepseek
    seen = []

    def handler(req: httpx.Request) -> httpx.Response:
        body = json.loads(req.content)
        seen.append((req.url.path, body))
        if body.get("query") == "余额不足":
            return httpx.Response(402, json={"error": "no balance"}, headers={"x-ds-trace-id": "t-402"})
        if req.url.path.endswith("/search"):
            n = body["count"]
            return httpx.Response(200, json={"results": [{"title": f"r{i}", "url": f"https://e.com/{i}", "summary": "s"} for i in range(n)]},
                                  headers={"x-ds-trace-id": "t-search"})
        return httpx.Response(200, json={"title": "page", "content": "正文" * 50}, headers={"x-ds-trace-id": "t-fetch"})

    c = httpx.Client(base_url="https://api.deepseek.test", transport=httpx.MockTransport(handler))
    monkeypatch.setattr(deepseek, "_client", lambda: c)
    return seen


def test_agent_search_and_fetch_are_recorded(client, monkeypatch, fake_deepseek):
    cid = client.post("/api/conversations", json={}).json()["id"]
    steps = [[call("web_search", {"query": "NIST FIPS 203", "count": 3}, "c1"), call("web_fetch", {"url": "https://csrc.nist.gov/x"}, "c2")],
             "好的"]
    run(client, monkeypatch, steps, cid, {"text": "查一下"})
    recs = records(client)
    assert len(recs) == 2 and len(fake_deepseek) == 2
    s, f = recs
    assert s["endpoint"] == "search" and s["query"] == "NIST FIPS 203" and s["count"] == 3 and s["results"] == 3
    assert f["endpoint"] == "fetch" and f["url"] == "https://csrc.nist.gov/x" and f["content_chars"] == 100
    for r, tool, trace in ((s, "web_search", "t-search"), (f, "web_fetch", "t-fetch")):
        assert r["conversation_id"] == cid and r["tool"] == tool and r["ok"] and r["status"] == 200 and r["trace_id"] == trace
        assert r["seconds"] >= 0 and r["t"]


def test_failed_call_is_recorded(client, monkeypatch, fake_deepseek):
    cid = client.post("/api/conversations", json={}).json()["id"]
    run(client, monkeypatch, [[call("web_search", {"query": "余额不足"}, "c1")], "搜索失败了"], cid, {"text": "查一下"})
    (r,) = records(client)
    assert r["ok"] is False and r["status"] == 402 and r["error"] == "http_402" and r["trace_id"] == "t-402"
    assert r["conversation_id"] == cid and r["results"] == 0


def test_call_outside_the_agent_has_no_conversation(client, fake_deepseek):
    from app.services import deepseek
    assert len(deepseek.search("大熊猫", count=2)) == 2
    (r,) = records(client)
    assert r["conversation_id"] is None and r["tool"] is None and r["ok"]


def test_usage_summary(client, monkeypatch, fake_deepseek):
    import importlib.util
    from pathlib import Path
    cid = client.post("/api/conversations", json={}).json()["id"]
    run(client, monkeypatch, [[call("web_search", {"query": "a"}, "c1"), call("web_search", {"query": "余额不足"}, "c2"),
                               call("web_fetch", {"url": "https://e.com"}, "c3")], "好"], cid, {"text": "查"})
    spec = importlib.util.spec_from_file_location("search_usage", Path(__file__).resolve().parents[2] / "scripts" / "search_usage.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    rows = mod.summarize(records(client), "conversation")
    assert rows == [{"key": cid, "search": 2, "fetch": 1, "failed": 1, "billable": 2, "own_fetch": 0}]
