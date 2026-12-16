"""Probe: what DeepSeek's Responses API needs back after a tool call (reasoning item round trip). Not product code.

usage: python probe_reasoning.py   (a few tiny deepseek-flash requests)
"""
import json

import httpx
from openai import OpenAI

from common import DS_BASE, env_value

client = OpenAI(api_key=env_value("DEEPSEEK_API_KEY"), base_url=DS_BASE, http_client=httpx.Client(trust_env=False, timeout=120))
TOOLS = [{"type": "function", "name": "get_weather", "description": "查天气", "parameters": {"type": "object", "properties": {"city": {"type": "string"}}, "required": ["city"], "additionalProperties": False}, "strict": True}]
USER = [{"role": "developer", "content": "你是助手。"}, {"role": "user", "content": "北京和上海今天天气怎么样？先查再回答。"}]


def first(**kw):
    s = client.responses.create(model="deepseek-flash", instructions="必须用工具查天气。", input=USER, tools=TOOLS, store=False, stream=True,
                                include=["reasoning.encrypted_content"], reasoning={"effort": "medium"}, parallel_tool_calls=True, **kw)
    return next(ev.response for ev in s if ev.type == "response.completed")


if __name__ == "__main__":
    r = first() if __name__ == "__main__" else None
    items = [o.model_dump(exclude_none=True, exclude={"status"}) for o in r.output]
    print("output item types:", [(i["type"], sorted(i.keys())) for i in items])
    for i in items:
        if i["type"] == "reasoning":
            print("reasoning item keys/content types:", sorted(i), [c.get("type") for c in i.get("content") or []], "summary:", len(i.get("summary") or []))
    calls = [i for i in items if i["type"] == "function_call"]
    outs = [{"type": "function_call_output", "call_id": c["call_id"], "output": json.dumps({"temp": 20})} for c in calls]


    def second(label, inp):
        try:
            s = client.responses.create(model="deepseek-flash", instructions="必须用工具查天气。", input=inp, tools=TOOLS, store=False, stream=True,
                                        reasoning={"effort": "medium"})
            resp = next(ev.response for ev in s if ev.type == "response.completed")
            print(label, "OK:", resp.output_text[:40].replace("\n", " "))
        except Exception as e:  # noqa: BLE001
            print(label, "FAIL:", str(e)[:200])


    reasoning = [i for i in items if i["type"] == "reasoning"]
    second("A all output items in order + outputs", USER + items + outs)
    # loop.py: _merge_turn_items puts this turn's reasoning before the first function_call it preceded; calls stored as
    # {type function_call, call_id, name, arguments} by context.history_items
    plain_calls = [{"type": "function_call", "call_id": c["call_id"], "name": c["name"], "arguments": c["arguments"]} for c in calls]
    second("B reasoning + plain calls + outputs (loop.py shape)", USER + reasoning + plain_calls + outs)
    second("C no reasoning", USER + plain_calls + outs)
    second("D calls and outputs interleaved, reasoning first", USER + reasoning + [x for c, o in zip(plain_calls, outs) for x in (c, o)])
    second("E interleaved, reasoning copied before every call", USER + [x for c, o in zip(plain_calls, outs) for x in (*reasoning, c, o)])
    second("F interleaved, no reasoning", USER + [x for c, o in zip(plain_calls, outs) for x in (c, o)])
    r2 = first() if False else None
    s = client.responses.create(model="deepseek-flash", instructions="必须用工具查天气。", input=USER, tools=TOOLS, store=False, stream=True,
                                reasoning={"effort": "medium"}, parallel_tool_calls=False)
    resp = next(ev.response for ev in s if ev.type == "response.completed")
    print("G parallel_tool_calls=False -> function calls in one response:", sum(o.type == "function_call" for o in resp.output))
