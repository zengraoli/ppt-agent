"""How many input tokens the skill message adds to each request (two tiny calls per skill, difference of input_tokens)."""
import json
import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
os.environ.setdefault("DATA_DIR", str(HERE / "out" / "data"))
sys.path.insert(0, str(HERE.parents[1] / "backend"))
sys.path.insert(0, str(HERE))
import skillmount as sm  # noqa: E402
from app.services.openai_client import get_client, text_model  # noqa: E402


def n(inp):
    r = get_client().responses.create(model=text_model(), input=inp, store=False, reasoning={"effort": "low"}, max_output_tokens=16)
    return r.usage.input_tokens


base = n([{"role": "user", "content": "只回复：好"}])
out = {}
for sid in ("academic-talk", "consulting-report", "adversarial"):
    snap = sm.snapshot(sid)
    msg = sm.message(snap)
    out[sid] = {"chars": len(msg), "markdown_chars": len(snap["markdown"]),
                "extra_tokens": n([{"role": "developer", "content": msg}, {"role": "user", "content": "只回复：好"}]) - base,
                "notes_chars": len(sm.design_notes(snap))}
print(json.dumps(out, ensure_ascii=False, indent=1))
(HERE / "out" / "tokens-p06.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
