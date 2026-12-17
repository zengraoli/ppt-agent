"""v0.3.2 Phase 7 (task doc 15, 17): withdrawing an outline approval after a stop, a stopped picture search doesn't count,
the page count note sent to the model."""
import json

from tests.test_agent import OUTLINE, call, run, tool_names

WITHDRAW = "我撤回了对大纲的确认，先不要生成。等我修改并重新确认大纲后再开始。"


def _stopped_conv(client, monkeypatch):
    """Approve the outline, then the run ends without a deck (as after a stop)."""
    cid = client.post("/api/conversations", json={}).json()["id"]
    run(client, monkeypatch, ["好的，开始"], cid, {"outline_approval": OUTLINE})
    return cid


def test_withdraw_after_stop(client, monkeypatch):
    from app.agent import loop
    from app.db import SessionLocal
    from app.models import Conversation, Message
    cid = _stopped_conv(client, monkeypatch)
    c = client.get(f"/api/conversations/{cid}").json()
    assert c["stage"] == "generating" and not c["deck_id"]
    r = client.post(f"/api/conversations/{cid}/withdraw-approval")
    assert r.status_code == 200
    d = r.json()
    assert d["stage"] == "outline" and d["messages"][-1]["kind"] == "approval_withdrawn" and d["messages"][-1]["role"] == "user"
    db = SessionLocal()
    conv = db.get(Conversation, cid)
    assert conv.outline_json is None and conv.stage == "outline"
    db.close()
    # write_slides is not offered any more; the model is told about the withdrawal
    _, fake = run(client, monkeypatch, ["好的，等你改"], cid, {"text": "我改一下"})
    assert "write_slides" not in tool_names(fake.requests[0])
    texts = [p["text"] for i in fake.requests[0]["input"] if i.get("role") == "user" for p in i["content"] if p["type"] == "input_text"]
    assert WITHDRAW in texts
    # a second withdrawal: nothing to withdraw
    assert client.post(f"/api/conversations/{cid}/withdraw-approval").status_code == 400
    # while running: 409
    loop.RUNS[cid] = loop.Run()
    try:
        db = SessionLocal()
        conv = db.get(Conversation, cid)
        conv.stage = "generating"
        db.commit()
        db.close()
        assert client.post(f"/api/conversations/{cid}/withdraw-approval").status_code == 409
    finally:
        loop.RUNS.pop(cid, None)
    db = SessionLocal()
    assert db.query(Message).filter_by(conversation_id=cid, kind="approval_withdrawn").count() == 1
    db.close()


def test_withdraw_refused_with_deck_or_wrong_stage(client, monkeypatch):
    from app.db import SessionLocal
    from app.models import Conversation
    cid = client.post("/api/conversations", json={}).json()["id"]
    assert client.post(f"/api/conversations/{cid}/withdraw-approval").status_code == 400  # intake
    cid = _stopped_conv(client, monkeypatch)
    db = SessionLocal()
    conv = db.get(Conversation, cid)
    conv.deck_id = "some-deck"
    db.commit()
    db.close()
    r = client.post(f"/api/conversations/{cid}/withdraw-approval")
    assert r.status_code == 400 and r.json()["detail"] == "现在没有可以撤回的确认"
    assert client.post("/api/conversations/nope/withdraw-approval").status_code == 404


def test_user_text_withdrawn_and_page_count():
    from app.agent.context import user_text
    from app.models import Message

    def msg(kind, content):
        return Message(kind=kind, role="user", content_json=json.dumps(content, ensure_ascii=False))
    assert user_text(msg("approval_withdrawn", {})) == WITHDRAW
    same = {**OUTLINE, "page_count": 7}
    base = "我确认了大纲（以这里为准，可能有我的修改），请开始生成：\n" + json.dumps(same, ensure_ascii=False)
    assert user_text(msg("outline_approval", {"outline": same, "text": ""})) == base  # unchanged when they agree
    no_count = {k: v for k, v in OUTLINE.items() if k != "page_count"}
    assert user_text(msg("outline_approval", {"outline": no_count, "text": ""})).endswith(json.dumps(no_count, ensure_ascii=False))
    more = user_text(msg("outline_approval", {"outline": {**OUTLINE, "page_count": 9}, "text": "补充一句"}))
    assert "注意：我把页数定为 9 页，上面只列了 7 页。请按 9 页生成，多出的 2 页由你补在合适的位置，封面、目录和结束页不重复。" in more
    assert more.endswith("\n补充：补充一句")
    less = user_text(msg("outline_approval", {"outline": {**OUTLINE, "page_count": 5}, "text": ""}))
    assert less.endswith("\n注意：我把页数定为 5 页，上面列了 7 页。请按 5 页生成，合并或删掉最不重要的 2 页，封面、目录和结束页保留。")


def test_stopped_picture_search_doesnt_count(client, monkeypatch):
    from app.agent import loop, tools_images
    calls = []
    cid = client.post("/api/conversations", json={}).json()["id"]

    def stopping(db, topic, count, cancelled, allow_figures=False, progress=None, stats=None):
        calls.append(topic)
        loop.RUNS[cid].cancel.set()  # the user stops while the search runs
        return []
    monkeypatch.setattr(tools_images, "find_news", stopping)
    run(client, monkeypatch, [[call("find_news_images", {"topic": "熊猫"}, "c1")]], cid,
        {"outline_approval": {**OUTLINE, "image_sources": ["web"]}})
    from app.db import SessionLocal
    from app.models import Message
    db = SessionLocal()
    res = [json.loads(m.content["output"]) for m in db.query(Message).filter_by(conversation_id=cid, kind="tool_result")]
    db.close()
    assert res == [{"images": [], "stopped": True, "note": "这次找图被停止，没有找完，不算找过；接着生成时如果还要网上的图，重新调用 find_news_images"}]

    found = [{"asset_id": "a1", "caption": "c", "width": 800, "height": 450, "site_name": "s", "page_title": "t", "url": "/assets/a1.jpg"}]
    monkeypatch.setattr(tools_images, "find_news", lambda db, topic, count, cancelled, allow_figures=False, progress=None, stats=None:
                        calls.append(topic) or found)
    run(client, monkeypatch, [[call("find_news_images", {"topic": "熊猫 再找"}, "c2")], [call("find_news_images", {"topic": "第三次"}, "c3")], "好"],
        cid, {"text": "继续"})
    assert calls == ["熊猫", "熊猫 再找"]  # searched again after the stop; not a third time after a real search


def test_zero_found_still_counts(client, monkeypatch):
    from app.agent import tools_images
    calls = []
    monkeypatch.setattr(tools_images, "find_news", lambda db, topic, count, cancelled, allow_figures=False, progress=None, stats=None:
                        calls.append(topic) or [])
    cid = client.post("/api/conversations", json={}).json()["id"]
    run(client, monkeypatch, [[call("find_news_images", {"topic": "a"}, "c1")], [call("find_news_images", {"topic": "b"}, "c2")], "好"],
        cid, {"outline_approval": {**OUTLINE, "image_sources": ["web"]}})
    assert calls == ["a"]
