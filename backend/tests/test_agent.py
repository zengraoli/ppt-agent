"""Agent loop + tools with a scripted fake OpenAI client (no network)."""
import json
from types import SimpleNamespace as NS

import pytest

from app.services.fonts import manifest

pytestmark = pytest.mark.skipif(not manifest(), reason="fonts not downloaded")


def call(name, args, cid):
    d = {"type": "function_call", "name": name, "call_id": cid, "arguments": json.dumps(args, ensure_ascii=False)}
    return NS(**d, model_dump=lambda **kw: dict(d))


class FakeClient:
    """Each responses.create() pops the next step: a str (text reply) or a list of function calls."""

    def __init__(self, steps):
        self.steps = list(steps)
        self.requests = []
        self.responses = NS(create=self.create)

    def create(self, **kw):
        self.requests.append(kw)
        step = self.steps.pop(0)
        events = []
        output = []
        for item in [step] if isinstance(step, str) else step:  # a step: text reply, or output items (text allowed in between)
            if isinstance(item, str):
                events.append(NS(type="response.output_text.delta", delta=item))
                output.append(NS(type="message", model_dump=lambda **k: {}))
            else:
                output.append(item)
        events.append(NS(type="response.completed", response=NS(output=output, usage=NS(input_tokens=1000))))
        return FakeStream(events)


class FakeStream(list):
    def close(self):
        pass


SLIDES = [
    {"layout": "cover", "title": "大熊猫保护", "subtitle": "数量回升之后", "notes": "开场介绍。" * 10},
    {"layout": "toc", "title": "目录", "points": ["现状", "威胁", "行动"], "notes": "目录说明。" * 10},
    {"layout": "section", "title": "现状", "notes": "进入第一部分。" * 8},
    {"layout": "bullets", "title": "野外种群近1900只", "points": ["第四次调查 1864 只", "栖息地连成片", "受威胁等级下调"], "notes": "讲数据。" * 10},
    {"layout": "cards", "title": "三大威胁", "items": [{"title": "碎片化", "text": "道路割裂栖息地"}, {"title": "近亲繁殖", "text": "小种群风险"},
                                                      {"title": "气候变化", "text": "竹林分布变化"}], "notes": "讲威胁。" * 10},
    {"layout": "statement", "statement": "保护栖息地就是保护大熊猫", "notes": "核心观点。" * 10},
    {"layout": "end", "title": "谢谢", "notes": "结束。" * 10},
]
OUTLINE = {"title": "大熊猫保护", "page_count": 7, "template_id": "morandi-watercolor", "image_mode": "none",
           "sections": [{"title": "", "slides": [{"title": "封面"}, {"title": "目录"}]},
                        {"title": "现状", "slides": [{"title": "现状"}, {"title": "数据"}, {"title": "威胁"}, {"title": "观点"}, {"title": "谢谢"}]}]}


def run(client_fixture, monkeypatch, steps, conv_id, body):
    from app.agent import loop
    fake = FakeClient(steps)
    monkeypatch.setattr(loop, "get_client", lambda: fake)
    events = []
    for chunk in loop.run_turn(conv_id, body):
        ev = chunk.split("\n")[0][7:]
        data = json.loads(chunk.split("\n")[1][6:])
        events.append((ev, data))
    return events, fake


def tool_names(req):
    return {t["name"] for t in req["tools"]}


