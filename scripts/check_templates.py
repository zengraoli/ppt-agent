"""Template check for many templates at once (v0.3.2 task doc 5.4).
usage: python scripts/check_templates.py [template_dir ...] [--no-model]
  default: every template in <DATA_DIR>/templates (written back) ; built-in templates (assets/templates/*) are only
  reported (rule check), never written. A directory outside DATA_DIR/templates and assets/templates is checked by
  pointing DATA_DIR at its grandparent."""
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
args = [a for a in sys.argv[1:] if not a.startswith("--")]
dirs = [Path(a).resolve() for a in args]
builtin = (ROOT / "assets" / "templates").resolve()
if dirs and "DATA_DIR" not in os.environ:
    other = [d for d in dirs if not d.is_relative_to(builtin)]
    if other:
        os.environ["DATA_DIR"] = str(other[0].parent.parent)
sys.path.insert(0, str(ROOT / "backend"))
from app.config import get_settings  # noqa: E402
from app.services.template_check import run_check  # noqa: E402

if not dirs:
    dirs = sorted(p for p in (get_settings().data_path / "templates").glob("*") if (p / "template.json").exists())
for d in dirs:
    if not (d / "template.json").exists():
        print(d, "没有 template.json，跳过")
        continue
    check = run_check(d.name, use_model="--no-model" not in sys.argv)
    pages = {k: p["status"] for k, p in check.get("pages", {}).items()}
    probs = [x for p in check.get("pages", {}).values() for x in p.get("problems", [])]
    print(json.dumps({"id": d.name, "rules_only": check.get("rules_only", False), "pages": pages, "model_calls": check.get("model_calls"),
                      "seconds": check.get("seconds"), "problems": probs, "error": check.get("error")}, ensure_ascii=False))
