"""Driver for P0.2-P0.4 through the HTTP API of server.py (questions answered with their defaults).
    python experiments/11-skills/run.py NAME SKILL|none "主题" [--until outline]
Writes out/runs/NAME.json (+ NAME.deck.json and NAME.pptx when a deck was made)."""
import json
import os
import sys
import time
from pathlib import Path

import httpx

HERE = Path(__file__).resolve().parent
OUT = HERE / "out"
RUNS = OUT / "runs"
RUNS.mkdir(parents=True, exist_ok=True)
BASE = os.environ.get("PPT_BASE", "http://127.0.0.1:8021")
c = httpx.Client(base_url=BASE, timeout=httpx.Timeout(1800, connect=10), trust_env=False)


def stream(cid, body):
    events, t0 = [], time.time()
    with c.stream("POST", f"/api/conversations/{cid}/messages", json=body) as r:
        ev = None
        for line in r.iter_lines():
            if line.startswith("event:"):
                ev = line[6:].strip()
            elif line.startswith("data:"):
                d = json.loads(line[5:])
                events.append((round(time.time() - t0, 1), ev, d))
                if ev in ("tool_start", "error", "done"):
                    print(f"  [{time.time() - t0:6.1f}s] {ev} {d.get('name', '')} {str(d.get('args') or '')[:120]} {d.get('message') or ''}", flush=True)
    return events, round(time.time() - t0, 1)


def tool_calls(ev):
    return [{"name": d.get("name"), "args": d.get("args")} for _, e, d in ev if e == "tool_start"]


def usage(ev):
    return next((d.get("usage") for _, e, d in ev if e == "done"), None)


def main(name, skill, topic, until=None):
    cid = c.post("/api/conversations", json={}).json()["id"]
    m = json.loads((OUT / "mounts.json").read_text(encoding="utf-8")) if (OUT / "mounts.json").exists() else {}
    if skill != "none":
        m[cid] = skill
        (OUT / "mounts.json").write_text(json.dumps(m, ensure_ascii=False, indent=1), encoding="utf-8")
    print(name, "conversation", cid, "skill", skill, flush=True)
    rec = {"name": name, "conv": cid, "skill": skill, "topic": topic, "turns": [], "resends": 0, "errors": []}
    t_start = time.time()
    ev, dt = stream(cid, {"text": topic, "gen_mode": "html", "template_id": None})
    rec["turns"].append({"kind": "first", "seconds": dt, "usage": usage(ev), "tools": tool_calls(ev)})
    for _ in range(3):
        if any(e == "outline" for _, e, _ in ev):
            break
        qs = [d for _, e, d in ev if e == "questions"]
        if qs:
            rec["questions"] = [q["question"] for q in qs[0]["questions"]]
            answers = [{"id": q["id"], "question": q["question"],
                        "answer": next((o["label"] for o in q["options"] if o["value"] == q.get("default")), q["options"][0]["label"])}
                       for q in qs[0]["questions"]]
            ev, dt = stream(cid, {"answers": answers})
            rec["turns"].append({"kind": "answers", "seconds": dt, "usage": usage(ev), "tools": tool_calls(ev)})
        else:
            rec["resends"] += 1
            ev, dt = stream(cid, {"text": "请直接给出大纲"})
            rec["turns"].append({"kind": "resend", "seconds": dt, "usage": usage(ev), "tools": tool_calls(ev)})
    rec["to_outline_seconds"] = round(time.time() - t_start, 1)
    outl = [d for _, e, d in ev if e == "outline"]
    rec["errors"] += [d for _, e, d in ev if e == "error"]
    if not outl:
        rec["outline"] = None
        (RUNS / f"{name}.json").write_text(json.dumps(rec, ensure_ascii=False, indent=1), encoding="utf-8")
        print("NO OUTLINE")
        return
    outline = outl[0]["outline"]
    rec["outline"] = outline
    if until == "outline":
        (RUNS / f"{name}.json").write_text(json.dumps(rec, ensure_ascii=False, indent=1), encoding="utf-8")
        return
    outline["image_sources"] = []
    outline["gen_mode"] = "html"
    ev, dt = stream(cid, {"outline_approval": outline})
    rec["turns"].append({"kind": "generate", "seconds": dt, "usage": usage(ev), "tools": tool_calls(ev)})
    rec["errors"] += [d for _, e, d in ev if e == "error"]
    rec["final_text"] = "".join(d.get("text", "") for _, e, d in ev if e == "message_delta")[-3000:]
    conv = c.get(f"/api/conversations/{cid}").json()
    rec["deck"] = conv.get("deck_id")
    rec["total_seconds"] = round(time.time() - t_start, 1)
    if rec["deck"]:
        deck = c.get(f"/api/decks/{rec['deck']}").json()
        (RUNS / f"{name}.deck.json").write_text(json.dumps(deck, ensure_ascii=False), encoding="utf-8")
        r = c.get(f"/api/decks/{rec['deck']}/export.pptx")
        (RUNS / f"{name}.pptx").write_bytes(r.content)
    (RUNS / f"{name}.json").write_text(json.dumps(rec, ensure_ascii=False, indent=1), encoding="utf-8")
    print("RESULT", name, rec["deck"], rec["to_outline_seconds"], rec["total_seconds"], len(rec["errors"]), "errors")


if __name__ == "__main__":
    a = sys.argv[1:]
    until = a[a.index("--until") + 1] if "--until" in a else None
    main(a[0], a[1], a[2], until)