def test_clarify_once_then_outline_then_generate(client, monkeypatch):
    cid = client.post("/api/conversations", json={}).json()["id"]
    q = {"questions": [{"id": "pages", "question": "做几页？", "options": [{"label": "8 页", "value": "8"}, {"label": "12 页", "value": "12"}], "default": "8"},
                       {"id": "style", "question": "风格？", "options": [{"label": "清新", "value": "fresh"}], "default": "fresh"},
                       {"id": "use", "question": "场合？", "options": [{"label": "课堂", "value": "class"}], "default": "class"},
                       {"id": "extra", "question": "第四题", "options": [{"label": "x", "value": "x"}], "default": "x"}]}
    ev, fake = run(client, monkeypatch, [[call("ask_user", q, "c1")]], cid, {"text": "做个大熊猫的PPT"})
    assert "ask_user" in tool_names(fake.requests[0])
    qs = [d for e, d in ev if e == "questions"]
    assert len(qs) == 1 and len(qs[0]["questions"]) == 3  # capped at 3
    assert ev[-1][0] == "done" and ev[-1][1]["stage"] == "clarify"

    edited = json.loads(json.dumps(OUTLINE))
    ev, fake = run(client, monkeypatch, [[call("propose_outline", {"outline": OUTLINE}, "c2")]], cid,
                   {"answers": [{"id": "pages", "question": "做几页？", "answer": "8 页"}]})
    assert "ask_user" not in tool_names(fake.requests[0])  # enforced: only one round
    assert any(e == "outline" for e, _ in ev)
    assert "write_slides" not in tool_names(fake.requests[0])  # not before approval

    edited["sections"][1]["slides"][1]["title"] = "用户改过的标题"
    ev, fake = run(client, monkeypatch, [[call("write_slides", {"slides": SLIDES}, "c3")], "已生成 7 页。"], cid,
                   {"outline_approval": edited})
    # the approved (edited) outline is what the model sees
    dev = fake.requests[0]["input"][0]["content"]
    assert "用户改过的标题" in dev
    assert "write_slides" in tool_names(fake.requests[0])
    assert len([1 for e, _ in ev if e == "slide_ready"]) == 7
    conv = client.get(f"/api/conversations/{cid}").json()
    assert conv["stage"] == "ready" and conv["deck_id"]
    deck = client.get(f"/api/decks/{conv['deck_id']}").json()
    assert deck["version_seq"] == 1 and len(deck["slides"]) == 7
    assert all(s["notes"] for s in deck["slides"]) and not any(s["overflow"] for s in deck["slides"])
    assert [m["kind"] for m in conv["messages"]].count("deck_card") == 1

    # E3: change slide 4 title only -> only that element changes, one new version for the turn
    s4 = deck["slides"][3]
    title_el = next(e for e in s4["elements"] if e["role"] == "title")
    ops = {"slide_id": s4["id"], "ops": [{"op": "set_text", "element_id": title_el["id"], "paragraphs": ["新标题 X"]}]}
    ev, fake = run(client, monkeypatch, [[call("patch_elements", ops, "c4")], [call("patch_elements", {
        "slide_id": s4["id"], "ops": [{"op": "set_style", "element_id": title_el["id"], "bold": False}]}, "c5")], "改好了。"], cid,
                   {"text": "第 4 页标题改成 新标题 X"})
    new = client.get(f"/api/decks/{conv['deck_id']}").json()
    assert new["version_seq"] == 2  # two patches in one turn -> one version
    for old_s, new_s in zip(deck["slides"], new["slides"]):
        for a, b in zip(old_s["elements"], new_s["elements"]):
            if b["id"] == title_el["id"]:
                assert b["text"]["paragraphs"][0]["text"] == "新标题 X" and b["text"]["bold"] is False
            else:
                assert a == b
    versions = client.get(f"/api/decks/{conv['deck_id']}/versions").json()
    assert [v["author"] for v in versions] == ["agent", "agent"]


def test_write_slides_rejects_invalid(client, monkeypatch):
    from app import db
    from app.models import Conversation
    cid = client.post("/api/conversations", json={}).json()["id"]
    s = db.SessionLocal()
    c = s.get(Conversation, cid)
    c.outline_json = json.dumps(OUTLINE)
    s.commit()
    s.close()
    # a too-long title is only listed since round 8 (test_round8); a too-long point is still a hard problem
    bad = [{"layout": "bullets", "title": "标题", "points": ["这一条要点写得特别长" * 10], "notes": "n"}]
    ev, fake = run(client, monkeypatch, [[call("write_slides", {"slides": bad}, "c1")], "好的我缩短。"], cid, {"text": "生成"})
    out = json.loads(fake.requests[1]["input"][-1]["output"])
    assert "error" in out and out["problems"][0]["page"] == 1
    assert client.get(f"/api/conversations/{cid}").json()["deck_id"] is None


