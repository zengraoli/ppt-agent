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
        if isinstance(step, str):
            events.append(NS(type="response.output_text.delta", delta=step))
            output.append(NS(type="message", model_dump=lambda **k: {}))
        else:
            output = step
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
    assert ev[-1] == ("done", {"stage": "clarify"})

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
    bad = [{"layout": "bullets", "title": "这是一个特别特别特别特别特别特别长的标题超过二十四个字", "points": ["a"], "notes": "n"}]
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
