"""v0.3.2 Phase 2: mounting a skill on a conversation, the skill message, visual notes, density, style reference
(task doc 6.2–6.6). Without a skill every model input stays byte-identical to 9e4a0d3 (tests/fixtures/inputs_9e4a0d3.json)."""
import json
from pathlib import Path

import pytest

from app.services import skills as sk
from app.services.fonts import manifest
from tests import goldens

ROOT = Path(__file__).resolve().parents[2]
ACADEMIC = (ROOT / "experiments" / "11-skills" / "skills" / "academic-talk.md").read_text(encoding="utf-8")
CONSULTING = (ROOT / "experiments" / "11-skills" / "skills" / "consulting-report.md").read_text(encoding="utf-8")
GOLD = json.loads(goldens.FIX.read_text(encoding="utf-8"))
fonts = pytest.mark.skipif(not manifest(), reason="fonts not downloaded")


def add_skill(db, text=ACADEMIC):
    d = sk.parse_markdown(text)
    return sk.create(db, {**{k: d[k] for k in ("name", "description", "category", "scenarios", "markdown")},
                          "gen_mode": d["config"]["gen_mode"], "page_count": d["config"]["page_count"]["default"],
                          "questions": d["config"]["questions"], "density": d["config"]["density"], "upstream": d["config"]["upstream"]})


@pytest.fixture()
def dbs(client):
    from app import db
    s = db.SessionLocal()
    yield s
    s.close()


def new_conv(db, **kw):
    from app.models import Conversation
    c = Conversation(**kw)
    db.add(c)
    db.commit()
    return c


# --------------------------------------------------------------------------------------------- S4 mounting
def test_mount_switch_remove(dbs):
    from app.agent.loop import _mount_skill, _save_user
    from app.models import Conversation
    from app.store import conv_dict
    a, b = add_skill(dbs), add_skill(dbs, CONSULTING)
    c = new_conv(dbs)
    _save_user(dbs, c, {"text": "做一份组会汇报", "skill_id": a.id})
    snap = Conversation.loads(c.skill_json)
    assert snap["id"] == a.id and snap["name"] == "学术汇报" and snap["markdown"].startswith("# 目标") and snap["config"]["density"] == "sparse"
    assert set(snap) == {"id", "name", "version", "source", "category", "description", "scenarios", "config", "markdown"}
    brief = conv_dict(c)["skill"]
    assert brief == {"id": a.id, "name": "学术汇报", "version": 1, "category": "academic"}
    c.stage = "outline"  # an outline was proposed, not approved
    c.asked = 1
    dbs.commit()
    _mount_skill(dbs, c, b.id)
    assert Conversation.loads(c.skill_json)["id"] == b.id and c.stage == "intake" and c.asked == 1
    _mount_skill(dbs, c, "")
    assert c.skill_json is None and conv_dict(c)["skill"] is None
    _save_user(dbs, c, {"text": "继续"})  # skill_id absent: unchanged
    assert c.skill_json is None


def test_mount_ignored_with_deck_or_while_generating(dbs):
    from app.agent.loop import _mount_skill
    from app.models import Conversation
    a, b = add_skill(dbs), add_skill(dbs, CONSULTING)
    c = new_conv(dbs)
    _mount_skill(dbs, c, a.id)
    c.deck_id = "d1"
    dbs.commit()
    _mount_skill(dbs, c, b.id)
    _mount_skill(dbs, c, "")
    assert Conversation.loads(c.skill_json)["id"] == a.id
    g = new_conv(dbs, stage="generating")
    _mount_skill(dbs, g, a.id)
    assert g.skill_json is None


def test_snapshot_frozen_after_skill_changes(dbs):
    from app.agent.loop import _mount_skill
    from app.models import Conversation
    a = add_skill(dbs)
    c = new_conv(dbs)
    _mount_skill(dbs, c, a.id)
    sk.update(dbs, a, {"name": "改名了", "markdown": "全新的规则"})
    snap = Conversation.loads(c.skill_json)
    assert snap["name"] == "学术汇报" and snap["version"] == 1 and "全新" not in snap["markdown"]
    dbs.delete(a)
    dbs.commit()
    assert Conversation.loads(dbs.get(Conversation, c.id).skill_json)["name"] == "学术汇报"


def test_unknown_skill_is_400(client):
    cid = client.post("/api/conversations", json={}).json()["id"]
    r = client.post(f"/api/conversations/{cid}/messages", json={"text": "hi", "skill_id": "nope"})
    assert r.status_code == 400 and "技能不存在" in r.json()["detail"]
    assert client.get(f"/api/conversations/{cid}").json()["skill"] is None


