"""v0.3.1 round 8: short fields too long are saved and listed; pictures big enough; stricter address checks."""
import json

import httpx
import pytest

from app.schemas.content import TooLong, split_problems, validate
from tests.test_agent import OUTLINE, call, run
from tests.test_free_design import html_conv  # noqa: F401  (fixture)

PAGES = [
    {"layout": "cover", "title": "大熊猫保护", "subtitle": "数量回升之后", "notes": "开场。" * 20},
    {"layout": "cards", "title": "三大威胁：栖息地碎片化、近亲繁殖与气候变化同时作用", "notes": "讲威胁。" * 20,
     "items": [{"title": "栖息地被道路、农田和水电站切成许多小块", "text": "道路割裂栖息地，种群被隔开。"}, {"title": "近亲繁殖", "text": "小种群遗传多样性下降。"},
               {"title": "气候变化", "text": "竹林分布随气温上移。"}]},
    {"layout": "table", "title": "保护区的变化", "notes": "讲数据。" * 20,
     "table": {"columns": ["年份", "保护区数量（个，含省级）"], "rows": [["1980", "12"], ["2020", "67"]]}},
    {"layout": "end", "title": "谢谢", "notes": "结束。" * 20},
]


def test_validate_splits_short_fields_from_hard_problems():
    errs = validate(PAGES[1])
    hard, long = split_problems(errs)
    assert not hard and len(long) == 1 and "第 1 个 item 的 title" in long[0] and isinstance(long[0], TooLong)
    hard, long = split_problems(validate(PAGES[2]))
    assert not hard and any("第 2 列表头" in x for x in long)
    hard, long = split_problems(validate({**PAGES[1], "caption": "说明" * 40, "items": PAGES[1]["items"][:1]}))
    assert any("items" in h for h in hard) and any("caption" in x for x in long)  # too few items is still hard
    hard, _ = split_problems(validate({"layout": "image_text", "title": "t", "points": ["a"], "image": {"asset_id": "nope"}, "notes": "n"}, set()))
    assert any("不存在" in h for h in hard)
    hard, _ = split_problems(validate({"layout": "bullets", "title": "t", "points": ["长" * 100], "notes": "n"}))
    assert hard  # long body text is not a short field: still rejected


def test_template_write_slides_saves_and_lists_too_long(client, monkeypatch):
    cid = client.post("/api/conversations", json={}).json()["id"]
    events, fake = run(client, monkeypatch, [[call("write_slides", {"slides": PAGES}, "w1")], "好"], cid, {"outline_approval": OUTLINE})
    out = json.loads([i for i in fake.requests[1]["input"] if i.get("type") == "function_call_output"][-1]["output"])
    assert out["ok"] and out["pages"] == 4
    assert [p["page"] for p in out["too_long"]["pages"]] == [2, 3] and "update_slide" in out["too_long"]["note"]
    assert all(p["slide_id"] for p in out["too_long"]["pages"])


def test_write_slides_still_rejects_hard_problems(client, monkeypatch):
    cid = client.post("/api/conversations", json={}).json()["id"]
    bad = [PAGES[0], {"layout": "bogus", "title": "x", "notes": "n"}, PAGES[1]]
    _, fake = run(client, monkeypatch, [[call("write_slides", {"slides": bad}, "w1")], "好"], cid, {"outline_approval": OUTLINE})
    out = json.loads([i for i in fake.requests[1]["input"] if i.get("type") == "function_call_output"][-1]["output"])
    assert "整份没有保存" in out["error"] and [p["page"] for p in out["problems"]] == [2]


def test_html_too_long_pages_wait_for_the_fix(html_conv, monkeypatch):
    from app.agent import tools_deck
    from app.agent.tools import ToolContext
    from app.services import free_design as fd
    from tests.test_free_design import STYLE_RAW, good_html
    db, c = html_conv
    fake_jobs = []
    real_design_page = fd.design_page

    def design_page(job, style_brief, cover_html=None, conv_id=None, caller=None):
        fake_jobs.append(job)
        return real_design_page(job, style_brief, cover_html, conv_id, caller=lambda p, t: {"html": good_html(job), "seconds": 1})
    monkeypatch.setattr(fd, "design_page", design_page)
    monkeypatch.setattr(fd, "call_style_model", lambda payload: {"raw": STYLE_RAW})
    ctx = ToolContext(db=db, conv=c, emit=lambda *a: None, cancelled=lambda: False)
    out = tools_deck.write_slides(ctx, {"slides": PAGES})
    assert out["ok"] and [p["page"] for p in out["too_long"]["pages"]] == [2, 3] and "先用了固定版式" in out["too_long"]["note"]
    assert sorted(j.index + 1 for j in fake_jobs) == [1, 4]  # no design call for the two pages with a field too long
    deck = tools_deck.load_deck(ctx)
    assert [bool(s.get("free")) for s in deck["slides"]] == [True, False, False, True]
    assert deck["slides"][1].get("pending_design") and deck["slides"][2].get("pending_design")
    assert not any(f["page"] in (2, 3) for f in out["fallback"])
    # the agent shortens page 2: update_slide (no mode) designs it now
    fixed = {**PAGES[1], "items": [{"title": "栖息地碎片化", "text": "道路割裂栖息地，种群被隔开。"}, *PAGES[1]["items"][1:]]}
    r = tools_deck.update_slide(ctx, {"slide_id": deck["slides"][1]["id"], "content": fixed})
    assert r["ok"] and r["free"]
    deck = tools_deck.load_deck(ctx)
    assert deck["slides"][1].get("free") and not deck["slides"][1].get("pending_design")


