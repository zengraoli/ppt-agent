"""Model inputs of fixed scenarios, hashed, to prove that without a skill they stay byte-identical to 9e4a0d3 (v0.3.2
rule 3). The fixture tests/fixtures/inputs_9e4a0d3.json was written by running this module with the code of 9e4a0d3:
    cd backend && python -m tests.goldens write
Everything here is deterministic: fixed ids, fake model clients."""
import hashlib
import json
import os
import sys
import tempfile
from pathlib import Path

FIX = Path(__file__).parent / "fixtures" / "inputs_9e4a0d3.json"
STYLE_RAW = {"brief": "米白底配墨绿", "palette": {"bg": "#F6F0E4", "primary": "#304D3B", "secondary": "#786044", "accent": "#9E482F",
                                                "text": "#25281F", "text_muted": "#646050"},
             "fonts": {"title": "Noto Serif SC", "body": "Noto Sans SC"}, "card": {"fill": "#ECE5D5", "stroke": "", "radius": 10},
             "cover_bg": ""}
OUTLINE = {"title": "大熊猫保护", "audience": "中学生", "goal": "了解保护成果", "storyline": "现状 → 威胁 → 行动", "style_brief": "暖白底",
           "template_id": "plain", "gen_mode": "html", "image_sources": [], "page_count": 3, "sections": []}


def sha(obj) -> str:
    return hashlib.sha256(json.dumps(obj, ensure_ascii=False, sort_keys=True).encode()).hexdigest()


def prompt_hashes() -> dict:
    from app.agent import prompts
    return {k: hashlib.sha256(getattr(prompts, k).encode()).hexdigest() for k in ("SYSTEM", "STYLE_PROMPT", "DESIGN_CONTENT", "DESIGN_FULL")}


def make_conv(db, cid: str, *, deck: bool, html: bool, extra=None):
    from app.models import Conversation
    from app.services.deck_ops import create_deck
    from app.store import add_message
    conv = Conversation(id=cid, title="熊猫", stage="ready" if deck else "intake",
                        outline_json=json.dumps(OUTLINE, ensure_ascii=False) if deck else None,
                        requirements_json=json.dumps({"页数": "12 页"}, ensure_ascii=False), gen_mode="html" if html else "template",
                        template_id=None if html else "deep-blue-tech", image_mode="")
    for k, v in (extra or {}).items():
        setattr(conv, k, v)
    db.add(conv)
    db.commit()
    if deck:
        d = json.loads((Path(__file__).parent / "fixtures" / "deck_v3.json").read_text(encoding="utf-8"))
        d["id"] = f"deck-{cid}"
        if html:
            d.update(gen_mode="html", style={"brief": "暖白底", "card": None, "cover_bg": ""})
        create_deck(db, conv, d)
    add_message(db, conv.id, "user", "text", {"text": "做一份大熊猫保护的 PPT", "files": []})
    add_message(db, conv.id, "assistant", "tool_call", {"call_id": "c1", "name": "web_search", "arguments": "{\"query\": \"大熊猫\"}"})
    add_message(db, conv.id, "tool", "tool_result", {"call_id": "c1", "name": "web_search", "output": "结果" * 50})
    add_message(db, conv.id, "assistant", "text", {"text": "好的"})
    add_message(db, conv.id, "user", "text", {"text": "第 3 页换个说法", "files": []})
    return conv


def build_inputs(db) -> dict:
    from app.agent.context import build_input
    out = {}
    for cid, deck, html in (("g-intake", False, False), ("g-tpl", True, False), ("g-html", True, True)):
        conv = make_conv(db, cid, deck=deck, html=html)
        out[cid] = build_input(db, conv, 1, [])
    return out


class FakeClient:
    def __init__(self, text):
        self.calls, self.text = [], text
        self.responses = self

    def create(self, **kw):
        self.calls.append(kw)
        return type("R", (), {"output_text": self.text, "usage": None})()


def style_kwargs(monkeypatch_set, **call_kw) -> dict:
    from app.services import free_design as fd
    fake = FakeClient(json.dumps(STYLE_RAW, ensure_ascii=False))
    monkeypatch_set(fd, "_client", lambda: fake)
    fd.call_style(OUTLINE, **call_kw)
    return fake.calls[0]


def design_jobs():
    from app.layout.engine import free_frame, section_indices
    from app.layout.samples import sample_contents
    from app.services import free_design as fd
    from app.services.templates import deck_template
    style, _ = fd.call_style(OUTLINE, caller=lambda p: {"raw": STYLE_RAW})
    deck = {"gen_mode": "html", "template_id": "plain", "theme": fd.theme_of(style), "style": {"brief": style["brief"], "card": style["card"]}}
    tpl, theme = deck_template(deck), deck["theme"]
    contents = sample_contents(None)
    sec = section_indices(contents)
    jobs = []
    for lay in ("cover", "cards", "toc"):
        i = next(k for k, c in enumerate(contents) if c["layout"] == lay)
        fr = free_frame(contents[i], tpl, theme, {}, sec[i], i + 1)
        jobs.append(fd.Job(i, contents[i], fr, [], {}, sec[i]))
    return jobs


def design_kwargs(monkeypatch_set, **kw) -> list[dict]:
    from app.services import free_design as fd
    out = []
    for j in design_jobs():
        fake = FakeClient("<div></div>")
        monkeypatch_set(fd, "_client", lambda fake=fake: fake)
        fd.design_page(j, "米白底配墨绿", **kw)
        out.append(fake.calls[0])
    return out


def compute(monkeypatch_set) -> dict:
    from app import db
    db.init_db()
    s = db.SessionLocal()
    inputs = build_inputs(s)
    s.close()
    return {"prompts": prompt_hashes(), "build_input": {k: sha(v) for k, v in inputs.items()},
            "style_call": sha(style_kwargs(monkeypatch_set)),
            "design_calls": [sha({k: v for k, v in c.items()}) for c in design_kwargs(monkeypatch_set)]}


if __name__ == "__main__" and sys.argv[1:] == ["write"]:
    os.environ["DATA_DIR"] = tempfile.mkdtemp()
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    res = compute(setattr)
    FIX.write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps(res, indent=1))
