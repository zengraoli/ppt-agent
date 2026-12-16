"""v0.3.1 Phase 3: style call, design calls, several pages at once, gen_mode storage, write_slides and the edit tools in
HTML mode (task doc 9, 10). Model calls are replaced by fakes."""
import json
import threading
import time

import pytest

from app.layout import free
from app.layout.engine import free_frame, section_indices
from app.layout.samples import sample_contents
from app.services import free_design as fd
from app.services.fonts import manifest
from app.services.templates import PLAIN, deck_template

pytestmark = pytest.mark.skipif(not manifest(), reason="fonts not downloaded")

STYLE_RAW = {"brief": "米白底配墨绿", "palette": {"bg": "#F6F0E4", "primary": "#304D3B", "secondary": "#786044", "accent": "#9E482F",
                                                "text": "#25281F", "text_muted": "#646050"},
             "fonts": {"title": "Noto Serif SC", "body": "Noto Sans SC"}, "card": {"fill": "#ECE5D5", "stroke": "", "radius": 10}}
OUTLINE = {"title": "大熊猫保护", "audience": "中学生", "goal": "了解保护成果", "storyline": "现状 → 威胁 → 行动", "style_brief": "",
           "template_id": "plain", "gen_mode": "html", "image_mode": "none", "page_count": 3, "sections": []}


def design_calls():
    from app.config import get_settings
    p = get_settings().data_path / "design_calls.jsonl"
    return [json.loads(x) for x in p.read_text(encoding="utf-8").splitlines()] if p.exists() else []


# ================================================================================================== G1 style call
def test_style_call_input_sanitised_and_logged():
    seen = {}

    def caller(payload):
        seen.update(payload)
        raw = json.loads(json.dumps(STYLE_RAW))
        raw["palette"]["primary"] = "green"  # invalid -> PLAIN's value
        return {"raw": raw, "seconds": 1.2, "input_tokens": 900, "output_tokens": 180}

    style, info = fd.call_style(OUTLINE, conv_id="c1", caller=caller)
    assert set(seen) == {"title", "audience", "goal", "storyline", "style_brief", "fonts"}
    assert seen["fonts"] and {"family", "name", "category", "bold"} <= set(seen["fonts"][0])
    assert style["palette"]["primary"] == PLAIN["palette"]["primary"] and style["card"]["stroke"] is None
    assert info["seconds"] == 1.2 and info["notes"]
    rec = design_calls()[-1]
    assert rec["call"] == "style" and rec["conv"] == "c1" and rec["result"] == "ok" and rec["input_tokens"] == 900


def test_style_call_brief_override_and_failure():
    seen = {}
    fd.call_style(OUTLINE, style_brief="深色", caller=lambda p: seen.update(p) or {"raw": STYLE_RAW})
    assert seen["style_brief"] == "深色"

    def boom(payload):
        raise TimeoutError("slow")

    style, info = fd.call_style(OUTLINE, caller=boom)
    assert style == fd.default_style() and "TimeoutError" in info["error"]
    assert design_calls()[-1]["result"] == "default"


# ================================================================================================== G2 design call
STYLE = fd.call_style(OUTLINE, caller=lambda p: {"raw": STYLE_RAW})[0]
DECK = {"gen_mode": "html", "template_id": "plain", "theme": fd.theme_of(STYLE), "style": {"brief": STYLE["brief"], "card": STYLE["card"]}}
TPL, THEME = deck_template(DECK), DECK["theme"]
CONTENTS = sample_contents("sample")
SEC = section_indices(CONTENTS)
IMAGES = {"sample": {"url": "/assets/sample.png", "width": 1600, "height": 900}}


def job(layout, **kw):
    i = next(k for k, c in enumerate(CONTENTS) if c["layout"] == layout)
    c = dict(CONTENTS[i], **kw)
    fr = free_frame(c, TPL, THEME, IMAGES, SEC[i], i + 1)
    return fd.Job(i, c, fr, fd.page_images(c, IMAGES, TPL, THEME), IMAGES, SEC[i])


