"""How the 10 built-in checklists score on decks made without those skills (evidence that the 8 items are not what the
product does by default). Decks: P0 / P0.6 runs, S8 runs, T6 deck, plus any extra baseline decks passed on the command line.
    python experiments/11-skills/baseline_scores.py [extra.deck.json ...]"""
import glob
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE))
import checks  # noqa: E402

files = sorted(glob.glob(str(HERE / "out" / "runs" / "*.deck.json"))) + sorted(glob.glob(str(ROOT / "e2e" / "out" / "v032" / "s8" / "*.deck.json")))
files += [str(ROOT / "e2e" / "out" / "v032" / "t6" / "after.deck.json")] + sys.argv[1:]
# which skill (if any) each deck was made with: a deck made with skill X does not count as a baseline for X
made_with = {"A2-skill": "academic-talk", "A-skill": "academic-talk", "S8-academic": "academic-talk", "C2-skill": "consulting-report",
             "C-skill": "consulting-report", "S8-consulting": "consulting-report"}
out = {}
for sid, fn in checks.SKILL_CHECKS.items():
    rows = []
    for f in files:
        name = Path(f).name.replace(".deck.json", "")
        if any(name.startswith(k) and v == sid for k, v in made_with.items()) or name.startswith("B3-"):
            continue
        d = json.loads(Path(f).read_text(encoding="utf-8"))
        r = fn({}, d)
        rows.append({"deck": name, "passed": sum(r.values()), "items": [k for k, v in r.items() if v]})
    rows.sort(key=lambda r: -r["passed"])
    out[sid] = {"decks": len(rows), "max": rows[0]["passed"] if rows else None, "best": rows[:2]}
    print(sid, "baseline decks", len(rows), "max", out[sid]["max"], rows[0]["deck"] if rows else "", rows[0]["items"] if rows else "")
(HERE / "out" / "baseline_scores.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
