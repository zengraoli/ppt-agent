"""Probe: how often each input shape fails after a parallel tool call (deepseek-flash). Not product code.

usage: python probe_reasoning_rate.py N [MODEL]
"""
import json
import sys
from collections import Counter

from probe_reasoning import TOOLS, USER, client

MODEL = sys.argv[2] if len(sys.argv) > 2 else "deepseek-flash"


def fresh():
    s = client.responses.create(model=MODEL, instructions="必须用工具查天气，两个城市分别调用一次。", input=USER, tools=TOOLS, store=False,
                                stream=True, reasoning={"effort": "medium"}, parallel_tool_calls=True)
    r = next(ev.response for ev in s if ev.type == "response.completed")
    return [o.model_dump(exclude_none=True, exclude={"status"}) for o in r.output]


def ok(inp):
    try:
        s = client.responses.create(model=MODEL, instructions="必须用工具查天气。", input=inp, tools=TOOLS, store=False, stream=True, reasoning={"effort": "medium"})
        next(ev.response for ev in s if ev.type == "response.completed")
        return True
    except Exception as e:  # noqa: BLE001
        return "reasoning_text" in str(e) and False


res = Counter()
n = int(sys.argv[1])
for _ in range(n):
    items = fresh()
    rs = [i for i in items if i["type"] == "reasoning"]
    calls = [{"type": "function_call", "call_id": c["call_id"], "name": c["name"], "arguments": c["arguments"]} for c in items if c["type"] == "function_call"]
    outs = [{"type": "function_call_output", "call_id": c["call_id"], "output": json.dumps({"temp": 20})} for c in calls]
    res["rounds"] += 1
    res[f"calls={len(calls)}"] += 1
    if len(calls) < 2:
        continue
    for label, inp in (("grouped: reasoning, calls, outputs", USER + rs + calls + outs),
                       ("interleaved: reasoning, call, out, call, out", USER + rs + [x for c, o in zip(calls, outs) for x in (c, o)]),
                       ("interleaved, reasoning before every call", USER + [x for c, o in zip(calls, outs) for x in (*rs, c, o)])):
        res[label + (" OK" if ok(inp) else " FAIL")] += 1
for k, v in sorted(res.items()):
    print(f"{v:3d}  {k}")