def good_html(j: fd.Job) -> str:
    """Valid page HTML holding every string of the page's design content, sized generously."""
    b = j.frame["body"]
    texts = free._strings(free.design_content(j.content, j.frame["kind"])) + [i["caption"] for i in j.imgs if i.get("caption")]
    pad = 60 if j.frame["kind"] == "full" else 0
    w = b["w"] - 2 * pad
    ps = "".join(f"<p style='font-size:14px;line-height:1.3'>{t}</p>" for t in texts)
    th = b["h"] - 2 * pad if not j.imgs else (b["h"] - 2 * pad) // 2
    imgs = "".join(f"<img data-el='image' data-asset='{i['asset_id']}' style='left:{pad}px;top:{pad + th + 8}px;width:{w}px;height:{b['h'] - 2 * pad - th - 8}px;object-fit:contain'>"
                   for i in j.imgs[:1])  # a page given a picture must use it (round 7)
    return (f"<div class='page' style='width:{b['w']}px;height:{b['h']}px'>"
            f"<div data-el='text' style='left:{pad}px;top:{pad}px;width:{w}px;height:{th}px'>{ps}</div>{imgs}</div>")


def test_payload_content_and_full_pages():
    jc = job("cards", design="左边一张大卡片" * 20)
    p = fd.payload_of(jc.frame, jc.content, "米白底", jc.imgs, jc.section_index)
    assert p["kind"] == "content" and p["canvas"] == {"width": jc.frame["body"]["w"], "height": jc.frame["body"]["h"]}
    assert not {"title", "lead", "takeaway", "source", "notes", "design", "image", "caption"} & set(p["content"])
    assert len(p["design"]) == 80 and p["style"] == "米白底" and p["fonts"]["can_bold"] and p["icons"]
    jf = job("section")
    p = fd.payload_of(jf.frame, jf.content, "", jf.imgs, jf.section_index)
    assert p["kind"] == "full" and p["canvas"] == {"width": 1280, "height": 720} and p["content"]["title"] and p["section_index"] == jf.section_index
    ji = job("image_text")
    p = fd.payload_of(ji.frame, ji.content, "", ji.imgs, ji.section_index)
    assert p["images"][0]["asset_id"] == "sample" and "image" not in p["content"]


def test_retry_carries_problems_and_previous_html():
    j = job("cards")
    inputs = []

    def caller(prompt, text):
        inputs.append(text)
        if len(inputs) == 1:
            return {"html": "<div class='page' style='width:10px;height:10px'><section>坏的</section></div>", "seconds": 1, "input_tokens": 1, "output_tokens": 1}
        return {"html": good_html(j), "seconds": 1, "input_tokens": 1, "output_tokens": 1}

    r = fd.design_page(j, "s", conv_id="c9", caller=caller)
    assert r["use"] == 1 and r["elements"]
    assert "上一版有这些问题" in inputs[1] and "类型不认识" in inputs[1] and "<section>坏的</section>" in inputs[1]
    assert "原来的排版要求仍然有效：撑满正文区域、字号在规定范围内" in inputs[1]
    recs = [x for x in design_calls() if x.get("conv") == "c9"]
    assert [x["result"] for x in recs] == ["retried", "used"]
    assert "html" in recs[0] and "html" not in recs[1]
    assert {"page", "layout", "attempt", "seconds", "input_tokens", "output_tokens", "hard", "soft", "stats", "notes"} <= set(recs[1])


def test_retry_after_failed_call_resends_the_same_input():
    j = job("cards")
    inputs = []

    def caller(prompt, text):
        inputs.append(text)
        if len(inputs) == 1:
            raise ConnectionError("boom")
        return {"html": good_html(j), "seconds": 1, "input_tokens": 1, "output_tokens": 1}

    r = fd.design_page(j, "s", conv_id="c10", caller=caller)
    assert r["use"] == 1 and r["elements"] and inputs[1] == inputs[0]
    assert "上一版有这些问题" not in inputs[1] and "调用失败" not in inputs[1]
    assert [x["result"] for x in design_calls() if x.get("conv") == "c10"] == ["retried", "used"]


