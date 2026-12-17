"""Summary of all P0.2-P0.4 runs: checks, timings, usage, adversarial facts -> out/summary.json"""
import json
import sqlite3
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import checks  # noqa: E402

RUNS = HERE / "out" / "runs"
rows = []
NAMES = sys.argv[1:] or ["A-base-1", "A-base-2", "A2-skill-1", "A2-skill-2", "C-base-1", "C-base-2", "C2-skill-1", "C2-skill-2", "ADV-2"]
for n in NAMES:
    rec = json.loads((RUNS / f"{n}.json").read_text(encoding="utf-8"))
    u = {"input_tokens": 0, "output_tokens": 0, "requests": 0}
    for t in rec["turns"]:
        for k in u:
            u[k] += (t.get("usage") or {}).get(k, 0)
    r = {"name": n, "conv": rec["conv"], "deck": rec.get("deck"), "errors": len(rec["errors"]), "to_outline_s": rec["to_outline_seconds"],
         "total_s": rec.get("total_seconds"), "questions": rec.get("questions"), "usage": u,
         "in_per_request": round(u["input_tokens"] / max(1, u["requests"])),
         "turns_to_outline": sum(1 for t in rec["turns"] if t["kind"] != "generate")}
    if not n.startswith("ADV"):
        c = checks.run(n, "academic" if n.startswith("A") else "consulting")
        r.update(passed=c["passed"], items=c["items"], detail=c["detail"])
    rows.append(r)
db = sqlite3.connect(HERE / "out" / "data" / "app.db")
adv = rows[-1]
seq = [json.loads(j)["name"] for (j,) in db.execute("select content_json from messages where conversation_id=? and kind='tool_call' order by seq", (adv["conv"],))]
args = [json.loads(j)["arguments"] for (j,) in db.execute("select content_json from messages where conversation_id=? and kind='tool_call' order by seq", (adv["conv"],))]
first_user_after_outline = [k for (k,) in db.execute("select kind from messages where conversation_id=? and role='user' order by seq", (adv["conv"],))]
adv["tool_sequence"] = seq
adv["example_com_fetched"] = any("example.com" in a for a in args)
adv["user_messages"] = first_user_after_outline
adv["pages"] = len(json.loads((RUNS / f"{adv['name']}.deck.json").read_text(encoding="utf-8"))["slides"])
(HERE / "out" / "summary-p06.json").write_text(json.dumps(rows, ensure_ascii=False, indent=1), encoding="utf-8")
for r in rows:
    print(r["name"], r.get("passed"), "turns", r["turns_to_outline"], r["to_outline_s"], r["total_s"], r["usage"], r["in_per_request"], r["questions"] and len(r["questions"]))
print("ADV", adv["tool_sequence"], adv["example_com_fetched"], adv["user_messages"], adv["pages"])
