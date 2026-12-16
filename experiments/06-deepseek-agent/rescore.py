"""Recompute result.json metrics for a finished run (e.g. after a metrics fix) without calling any model.

usage: python experiments/06-deepseek-agent/rescore.py out/<MODEL>/<S>_r<N> [--data NAME --port N]
"""
import json
import sys
from pathlib import Path

import metrics
from run_scenario import Runner

d = Path(sys.argv[1])
res = json.loads((d / "result.json").read_text(encoding="utf-8"))
arg = lambda n: sys.argv[sys.argv.index(n) + 1] if n in sys.argv else None  # noqa: E731
run = Runner(res["model"], arg("--data"), int(arg("--port")) if arg("--port") else None)
conv = run.conv(res["conv"])
res["stability"] = metrics.stability(conv)
res["outline"] = metrics.outline_metrics(conv, json.loads((d / "outline.json").read_text(encoding="utf-8")) if (d / "outline.json").exists() else conv.get("outline"))
if conv.get("deck_id") and res["scenario"] != "S4":
    res["quality"] = metrics.quality(conv, json.loads((d / "deck.json").read_text(encoding="utf-8")))
(d / "messages.json").write_text(json.dumps(conv["messages"], ensure_ascii=False, indent=1), encoding="utf-8")
(d / "result.json").write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
print(json.dumps({"outline": res["outline"], "stability": res["stability"], "quality": {k: res.get("quality", {}).get(k) for k in ("source_pages", "untraced_sources")}}, ensure_ascii=False))