def test_cover_reference_and_edit_note_in_input():
    j = job("end")
    inputs = []
    fd.design_page(j, "s", cover_html="<div class='page'>封面</div>", caller=lambda p, t: inputs.append(t) or {"html": good_html(j)})
    assert "这是封面" in inputs[0] and "封面</div>" in inputs[0]
    j.current_html = "<div class='page'>现在的</div>"
    fd.design_page(j, "s", caller=lambda p, t: inputs.append(t) or {"html": good_html(j)})
    assert "这一页的内容有变化" in inputs[1] and "现在的</div>" in inputs[1]


# ================================================================================================== G3 several pages
def jobs_all():
    out = []
    for i, c in enumerate(CONTENTS):
        fr = free_frame(c, TPL, THEME, IMAGES, SEC[i], i + 1)
        if fr:
            out.append(fd.Job(i, c, fr, fd.page_images(c, IMAGES, TPL, THEME), IMAGES, SEC[i]))
    return out


def fake_for(jobs, plan=lambda layout, n: "good", delay=0.0, log=None):
    """caller that answers per page (identified by the content JSON in the input) according to plan(layout, attempt)."""
    by_layout = {j.content["layout"]: j for j in jobs}
    counts: dict[str, int] = {}
    lock = threading.Lock()

    def caller(prompt, text):
        payload = json.loads(text.split("\n\n")[0])
        lay = payload["content"]["layout"]
        with lock:
            counts[lay] = counts.get(lay, 0) + 1
            n = counts[lay]
            if log is not None:
                log.append((lay, "这是封面" in text))
        time.sleep(delay)
        what = plan(lay, n)
        if what == "bad":
            return {"html": "<p>没有根元素</p>"}
        if what == "boom":
            raise RuntimeError("api")
        return {"html": good_html(by_layout[lay])}
    return caller


def test_all_pages_succeed_and_cover_first():
    jobs = jobs_all()
    log, done = [], []
    res = fd.design_pages(jobs, "s", caller=fake_for(jobs, log=log), on_done=lambda i, r: done.append(i), workers=4, budget=60)
    assert sorted(res) == [j.index for j in jobs] and all(r["elements"] for r in res.values())
    assert sorted(done) == sorted(res)
    full_later = {"toc", "section", "end", "statement"}
    cover_at = next(k for k, (lay, _) in enumerate(log) if lay == "cover")
    assert all(k > cover_at and ref for k, (lay, ref) in enumerate(log) if lay in full_later)  # after the cover, with its HTML
    assert not any(ref for lay, ref in log if lay not in full_later)


def test_retry_then_fallback():
    jobs = [job("cards"), job("flow"), job("table")]
    plan = lambda lay, n: {"cards": "good", "flow": "bad" if n == 1 else "good", "table": "bad"}[lay]  # noqa: E731
    res = fd.design_pages(jobs, "s", caller=fake_for(jobs, plan), budget=60)
    by = {j.content["layout"]: res[j.index] for j in jobs}
    assert by["cards"]["use"] == 0 and by["flow"]["use"] == 1
    assert by["table"]["elements"] is None and "根元素" in by["table"]["reason"]


def test_api_error_counts_as_hard_problem():
    jobs = [job("cards")]
    res = fd.design_pages(jobs, "s", caller=fake_for(jobs, lambda lay, n: "boom"), budget=60)
    assert res[jobs[0].index]["elements"] is None and "调用失败" in res[jobs[0].index]["reason"]


def test_budget_and_cancel():
    jobs = [job("cards"), job("flow")]
    t0 = time.time()
    res = fd.design_pages(jobs, "s", caller=fake_for(jobs, delay=2.0), budget=0.3)
    assert time.time() - t0 < 1.5 and all(r["elements"] is None and r["reason"] == "超过总时限" for r in res.values())
    flag = {"stop": False}
    threading.Timer(0.2, lambda: flag.update(stop=True)).start()
    done = []
    res = fd.design_pages(jobs, "s", caller=fake_for(jobs, delay=2.0), cancelled=lambda: flag["stop"], on_done=lambda i, r: done.append(i), budget=60)
    assert all(r["reason"] == "用户已停止" for r in res.values()) and done == []