def test_manual_save_versions_and_restore(client, monkeypatch):
    import copy
    from app import db
    from app.models import Conversation
    from app.services.deck_ops import create_deck
    s = db.SessionLocal()
    conv = Conversation(title="t")
    s.add(conv)
    s.commit()
    deck = json.loads(open("tests/fixtures/deck_v3.json", encoding="utf-8").read())
    deck["id"] = "deckA"
    create_deck(s, conv, copy.deepcopy(deck))
    s.close()
    d = client.get("/api/decks/deckA").json()
    d["slides"][0]["elements"][0]["text"]["paragraphs"][0]["text"] = "手动改 1"
    assert client.put("/api/decks/deckA", json=d).json()["version_seq"] == 2
    d["slides"][0]["elements"][0]["text"]["paragraphs"][0]["text"] = "手动改 2"
    assert client.put("/api/decks/deckA", json=d).json()["version_seq"] == 2  # autosave overwrites the manual version
    vs = client.get("/api/decks/deckA/versions").json()
    assert [v["label"] for v in vs] == ["手动编辑", "agent 生成"]
    r = client.post(f"/api/decks/deckA/versions/{vs[1]['id']}/restore").json()
    assert r["version_seq"] == 3
    cur = client.get("/api/decks/deckA").json()
    v1 = client.get(f"/api/decks/deckA/versions/{vs[1]['id']}").json()
    strip = lambda x: {k: v for k, v in x.items() if k not in ("version_id", "version_seq")}  # noqa: E731
    assert strip(cur) == strip(v1)
    assert cur["slides"][0]["elements"][0]["text"]["paragraphs"][0]["text"] != "手动改 2"


def test_prompt_forbids_placeholders_and_phantom_figures():
    from app.agent.prompts import SYSTEM
    assert "不要写占位符" in SYSTEM and "不要描述页面上不存在的示意图" in SYSTEM


def _conv(**kw):
    from app import db
    from app.models import Conversation
    s = db.SessionLocal()
    c = Conversation(**kw)
    s.add(c)
    s.commit()
    cid = c.id
    s.close()
    return cid


def test_title_follows_outline_unless_renamed(client, monkeypatch):
    long_first = "帮我做一份关于大熊猫保护现状和未来行动的十页演示文稿谢谢"
    cid = client.post("/api/conversations", json={}).json()["id"]
    run(client, monkeypatch, [[call("propose_outline", {"outline": OUTLINE}, "c1")]], cid, {"text": long_first})
    assert client.get(f"/api/conversations/{cid}").json()["title"] == long_first[:24]
    run(client, monkeypatch, [[call("write_slides", {"slides": SLIDES}, "c2")], "好了"], cid, {"outline_approval": {**OUTLINE, "title": "大熊猫：数量回升之后的保护重点" * 3}})
    assert client.get(f"/api/conversations/{cid}").json()["title"] == ("大熊猫：数量回升之后的保护重点" * 3)[:40]

    cid2 = client.post("/api/conversations", json={}).json()["id"]
    run(client, monkeypatch, [[call("propose_outline", {"outline": OUTLINE}, "c1")]], cid2, {"text": long_first})
    client.patch(f"/api/conversations/{cid2}", json={"title": "我自己起的名字"})
    run(client, monkeypatch, [[call("write_slides", {"slides": SLIDES}, "c2")], "好了"], cid2, {"outline_approval": OUTLINE})
    assert client.get(f"/api/conversations/{cid2}").json()["title"] == "我自己起的名字"


def test_outline_schema_new_fields_and_cleanup(client, monkeypatch):
    from app.agent.tools_flow import OUTLINE as SCHEMA
    slide_props = SCHEMA["properties"]["sections"]["items"]["properties"]["slides"]["items"]["properties"]
    assert {"layout", "points", "visual"} <= set(slide_props) and {"goal", "storyline", "sources"} <= set(SCHEMA["properties"])
    o = json.loads(json.dumps(OUTLINE))
    o.update(goal="记住三件事", storyline="数量回升但威胁仍在",
             sources=[{"title": f"来源{i % 10}", "url": f"https://e.com/{i % 10}"} for i in range(14)])
    o["sections"][1]["slides"][1].update(layout="flow", points=["a", "b", "c"], visual="地图")
    o["sections"][1]["slides"][2]["layout"] = "pyramid"
    cid = client.post("/api/conversations", json={}).json()["id"]
    ev, _ = run(client, monkeypatch, [[call("propose_outline", {"outline": o}, "c1")]], cid, {"text": "大熊猫"})
    got = next(d for e, d in ev if e == "outline")["outline"]
    assert len(got["sources"]) == 8 and len({s["url"] for s in got["sources"]}) == 8
    assert got["sections"][1]["slides"][1]["layout"] == "flow" and got["sections"][1]["slides"][1]["visual"] == "地图"
    assert "layout" not in got["sections"][1]["slides"][2]
    assert got["goal"] == "记住三件事" and got["storyline"]


def test_reasoning_effort_by_stage(client, monkeypatch):
    from app.agent.loop import reasoning_effort
    from app.models import Conversation
    for stage in ("intake", "clarify", "outline", "generating"):
        assert reasoning_effort(Conversation(stage=stage)) == "medium"
    assert reasoning_effort(Conversation(stage="ready")) == "low"
    cid = client.post("/api/conversations", json={}).json()["id"]
    _, fake = run(client, monkeypatch, ["你好"], cid, {"text": "你好"})
    assert fake.requests[0]["reasoning"] == {"effort": "medium"}


