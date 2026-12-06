import json

from app.agent.compact import KEEP_TURNS, compact
from app.agent.context import build_input, paired


def make_conv(client):
    from app import db
    from app.models import Conversation
    from app.services.deck_ops import create_deck
    from app.store import add_message
    s = db.SessionLocal()
    conv = Conversation(title="长对话", stage="ready",
                        outline_json=json.dumps({"title": "浮游花园", "sections": [{"title": "算法", "slides": [{"title": "泰森多边形"}]}]}, ensure_ascii=False),
                        requirements_json=json.dumps({"页数": "12 页"}, ensure_ascii=False))
    s.add(conv)
    s.commit()
    deck = json.loads(open("tests/fixtures/deck_v3.json", encoding="utf-8").read())
    deck["id"] = "deckC"
    create_deck(s, conv, deck)
    for i in range(20):
        add_message(s, conv.id, "user", "text", {"text": f"第 {i} 轮的要求：" + "很长的内容" * 50})
        add_message(s, conv.id, "assistant", "tool_call", {"call_id": f"c{i}", "name": "web_search", "arguments": "{}"})
        add_message(s, conv.id, "tool", "tool_result", {"call_id": f"c{i}", "name": "web_search", "output": "搜索结果" * 400})
        add_message(s, conv.id, "assistant", "text", {"text": f"第 {i} 轮已完成"})
    conv.last_input_tokens = 200_000
    s.commit()
    return s, conv


def test_compaction_keeps_state(client):
    s, conv = make_conv(client)
    seen = {}
    n = compact(s, conv, summarize=lambda text: seen.setdefault("t", text) and "摘要：用户在做浮游花园汇报，前 14 轮讨论了配色和算法。")
    assert n == 14 * 4
    assert "第 0 轮的要求" in seen["t"] and "第 13 轮已完成" in seen["t"] and "第 14 轮" not in seen["t"]
    inp = build_input(s, conv, 10 ** 9, [])
    state = inp[0]["content"]
    assert "已确认的大纲" in state and "浮游花园" in state and "泰森多边形" in state  # never compacted
    assert "slide_id=" in state and "已确认的要求" in state
    assert inp[1]["role"] == "developer" and "摘要" in inp[1]["content"]
    users = [i for i in inp if i.get("role") == "user"]
    assert len(users) == KEEP_TURNS and "第 14 轮" in users[0]["content"][0]["text"]
    # old tool results are slimmed in history
    outs = [i["output"] for i in inp if i.get("type") == "function_call_output"]
    assert all(len(o) < 700 for o in outs)
    s.close()


def test_paired_drops_dangling_calls():
    items = [{"type": "function_call", "call_id": "a"}, {"type": "function_call_output", "call_id": "a"},
             {"type": "function_call", "call_id": "b"}, {"role": "user", "content": []}, {"type": "function_call_output", "call_id": "z"}]
    assert [i.get("call_id") for i in paired(items)] == ["a", "a", None]
