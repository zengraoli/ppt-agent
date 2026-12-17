"""Running and saving the template check (v0.3.2 task doc 5.4). The check itself is layout/tplcheck.py."""
import json
import time
from typing import Callable

from ..config import get_settings
from .templates import PLAIN_ID, load_template, template_dir


def is_builtin(tid: str) -> bool:
    d = template_dir(tid)
    return tid == PLAIN_ID or d is None or not d.resolve().is_relative_to(get_settings().data_path.resolve())


def rules_only(t: dict) -> dict:
    """Rule check only (built-in templates are read-only): no candidates, no model, nothing written."""
    from ..layout import tplcheck
    pages = {}
    for kind in tplcheck.KINDS:
        probs = tplcheck.rule_check(t, kind)
        pages[kind] = {"status": "problem" if probs else "ok", "problems": tplcheck._texts(probs)}
    return {"version": tplcheck.CHECK_VERSION, "checked_at": time.strftime("%Y-%m-%dT%H:%M:%S"), "model_calls": 0, "pages": pages,
            "rules_only": True}


def run_check(tid: str, use_model: bool = True, progress: Callable[[str], None] = lambda kind: None) -> dict:
    """Check a template in data/templates and write text_area + check into its template.json; built-in ones: rules only.
    Never raises for a broken check: the error is recorded in check["error"]."""
    from ..layout import tplcheck
    if tid == PLAIN_ID:
        return {"version": tplcheck.CHECK_VERSION, "pages": {k: {"status": "ok", "problems": []} for k in tplcheck.KINDS}, "rules_only": True}
    t = load_template(tid)
    if is_builtin(tid):
        return rules_only(t)
    f = template_dir(tid) / "template.json"
    raw = json.loads(f.read_text(encoding="utf-8"))
    try:
        checked, check = tplcheck.check_template(t, chooser=tplcheck.model_chooser if use_model else None, progress=progress)
        raw["backgrounds"] = checked["backgrounds"]
    except Exception as e:  # noqa: BLE001
        check = {"version": tplcheck.CHECK_VERSION, "checked_at": time.strftime("%Y-%m-%dT%H:%M:%S"), "pages": {},
                 "error": f"体检出错：{type(e).__name__}: {e}"[:300]}
    raw["check"] = check
    f.write_text(json.dumps(raw, ensure_ascii=False, indent=2), encoding="utf-8")
    return check