def test_prompt_research_and_outline_rules():
    from app.agent.prompts import SYSTEM
    assert "web_search 2–4 次" in SYSTEM and "outline.sources" in SYSTEM
    assert "不用问句" in SYSTEM and "3–5 条" in SYSTEM and "相邻两页不用同一种内容版式" in SYSTEM


def test_write_slides_soft_rules_and_too_little(client, monkeypatch):
    """Soft over-length is accepted; a thin content page is saved and reported once."""
    from app import db
    from app.models import Conversation
    cid = client.post("/api/conversations", json={}).json()["id"]
    se = db.SessionLocal()
    c = se.get(Conversation, cid)
    c.outline_json = json.dumps(OUTLINE)
    se.commit()
    se.close()
    rich = "第四次全国大熊猫调查显示野生种群 1864 只，比第三次调查增长 16.8%，栖息地面积扩大到 258 万公顷"
    slides = [SLIDES[0],
              {"layout": "bullets", "title": "野外种群：二十年增长近两成，栖息地连成片区域", "points": [rich, rich], "notes": "讲数据。" * 10},
              {"layout": "flow", "title": "保护流程", "steps": [{"title": "调查"}, {"title": "评估"}, {"title": "行动"}], "notes": "讲流程。" * 10},
              SLIDES[-1]]
    ev, fake = run(client, monkeypatch, [[call("write_slides", {"slides": slides}, "c1")], "好"], cid, {"text": "生成"})
    out = json.loads(fake.requests[1]["input"][-1]["output"])
    assert out["ok"] and "too_little" in out and "第 3 页" in out["too_little"] and "第 2 页" not in out["too_little"]
    conv = client.get(f"/api/conversations/{cid}").json()
    deck = client.get(f"/api/decks/{conv['deck_id']}").json()
    assert [e["text"]["paragraphs"][0]["text"] for s in deck["slides"] for e in s["elements"] if e.get("role") == "page_number"] == ["02", "03"]
    flow_id = deck["slides"][2]["id"]
    thin = {"slide_id": flow_id, "content": {**slides[2], "title": "保护流程：三步"}}
    ev, fake = run(client, monkeypatch, [[call("update_slide", thin, "c2")], "好"], cid, {"text": "改标题"})
    out = json.loads(fake.requests[1]["input"][-1]["output"])
    assert out["ok"] and "too_little" not in out  # reminded only once per page
    ev, fake = run(client, monkeypatch, [[call("move_slide", {"slide_id": flow_id, "to_index": 2}, "c3")], "好"], cid, {"text": "移一下"})
    deck = client.get(f"/api/decks/{conv['deck_id']}").json()
    assert [e["text"]["paragraphs"][0]["text"] for s in deck["slides"] for e in s["elements"] if e.get("role") == "page_number"] == ["02", "03"]
    assert deck["slides"][1]["id"] == flow_id


def test_title_set_when_message_has_attachments(client, monkeypatch, tmp_path):
    """_wait_files() calls expire_all(); the automatic title must already be saved by then."""
    from app.services import files
    monkeypatch.setattr(files, "summarize", lambda text, name: text[:200])
    cid = client.post("/api/conversations", json={}).json()["id"]
    p = tmp_path / "资料.txt"
    p.write_text("第一段资料。" * 20, encoding="utf-8")
    with open(p, "rb") as fh:
        fid = client.post(f"/api/conversations/{cid}/files", files={"file": (p.name, fh)}).json()["id"]
    text = "根据资料做一份关于城市阳台种菜的十页演示文稿，给社区居民看"
    run(client, monkeypatch, ["好的"], cid, {"text": text, "file_ids": [fid]})
    assert client.get(f"/api/conversations/{cid}").json()["title"] == text[:24]
    assert next(c for c in client.get("/api/conversations").json() if c["id"] == cid)["title"] == text[:24]


def test_prompt_limits_lead_and_takeaway():
    from app.agent.prompts import SYSTEM
    assert "lead 和 takeaway 不要每页都加" in SYSTEM and "最多用在一半的内容页" in SYSTEM
    assert "内容页每页 200–300 字" in SYSTEM and "把省下的字数写进正文" in SYSTEM


