"""Probe: a step whose output is reasoning + a short text + parallel tool calls. Which order does DeepSeek accept back?
Not product code.

usage: python probe_text_before_calls.py N [MODEL]
"""
import json
import sys
from collections import Counter

from probe_reasoning import TOOLS, USER, client

MODEL = sys.argv[2] if len(sys.argv) > 2 else "deepseek-flash"
INSTR = "先用一句话告诉用户你要做什么，然后在同一次回复里分别为两个城市调用工具。"


def fresh():
    s = client.responses.create(model=MODEL, instructions=INSTR, input=USER, tools=TOOLS, store=False, stream=True,
                                reasoning={"effort": "medium"})
    r = next(ev.response for ev in s if ev.type == "response.completed")
    return [o.model_dump(exclude_none=True, exclude={"status"}) for o in r.output]


def ok(inp):
    try:
        s = client.responses.create(model=MODEL, instructions=INSTR, input=inp, tools=TOOLS, store=False, stream=True, reasoning={"effort": "medium"})
        next(ev.response for ev in s if ev.type == "response.completed")
        return True
    except Exception:  # noqa: BLE001
        return False


res = Counter()
for _ in range(int(sys.argv[1])):
    items = fresh()
    order = [i["type"] for i in items]
    res["output order: " + ",".join(order)] += 1
    rs = [i for i in items if i["type"] == "reasoning"]
    texts = [{"role": "assistant", "content": [{"type": "output_text", "text": c["text"]}]} for i in items if i["type"] == "message" for c in i["content"] if c.get("type") == "output_text"]
    calls = [{"type": "function_call", "call_id": c["call_id"], "name": c["name"], "arguments": c["arguments"]} for c in items if c["type"] == "function_call"]
    outs = [{"type": "function_call_output", "call_id": c["call_id"], "output": json.dumps({"temp": 20})} for c in calls]
    if not texts or not calls:
        continue
    for label, inp in (("text, reasoning, calls, outputs (loop.py now)", USER + texts + rs + calls + outs),
                       ("reasoning, text, calls, outputs (model's order)", USER + rs + texts + calls + outs)):
        res[label + (" OK" if ok(inp) else " FAIL")] += 1
for k, v in sorted(res.items()):
    print(f"{v:3d}  {k}")
