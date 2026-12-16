"""Copy representative V2 HTML into backend/tests/fixtures/free/ (task doc 12, Phase 0) with an index of what each one needs."""
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
DST = HERE.parents[1] / "backend" / "tests" / "fixtures" / "free"
PICK = [("light", "01-cover", 0), ("light", "02-toc", 0), ("dark", "08-statement", 0), ("dark", "18-end", 0),
        ("light", "05-cards", 0), ("dark", "11-table", 0), ("light", "10-timeline", 0), ("dark", "06-image_text", 0),
        ("light", "16-bullets-dense", 0), ("dark", "13-phases", 0),
        ("light", "09-flow", 0), ("dark", "09-flow", 0)]  # the last two: first attempt had hard problems (missing content)
DST.mkdir(parents=True, exist_ok=True)
index = []
runs = {}
for tag, name, k in PICK:
    run = runs.setdefault(tag, json.loads((HERE / "out" / f"v2-{tag}.json").read_text(encoding="utf-8")))
    p = next(p for p in run["pages"] if p["name"] == name)
    a = p["design"]["attempts"][k]
    fn = f"{tag}-{name}-v{k + 1}.html"
    (DST / fn).write_text(a["html"], encoding="utf-8")
    index.append({"file": fn, "style": run["style_key"], "kind": p["frame"]["kind"], "layout": p["layout"], "body": p["frame"]["body"],
                  "spec": p["frame"]["spec"], "background": p["frame"]["background"]["color"], "brief": p["design"]["brief"],
                  "phase0": {"elements": len(a["elements"]), "hard": a["hard"], "soft": a["soft"], "notes": a["notes"], "stats": a["stats"]}})
(DST / "index.json").write_text(json.dumps(index, ensure_ascii=False, indent=1), encoding="utf-8")
print(len(index), "fixtures in", DST)