# ================================================================================================== G4 gen_mode storage, outline, state
def test_old_database_gets_gen_mode_column(tmp_path):
    import sqlite3
    from app import db as dbm
    path = tmp_path / "old.db"
    con = sqlite3.connect(path)
    con.execute("CREATE TABLE conversations (id VARCHAR PRIMARY KEY, title VARCHAR, stage VARCHAR, summary TEXT, requirements_json TEXT, "
                "outline_json TEXT, image_mode VARCHAR, template_id VARCHAR, deck_id VARCHAR, asked INTEGER, last_input_tokens INTEGER, "
                "created_at DATETIME, updated_at DATETIME)")
    con.execute("INSERT INTO conversations (id, title, stage, template_id, asked, last_input_tokens) VALUES ('c1', '旧对话', 'ready', 'plain', 0, 0)")
    con.commit()
    con.close()
    dbm.init_db(f"sqlite:///{path}")
    con = sqlite3.connect(path)
    cols = [r[1] for r in con.execute("PRAGMA table_info(conversations)")]
    row = con.execute("SELECT id, title, stage, template_id, gen_mode FROM conversations").fetchone()
    con.close()
    assert "gen_mode" in cols and row == ("c1", "旧对话", "ready", "plain", None)
    dbm.init_db(f"sqlite:///{path}")  # idempotent


def test_outline_schema_and_clean():
    from app.agent.tools_flow import OUTLINE as SCHEMA, clean_outline
    assert {"gen_mode", "style_brief"} <= set(SCHEMA["properties"]) and "gen_mode" not in SCHEMA["required"]
    assert "gen_mode" not in clean_outline({"gen_mode": "svg"}) and clean_outline({"gen_mode": "html"})["gen_mode"] == "html"


def test_first_message_and_approval_store_gen_mode(client, monkeypatch):
    from tests.test_agent import FakeClient, call
    from app.agent import loop
    from app.db import SessionLocal
    from app.models import Conversation
    cid = client.post("/api/conversations", json={}).json()["id"]
    monkeypatch.setattr(loop, "get_client", lambda: FakeClient(["好的"]))
    list(loop.run_turn(cid, {"text": "做个PPT", "gen_mode": "html", "template_id": "deep-blue-tech"}))
    db = SessionLocal()
    c = db.get(Conversation, cid)
    assert c.gen_mode == "html" and c.template_id is None
    assert client.get(f"/api/conversations/{cid}").json()["gen_mode"] == "html"
    from app.agent.context import state_block
    sb = state_block(db, c)
    assert "生成方式：HTML 自由设计（不使用模板）" in sb and "模板：" not in sb
    db.close()
    # the outline tool fills gen_mode from the conversation; approval may switch it back to template
    monkeypatch.setattr(loop, "get_client", lambda: FakeClient([[call("propose_outline", {"outline": {**OUTLINE, "gen_mode": None}}, "o1")]]))
    ev = [c for c in loop.run_turn(cid, {"text": "出大纲"})]
    out = [json.loads(x.split("\n")[1][6:]) for x in ev if x.startswith("event: outline")][0]["outline"]
    assert out["gen_mode"] == "html" and out["template_id"] == "plain"
    monkeypatch.setattr(loop, "get_client", lambda: FakeClient(["好"]))
    list(loop.run_turn(cid, {"outline_approval": {**out, "gen_mode": "template", "template_id": "deep-blue-tech"}}))
    db = SessionLocal()
    c = db.get(Conversation, cid)
    assert c.gen_mode == "template" and c.template_id == "deep-blue-tech"
    assert "生成方式：模板" in state_block(db, c)
    db.close()
    list(loop.run_turn(cid, {"outline_approval": {**out, "gen_mode": "html", "template_id": "deep-blue-tech"}}))
    db = SessionLocal()
    c = db.get(Conversation, cid)
    assert c.gen_mode == "html" and c.template_id is None
    db.close()


def test_gen_mode_reaches_the_conversation_over_http(client, monkeypatch):
    """The HTTP request model must keep gen_mode (it used to drop unknown fields)."""
    from tests.test_agent import FakeClient
    from app.agent import loop
    monkeypatch.setattr(loop, "get_client", lambda: FakeClient(["好的"]))
    cid = client.post("/api/conversations", json={}).json()["id"]
    r = client.post(f"/api/conversations/{cid}/messages", json={"text": "做个PPT", "gen_mode": "html"})
    assert r.status_code == 200 and "event: done" in r.text
    assert client.get(f"/api/conversations/{cid}").json()["gen_mode"] == "html"


