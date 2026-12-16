"""G7 (task doc 12, Phase 3): real agent run up to the outline card with gen_mode html and template; the outline must carry
gen_mode, style_brief and template_id in both cases.

    python g7.py PORT html|template       # questions are answered with their defaults; prints the outline fields
"""
import json
import sys
import time

import httpx

PORT, MODE = sys.argv[1], sys.argv[2]
c = httpx.Client(base_url=f"http://127.0.0.1:{PORT}", timeout=httpx.Timeout(900, connect=10), trust_env=False)


def turn(cid, body):
    ev, name = [], None
    with c.stream("POST", f"/api/conversations/{cid}/messages", json=body) as r:
        for line in r.iter_lines():
            if line.startswith("event:"):
                name = line[6:].strip()
            elif line.startswith("data:"):
                ev.append((name, json.loads(line[5:])))
    return ev


t0 = time.time()
cid = c.post("/api/conversations", json={}).json()["id"]
ev = turn(cid, {"text": "做一份 8 页左右介绍二十四节气的PPT，给小学高年级学生看", "gen_mode": MODE})
for _ in range(2):
    if any(e == "outline" for e, _ in ev):
        break
    qs = [d for e, d in ev if e == "questions"]
    if qs:
        ev = turn(cid, {"answers": [{"id": q["id"], "question": q["question"],
                                     "answer": next((o["label"] for o in q["options"] if o["value"] == q.get("default")), q["options"][0]["label"])}
                                    for q in qs[0]["questions"]]})
    else:
        ev = turn(cid, {"text": "按默认继续，直接给出大纲"})
o = next((d["outline"] for e, d in ev if e == "outline"), None)
conv = c.get(f"/api/conversations/{cid}").json()
print(json.dumps({"mode_sent": MODE, "conv": cid, "seconds": round(time.time() - t0, 1), "conv_gen_mode": conv.get("gen_mode"),
                  "outline": {k: (o or {}).get(k) for k in ("gen_mode", "style_brief", "template_id", "title", "page_count")}}, ensure_ascii=False))