def test_small_picture_is_a_minor_problem():
    from app.layout import free
    body = {"x": 64, "y": 150, "w": 1152, "h": 470}
    text = {"type": "text", "role": "free", "x": 64, "y": 150, "w": 600, "h": 100,
            "text": {"font": "Noto Sans SC", "size": 18, "color": "#222222", "bold": False, "line_height": 1.4, "align": "left", "paragraphs": [{"text": "要点"}]}}
    small = {"type": "image", "role": "free", "x": 700, "y": 150, "w": 488, "h": 210, "image": {"src": "/a.png", "fit": "contain", "asset_id": "a"}}
    _, soft = free.check([text, small], body, "content", {"points": ["要点"]}, [{"asset_id": "a"}], [])
    assert any("太小" in s and "19%" in s for s in soft)  # 488 x 210 in a 1152 x 470 area
    big = {**small, "x": 64, "y": 260, "w": 1152, "h": 360}
    _, soft = free.check([text, big], body, "content", {"points": ["要点"]}, [{"asset_id": "a"}], [])
    assert not any("太小" in s for s in soft)


def test_prompts_ask_for_big_pictures():
    from app.agent.prompts import DESIGN_CONTENT, DESIGN_FULL, SYSTEM
    for p in (DESIGN_CONTENT, DESIGN_FULL):
        assert "不小于画布（canvas）面积的 30%" in p and "上下排" in p
    assert "figure 类的图（图表、对比表、截图）文字多，用 big_image" in SYSTEM


@pytest.mark.parametrize("ip", ["100.64.0.1", "100.127.255.254", "192.0.2.10", "198.18.0.1", "203.0.113.5", "0.0.0.0", "224.0.0.1",
                                "::1", "fc00::1", "fe80::1", "2001:db8::1"])
def test_non_global_addresses_refused(ip):
    from app.services import webfetch
    host = f"[{ip}]" if ":" in ip else ip
    with pytest.raises(webfetch.Blocked):
        webfetch.check_url(f"http://{host}/")
    with pytest.raises(webfetch.Blocked):
        webfetch.check_url("http://cgnat.example.com/", resolve=lambda h, p: [(2, 1, 6, "", (ip, 0))])
    webfetch.check_url("http://example.com/", resolve=lambda h, p: [(2, 1, 6, "", ("93.184.216.34", 0))])


def test_news_downloads_check_pictures_and_redirects(monkeypatch):
    import threading
    from app.services import news_images as ni
    from app.services import webfetch
    hits = []
    public = {"news.example.com", "img.example.com", "cdn.example.com"}
    monkeypatch.setattr(webfetch.socket, "getaddrinfo", lambda host, port: [(2, 1, 6, "", ("93.184.216.34" if host in public else "10.0.0.8", 0))])
    big_png = __import__("io").BytesIO()
    from PIL import Image
    Image.effect_noise((900, 500), 80).convert("RGB").save(big_png, "PNG")

    def handler(req):
        hits.append(str(req.url))
        if req.url.host == "news.example.com":
            html = ("<html><body><img src='https://img.example.com/ok.png'><img src='http://10.1.2.3/secret.png'>"
                    "<img src='https://cdn.example.com/hop.png'></body></html>")
            return httpx.Response(200, headers={"content-type": "text/html"}, content=html.encode())
        if req.url.path == "/hop.png":
            return httpx.Response(302, headers={"location": "http://169.254.169.254/latest/meta-data"})
        return httpx.Response(200, headers={"content-type": "image/png"}, content=big_png.getvalue())
    web = httpx.Client(transport=httpx.MockTransport(handler), follow_redirects=False)
    out = ni._page_images(web, {"url": "https://news.example.com/a", "title": "t"}, set(), threading.Lock(), lambda: False)
    assert len(out) == 1  # only the public picture
    assert not any("10.1.2.3" in h or "169.254" in h for h in hits)  # neither the private picture nor the redirect target was requested
    redirected = httpx.Client(transport=httpx.MockTransport(lambda r: httpx.Response(302, headers={"location": "http://127.0.0.1/x"})))
    assert ni._page_images(redirected, {"url": "https://news.example.com/b", "title": "t"}, set(), threading.Lock(), lambda: False) == []