# ================================================================================================== G5 / G6 tools
SIMPLE = [
    {"layout": "cover", "title": "大熊猫保护", "subtitle": "数量回升之后", "notes": "开场。" * 20},
    {"layout": "cards", "title": "三大威胁", "items": [{"title": "碎片化", "text": "道路割裂栖息地"}, {"title": "近亲繁殖", "text": "小种群风险"},
                                                     {"title": "气候变化", "text": "竹林分布变化"}], "notes": "讲威胁。" * 20},
    {"layout": "statement", "statement": "保护栖息地就是保护大熊猫", "notes": "核心观点。" * 20},
    {"layout": "end", "title": "谢谢", "notes": "结束。" * 20},
]


@pytest.fixture()
def html_conv(client):
    from app.db import SessionLocal
    from app.models import Conversation
    cid = client.post("/api/conversations", json={}).json()["id"]
    db = SessionLocal()
    c = db.get(Conversation, cid)
    c.outline_json = json.dumps(OUTLINE, ensure_ascii=False)
    c.gen_mode = "html"
    c.stage = "generating"
    db.commit()
    yield db, c
    db.close()


def tool_ctx(db, conv, events):
    from app.agent.tools import ToolContext
    return ToolContext(db=db, conv=conv, emit=lambda e, d: events.append((e, d)), cancelled=lambda: False)


def fake_design(monkeypatch, plan=lambda layout, n: "good"):
    """Route the design and style calls to fakes; returns the call log."""
    calls = {"style": 0, "design": []}

    def style(payload):
        calls["style"] += 1
        return {"raw": STYLE_RAW}

    counts: dict[str, int] = {}

    def design(prompt, text):
        payload = json.loads(text.split("\n\n")[0])
        lay = payload["content"]["layout"]
        counts[lay] = counts.get(lay, 0) + 1
        calls["design"].append(lay)
        if plan(lay, counts[lay]) == "bad":
            return {"html": "<p>坏</p>"}
        b = payload["canvas"]
        texts = free._strings(payload["content"]) + [i["caption"] for i in payload["images"] if i.get("caption")]
        pad = 60 if payload["kind"] == "full" else 0
        ps = "".join(f"<p style='font-size:14px'>{t}</p>" for t in texts)
        return {"html": f"<div class='page' style='width:{b['width']}px;height:{b['height']}px'><div data-el='text' style='left:{pad}px;"
                        f"top:{pad}px;width:{b['width'] - 2 * pad}px;height:{b['height'] - 2 * pad}px'>{ps}</div></div>"}

    monkeypatch.setattr(fd, "call_style_model", style)
    monkeypatch.setattr(fd, "call_design_model", design)
    return calls


def test_write_slides_template_mode_makes_no_design_calls(html_conv, monkeypatch):
    from app.agent import tools_deck
    db, c = html_conv
    c.gen_mode = None
    db.commit()
    monkeypatch.setattr(fd, "call_style", lambda *a, **k: (_ for _ in ()).throw(AssertionError("style call in template mode")))
    monkeypatch.setattr(fd, "design_pages", lambda *a, **k: (_ for _ in ()).throw(AssertionError("design call in template mode")))
    ev = []
    out = tools_deck.write_slides(tool_ctx(db, c, ev), {"slides": SIMPLE})
    assert out["ok"] and "gen_mode" not in out and "free_pages" not in out
    deck = tools_deck.load_deck(tool_ctx(db, c, []))
    assert "gen_mode" not in deck and not any(s.get("free") for s in deck["slides"]) and deck["template_id"] == "plain"
    assert [e for e, _ in ev].count("slide_ready") == 4 and "tool_progress" not in [e for e, _ in ev]


