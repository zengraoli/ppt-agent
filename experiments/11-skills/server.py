"""Test backend for P0.2-P0.4: the product app with skills patched in at runtime (no product file is changed).
    python experiments/11-skills/server.py [PORT]
Mounts are read from out/mounts.json ({conv_id: skill_id}); the driver writes it before the first message."""
import json
import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
OUT = HERE / "out"
os.environ["DATA_DIR"] = str(OUT / "data")
sys.path.insert(0, str(ROOT / "backend"))
sys.path.insert(0, str(HERE))
os.chdir(ROOT / "backend")

import skillmount as sm  # noqa: E402
from app.agent import loop  # noqa: E402
from app.services import free_design  # noqa: E402

ACTIVE = {"notes": "", "sparse": False}
LOG = OUT / "mount_log.jsonl"


def mounts() -> dict:
    p = OUT / "mounts.json"
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}


_orig_build = loop.build_input


def build_input(db, conv, first_seq, images):
    items = _orig_build(db, conv, first_seq, images)
    sid = mounts().get(conv.id)
    ACTIVE["notes"], ACTIVE["sparse"] = "", False
    if sid:
        snap = sm.snapshot(sid)
        items[0] = {**items[0], "content": items[0]["content"] + f"\n\n技能：{snap['name']}（v{snap['version']}）"}
        items.insert(1, {"role": "developer", "content": sm.message(snap)})
        ACTIVE["notes"] = os.environ.get("NO_NOTES") and "" or sm.design_notes(snap)
        ACTIVE["sparse"] = snap["config"].get("density") == "sparse"
    with LOG.open("a", encoding="utf-8") as f:
        f.write(json.dumps({"conv": conv.id, "skill": sid, "items": len(items), "notes": bool(ACTIVE["notes"]), "sparse": ACTIVE["sparse"]}, ensure_ascii=False) + "\n")
    return items


loop.build_input = build_input
_orig_style, _orig_design = free_design.call_style_model, free_design.call_design_model


def call_style_model(payload):
    if not ACTIVE["notes"]:
        return _orig_style(payload)
    from app.agent import prompts
    keep = prompts.STYLE_PROMPT
    prompts.STYLE_PROMPT = keep + "\n" + sm.SKILL_NOTES_RULE
    try:
        return _orig_style({**payload, "skill_notes": ACTIVE["notes"]})
    finally:
        prompts.STYLE_PROMPT = keep


def call_design_model(prompt, text):
    if not ACTIVE["notes"]:
        return _orig_design(prompt, text)
    obj, end = json.JSONDecoder().raw_decode(text)
    obj["skill_notes"] = ACTIVE["notes"]
    return _orig_design(prompt + "\n" + sm.SKILL_NOTES_RULE, json.dumps(obj, ensure_ascii=False) + text[end:])


free_design.call_style_model = call_style_model

from app.agent import tools_deck  # noqa: E402

_orig_thin = tools_deck.thin_note


def thin_note(slides):
    """6.6: a mounted skill with density: sparse turns off the "too little content" reminder."""
    return None if ACTIVE["sparse"] else _orig_thin(slides)


tools_deck.thin_note = thin_note
free_design.call_design_model = call_design_model

if __name__ == "__main__":
    import uvicorn
    from app.main import app
    uvicorn.run(app, host="127.0.0.1", port=int(sys.argv[1]) if len(sys.argv) > 1 else 8021, log_level="warning")