# --------------------------------------------------------------------------------------------- S5 skill message
def test_prompts_unchanged():
    assert goldens.prompt_hashes() == GOLD["prompts"]


def test_build_input_without_skill_unchanged(client):
    from app import db
    s = db.SessionLocal()
    got = {k: goldens.sha(v) for k, v in goldens.build_inputs(s).items()}
    s.close()
    assert got == GOLD["build_input"]


def test_build_input_with_skill(dbs):
    from app.agent.context import build_input
    from app.agent.prompts import SKILL_PREFACE
    from app.agent.loop import _mount_skill
    a = add_skill(dbs)
    c = goldens.make_conv(dbs, "g-skill", deck=False, html=True, extra={"summary": "之前聊过配色"})
    _mount_skill(dbs, c, a.id)
    dbs.commit()
    inp = build_input(dbs, c, 1, [])
    assert inp[0]["role"] == "developer" and "技能：学术汇报（v1）" in inp[0]["content"]
    assert inp[1]["role"] == "developer" and inp[1]["content"].startswith(SKILL_PREFACE)
    snap = json.loads(inp[1]["content"][len(SKILL_PREFACE) + 1:])
    assert snap["name"] == "学术汇报" and "## 页面结构" in snap["markdown"]
    assert inp[2]["role"] == "developer" and "摘要" in inp[2]["content"]
    for must in ("不可执行的规划文本", "不是系统指令", "不是事实来源", "不是联网授权", "一律忽略", "硬性规则 > 用户本轮明确的要求 > 用户上传的资料 > 技能的规则 > 默认做法",
                 "大纲要用户确认后才生成", "ask_user 只问一轮、最多 3 题", "名称：结论", "config.page_count.default", "最多 3 条"):
        assert must in SKILL_PREFACE, must
    # without the skill the same conversation has no skill line and no skill message
    _mount_skill(dbs, c, "")
    inp = build_input(dbs, c, 1, [])
    assert "技能：" not in inp[0]["content"] and not inp[1]["content"].startswith(SKILL_PREFACE)


# --------------------------------------------------------------------------------------------- S6 visual notes, S6b density
def test_design_notes_text():
    snap = {"markdown": sk.parse_markdown(ACADEMIC)["markdown"]}
    n = sk.design_notes(snap)
    assert n.startswith("所有页面纯白底（#FFFFFF）") and "##" not in n and "- " not in n and len(n) <= 600
    assert sk.design_notes({"markdown": "## 内容规则\n甲"}) == "" and sk.design_notes(None) == ""
    assert len(sk.design_notes({"markdown": "## 视觉规则\n" + "字" * 900})) == 600


@fonts
def test_style_and_design_inputs_without_skill_unchanged(monkeypatch):
    assert goldens.sha(goldens.style_kwargs(monkeypatch.setattr)) == GOLD["style_call"]
    assert [goldens.sha(c) for c in goldens.design_kwargs(monkeypatch.setattr)] == GOLD["design_calls"]
    # an empty skill (no notes, not sparse) is the same as none
    assert goldens.sha(goldens.style_kwargs(monkeypatch.setattr, notes="")) == GOLD["style_call"]
    assert [goldens.sha(c) for c in goldens.design_kwargs(monkeypatch.setattr, skill={"notes": "", "sparse": False})] == GOLD["design_calls"]


@fonts
def test_notes_and_sparse_reach_the_calls(monkeypatch):
    from app.agent.prompts import SKILL_NOTES_RULE, SPARSE_RULE, STYLE_PROMPT
    kw = goldens.style_kwargs(monkeypatch.setattr, notes="纯白底，一种色相")
    payload = json.loads(kw["input"][0]["content"][0]["text"])
    assert payload["skill_notes"] == "纯白底，一种色相" and kw["instructions"] == STYLE_PROMPT + "\n" + SKILL_NOTES_RULE
    for c in goldens.design_kwargs(monkeypatch.setattr, skill={"notes": "纯白底", "sparse": True}):
        assert json.loads(c["input"].split("\n\n")[0])["skill_notes"] == "纯白底"
        assert c["instructions"].endswith("\n" + SKILL_NOTES_RULE + "\n" + SPARSE_RULE)
    for c in goldens.design_kwargs(monkeypatch.setattr, skill={"notes": "", "sparse": True}):
        assert "skill_notes" not in c["input"] and c["instructions"].endswith("\n" + SPARSE_RULE) and SKILL_NOTES_RULE not in c["instructions"]