def test_write_slides_html_mode(html_conv, monkeypatch):
    from app.agent import tools_deck
    db, c = html_conv
    calls = fake_design(monkeypatch, plan=lambda lay, n: "bad" if lay == "cards" else "good")
    ev = []
    out = tools_deck.write_slides(tool_ctx(db, c, ev), {"slides": SIMPLE})
    assert out["ok"] and out["gen_mode"] == "html" and out["style"] == "米白底配墨绿"
    assert out["free_pages"] == 3 and len(out["fallback"]) == 1 and out["fallback"][0]["page"] == 2 and "根元素" in out["fallback"][0]["reason"]
    assert calls["style"] == 1 and calls["design"].count("cards") == 2
    names = [e for e, _ in ev]
    assert names[0] == "tool_progress" and ev[0][1]["label"] == "正在确定风格"
    ready = [d for e, d in ev if e == "slide_ready"]
    assert [d["index"] for d in ready] == [0, 1, 2, 3] and ready[0]["deck"]["gen_mode"] == "html"
    progress = [d["label"] for e, d in ev if e == "tool_progress"][1:]
    assert progress[0] == "正在设计 0 / 4 页" and progress[-1] == "正在设计 4 / 4 页"
    deck = tools_deck.load_deck(tool_ctx(db, c, []))
    assert deck["gen_mode"] == "html" and deck["template_id"] == "plain" and deck["theme"]["palette"]["bg"] == "#F6F0E4"
    assert deck["style"] == {"brief": "米白底配墨绿", "card": {"fill": "#ECE5D5", "stroke": None, "radius": 10}, "cover_bg": ""}
    assert [bool(s.get("free")) for s in deck["slides"]] == [True, False, True, True]
    assert all(e["role"] == "free" for e in deck["slides"][0]["elements"])
    assert c.gen_mode == "html" and c.template_id is None


def html_deck(db, c, monkeypatch, plan=lambda lay, n: "good"):
    from app.agent import tools_deck
    calls = fake_design(monkeypatch, plan)
    tools_deck.write_slides(tool_ctx(db, c, []), {"slides": SIMPLE})
    return calls


def test_update_slide_modes(html_conv, monkeypatch):
    from app.agent import tools_deck
    db, c = html_conv
    calls = html_deck(db, c, monkeypatch)
    ctx = tool_ctx(db, c, [])
    d = tools_deck.load_deck(ctx)
    sid = d["slides"][1]["id"]
    new = dict(SIMPLE[1], title="三大威胁和应对")
    n0 = len(calls["design"])
    out = tools_deck.update_slide(ctx, {"slide_id": sid, "content": new})  # free page, same design hint: edited in place
    assert out["free"] is True and len(calls["design"]) == n0 + 1
    out = tools_deck.update_slide(ctx, {"slide_id": sid, "content": new, "mode": "engine"})
    assert out["free"] is False and len(calls["design"]) == n0 + 1
    out = tools_deck.update_slide(ctx, {"slide_id": sid, "content": dict(new, design="三张卡片竖排")})  # now an engine page: stays engine
    assert out["free"] is False
    out = tools_deck.update_slide(ctx, {"slide_id": sid, "content": dict(new, design="三张卡片竖排"), "mode": "free"})
    assert out["free"] is True
    calls_fail = fake_design(monkeypatch, plan=lambda lay, n: "bad")
    out = tools_deck.update_slide(ctx, {"slide_id": sid, "content": new, "mode": "free"})
    assert out["free"] is False and out["fallback_reason"]
    assert calls_fail["design"]


def test_update_slide_free_on_template_deck_is_an_error(html_conv, monkeypatch):
    from app.agent import tools_deck
    db, c = html_conv
    c.gen_mode = None
    db.commit()
    ctx = tool_ctx(db, c, [])
    tools_deck.write_slides(ctx, {"slides": SIMPLE})
    sid = tools_deck.load_deck(ctx)["slides"][1]["id"]
    assert "error" in tools_deck.update_slide(ctx, {"slide_id": sid, "content": SIMPLE[1], "mode": "free"})
    assert tools_deck.update_slide(ctx, {"slide_id": sid, "content": SIMPLE[1]})["ok"]


def test_add_slide_and_get_tools(html_conv, monkeypatch):
    from app.agent import tools_deck
    db, c = html_conv
    html_deck(db, c, monkeypatch)
    ctx = tool_ctx(db, c, [])
    d = tools_deck.load_deck(ctx)
    out = tools_deck.add_slide(ctx, {"after_slide_id": d["slides"][1]["id"], "content": dict(SIMPLE[1], title="新的一页")})
    assert out["ok"] and out["free"] is True and out["index"] == 3
    g = tools_deck.get_deck(ctx, {})
    assert g["gen_mode"] == "html" and g["style"] == "米白底配墨绿" and [s["free"] for s in g["slides"]] == [True, True, True, True, True]
    assert tools_deck.get_slide(ctx, {"slide_id": d["slides"][0]["id"]})["free"] is True