def reasoning(rid):
    d = {"type": "reasoning", "id": rid, "summary": [], "content": [{"type": "reasoning_text", "text": f"想法 {rid}"}]}
    return NS(**d, model_dump=lambda **kw: dict(d))


def turn_shape(req):
    """This turn's items after the last user message, as short tags: r1 / call:c1 / out:c1 / text."""
    inp = req["input"]
    last_user = max(i for i, it in enumerate(inp) if it.get("role") == "user")
    tags = []
    for it in inp[last_user + 1:]:
        t = it.get("type")
        tags.append(it["id"] if t == "reasoning" else f"call:{it['call_id']}" if t == "function_call"
                    else f"out:{it['call_id']}" if t == "function_call_output" else "text")
    return tags


def test_parallel_calls_sent_back_grouped(client, monkeypatch):
    """DeepSeek (thinking mode) rejects call, output, call, output after one step with parallel calls."""
    cid = client.post("/api/conversations", json={}).json()["id"]
    steps = [[reasoning("r1"), call("list_templates", {}, "c1"), call("list_templates", {}, "c2")], "好的"]
    ev, fake = run(client, monkeypatch, steps, cid, {"text": "做个大熊猫的PPT"})
    assert ev[-1][0] == "done"
    assert turn_shape(fake.requests[1]) == ["r1", "call:c1", "call:c2", "out:c1", "out:c2"]


def test_sequential_steps_not_merged(client, monkeypatch):
    cid = client.post("/api/conversations", json={}).json()["id"]
    steps = [[reasoning("r1"), call("list_templates", {}, "c1")], [reasoning("r2"), call("list_templates", {}, "c2")], "好的"]
    ev, fake = run(client, monkeypatch, steps, cid, {"text": "做个大熊猫的PPT"})
    assert ev[-1][0] == "done"
    assert turn_shape(fake.requests[2]) == ["r1", "call:c1", "out:c1", "r2", "call:c2", "out:c2"]


def test_cancelled_call_without_result_dropped(client, monkeypatch):
    from app.agent import loop, tools as tools_mod
    cid = client.post("/api/conversations", json={}).json()["id"]
    original = tools_mod.REGISTRY["list_templates"].fn

    def cancel_then_list(ctx, args):
        loop.cancel_run(ctx.conv.id)  # the user presses stop while the first of two parallel calls runs
        return original(ctx, args)

    monkeypatch.setattr(tools_mod.REGISTRY["list_templates"], "fn", cancel_then_list)
    run(client, monkeypatch, [[reasoning("r1"), call("list_templates", {}, "c1"), call("list_templates", {}, "c2")]], cid, {"text": "做个大熊猫的PPT"})
    monkeypatch.setattr(tools_mod.REGISTRY["list_templates"], "fn", original)
    ev, fake = run(client, monkeypatch, ["好的"], cid, {"text": "继续"})
    ids = [it.get("call_id") for it in fake.requests[0]["input"] if it.get("type") in ("function_call", "function_call_output")]
    assert ids == ["c1", "c1"]  # c2 never ran: its stored call has no output and is not sent


def test_text_before_parallel_calls_keeps_reasoning_first(client, monkeypatch):
    """DeepSeek rejects text, reasoning, calls: the step's reasoning must precede its first output (here the text)."""
    cid = client.post("/api/conversations", json={}).json()["id"]
    steps = [[reasoning("r1"), "我先看看模板库。", call("list_templates", {}, "c1"), call("list_templates", {}, "c2")], "好的"]
    ev, fake = run(client, monkeypatch, steps, cid, {"text": "做个大熊猫的PPT"})
    assert ev[-1][0] == "done"
    assert turn_shape(fake.requests[1]) == ["r1", "text", "call:c1", "call:c2", "out:c1", "out:c2"]


def test_text_in_second_step_only(client, monkeypatch):
    cid = client.post("/api/conversations", json={}).json()["id"]
    steps = [[reasoning("r1"), call("list_templates", {}, "c1"), call("list_templates", {}, "c2")],
             [reasoning("r2"), "再看一次。", call("list_templates", {}, "c3")], "好的"]
    ev, fake = run(client, monkeypatch, steps, cid, {"text": "做个大熊猫的PPT"})
    assert ev[-1][0] == "done"
    assert turn_shape(fake.requests[1]) == ["r1", "call:c1", "call:c2", "out:c1", "out:c2"]
    assert turn_shape(fake.requests[2]) == ["r1", "call:c1", "call:c2", "out:c1", "out:c2", "r2", "text", "call:c3", "out:c3"]