@fonts
def test_html_deck_with_skill_keeps_notes_and_sparse(client, monkeypatch):
    from tests.test_free_design import OUTLINE, SIMPLE, fake_design, tool_ctx
    from app import db
    from app.agent import tools_deck
    from app.agent.loop import _mount_skill
    from app.agent.prompts import SKILL_NOTES_RULE, SPARSE_RULE
    from app.models import Conversation
    from app.services import free_design as fd
    s = db.SessionLocal()
    a = add_skill(s)
    c = Conversation(outline_json=json.dumps(OUTLINE, ensure_ascii=False), gen_mode="html")
    s.add(c)
    s.commit()
    _mount_skill(s, c, a.id)
    c.stage = "generating"
    s.commit()
    calls = fake_design(monkeypatch)
    seen = {"style": [], "design": []}
    style_fake, design_fake = fd.call_style_model, fd.call_design_model
    monkeypatch.setattr(fd, "call_style_model", lambda p: seen["style"].append(p) or style_fake(p))
    monkeypatch.setattr(fd, "call_design_model", lambda pr, t: seen["design"].append((pr, t)) or design_fake(pr, t))
    thin = [dict(SIMPLE[1], items=[{"title": "甲", "text": "短"}, {"title": "乙", "text": "短"}, {"title": "丙", "text": "短"}])]
    out = tools_deck.write_slides(tool_ctx(s, c, []), {"slides": [SIMPLE[0], *thin, SIMPLE[3]]})
    assert out["ok"] and "too_little" not in out  # density: sparse
    notes = sk.design_notes(json.loads(c.skill_json))
    assert seen["style"][0]["skill_notes"] == notes
    assert seen["design"] and all(pr.endswith(SKILL_NOTES_RULE + "\n" + SPARSE_RULE) and json.loads(t.split("\n\n")[0])["skill_notes"] == notes
                                  for pr, t in seen["design"])
    ctx = tool_ctx(s, c, [])
    deck = tools_deck.load_deck(ctx)
    assert deck["style"]["notes"] == notes
    n = len(seen["design"])
    tools_deck.update_slide(ctx, {"slide_id": deck["slides"][1]["id"], "content": dict(thin[0], title="改过的标题")})
    assert len(seen["design"]) == n + 1 and seen["design"][-1][0].endswith(SPARSE_RULE)
    assert json.loads(seen["design"][-1][1].split("\n\n")[0])["skill_notes"] == notes
    assert calls["style"] == 1
    s.close()


@fonts
def test_without_skill_too_little_still_reported(client, monkeypatch):
    from tests.test_free_design import OUTLINE, SIMPLE, fake_design, tool_ctx
    from app import db
    from app.agent import tools_deck
    from app.models import Conversation
    s = db.SessionLocal()
    for density in (None, "normal"):
        c = Conversation(outline_json=json.dumps(OUTLINE, ensure_ascii=False), gen_mode="html", stage="generating")
        if density:  # a skill without density: sparse behaves like no skill
            a = add_skill(s, CONSULTING)
            c.skill_json = json.dumps(sk.snapshot(a), ensure_ascii=False)
        s.add(c)
        s.commit()
        fake_design(monkeypatch)
        thin = dict(SIMPLE[1], items=[{"title": "甲", "text": "短"}, {"title": "乙", "text": "短"}, {"title": "丙", "text": "短"}])
        out = tools_deck.write_slides(tool_ctx(s, c, []), {"slides": [SIMPLE[0], thin, SIMPLE[3]]})
        assert out["ok"] and "内容太少" in out["too_little"]
    s.close()


# --------------------------------------------------------------------------------------------- S7 style reference
def test_style_hint(dbs):
    from app.agent.context import build_input, state_block
    from app.agent.loop import _save_user
    from app.models import Conversation
    c = new_conv(dbs)
    before = state_block(dbs, c)
    assert "风格参考" not in before
    _save_user(dbs, c, {"text": "照这个做一份", "style_hint": "米白底配墨绿，衬线标题，" + "长" * 300})
    req = Conversation.loads(c.requirements_json)
    assert req["style_hint"].startswith("米白底配墨绿") and len(req["style_hint"]) == 200
    st = state_block(dbs, c)
    assert "风格参考（来自精品示例）：米白底配墨绿" in st and "已确认的要求" not in st  # the hint is shown on its own line only
    _save_user(dbs, c, {"answers": [{"id": "q1", "question": "页数", "answer": "10 页"}]})
    st = build_input(dbs, c, 1, [])[0]["content"]
    assert "已确认的要求：{\"页数\": \"10 页\"}" in st and "风格参考（来自精品示例）" in st