def test_set_deck_style_table(html_conv, monkeypatch):
    from app.agent import tools_deck
    db, c = html_conv
    c.gen_mode = None
    db.commit()
    ctx = tool_ctx(db, c, [])
    calls = fake_design(monkeypatch)
    tools_deck.write_slides(ctx, {"slides": SIMPLE})
    # template deck: template / fonts as before
    out = tools_deck.set_deck_style(ctx, {"template_id": "deep-blue-tech"})
    assert out["ok"] and out["gen_mode"] == "template" and calls["style"] == 0 and not calls["design"]
    # template -> html
    out = tools_deck.set_deck_style(ctx, {"gen_mode": "html", "style_brief": "暖色"})
    d = tools_deck.load_deck(ctx)
    assert out["gen_mode"] == "html" and out["free_pages"] == 4 and calls["style"] == 1 and d["gen_mode"] == "html" and d["template_id"] == "plain"
    assert c.gen_mode == "html" and c.template_id is None
    # html: fonts only -> no style call, all pages designed again
    n = len(calls["design"])
    out = tools_deck.set_deck_style(ctx, {"title_font": "Noto Sans SC"})
    assert calls["style"] == 1 and len(calls["design"]) == n + 4 and tools_deck.load_deck(ctx)["theme"]["fonts"]["title"] == "Noto Sans SC"
    # html: new style brief -> style call
    tools_deck.set_deck_style(ctx, {"style_brief": "深蓝"})
    assert calls["style"] == 2
    # both at once: error
    assert "error" in tools_deck.set_deck_style(ctx, {"template_id": "plain", "gen_mode": "html"})
    # html -> template
    out = tools_deck.set_deck_style(ctx, {"gen_mode": "template"})
    d = tools_deck.load_deck(ctx)
    assert out["template_id"] == "plain" and "gen_mode" not in d and "style" not in d and not any(s.get("free") for s in d["slides"])
    assert c.gen_mode == "template" and c.template_id == "plain"


# ================================================================================================== G7 prompts
def test_prompts_carry_the_rules():
    from app.agent import prompts
    assert "默认用浅色底" in prompts.STYLE_PROMPT and "近黑底配暖黄" in prompts.STYLE_PROMPT
    for p in (prompts.DESIGN_CONTENT, prompts.DESIGN_FULL):
        assert "已经定稿" in p and "只负责排版" in p and "不增加、不改写、不删减" in p
        assert "渐变" in p and "table" in p and "can_bold" in p and "只输出 HTML" in p
    assert "箭头" in prompts.DESIGN_CONTENT and "序号" in prompts.DESIGN_CONTENT and "上限" in prompts.DESIGN_CONTENT
    assert "56px" in prompts.DESIGN_FULL and "section_index" in prompts.DESIGN_FULL
    s = prompts.SYSTEM
    assert "两种生成方式" in s and "style_brief" in s and "import_template" in s and 'mode="engine"' in s and "fallback" in s


def test_clean_outline_moves_stray_slides_into_sections():
    """Round 7: the model put a slide object straight into sections; the outline card crashed on it."""
    from app.agent.tools_flow import clean_outline
    o = clean_outline({"title": "t", "sections": [{"title": "", "slides": [{"title": "封面", "layout": "cover"}]},
                                                  {"title": "第二页", "layout": "image_text", "points": ["a"]},
                                                  {"title": "第二章", "slides": [{"title": "第三页", "layout": "bullets"}]}]})
    assert [len(s["slides"]) for s in o["sections"]] == [2, 1] and o["sections"][0]["slides"][1]["title"] == "第二页"
    o = clean_outline({"title": "t", "sections": [{"title": "只有一页", "layout": "bullets"}]})
    assert o["sections"] == [{"title": "", "slides": [{"title": "只有一页", "layout": "bullets"}]}]
