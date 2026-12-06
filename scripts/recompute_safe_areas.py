"""Recompute safe_area for every template background with the current detector (backend/app/services/template_gen.py).
usage: python scripts/recompute_safe_areas.py [template_dir ...]   (default: assets/templates/* and data/templates/*)"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
from app.services.template_gen import safe_area  # noqa: E402

dirs = [Path(a) for a in sys.argv[1:]] or sorted((ROOT / "assets/templates").glob("*")) + sorted((ROOT / "data/templates").glob("*"))
for d in dirs:
    f = d / "template.json"
    if not f.exists():
        continue
    t = json.loads(f.read_text(encoding="utf-8"))
    for k, bg in t["backgrounds"].items():
        bg["safe_area"] = safe_area((d / bg["src"]).read_bytes())
    f.write_text(json.dumps(t, ensure_ascii=False, indent=2), encoding="utf-8")
    print(d.name, {k: round(v["safe_area"]["w"] * v["safe_area"]["h"], 3) for k, v in t["backgrounds"].items()})
