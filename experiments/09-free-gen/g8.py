"""v0.3.1 Phase 3 real calls (task doc 12: G1, G2, G8). Data goes to out/data (DATA_DIR); data/ is not touched. Text model only.

    python g8.py style "主题" [STYLE_BRIEF]          # G1 / G8(3): one real style call, prints palette, light / dark, time, tokens
    python g8.py design                              # G2: one content page and the cover, real design calls
    python g8.py gen TAG light|dark low|medium       # G8: write_slides on sample_contents() in HTML mode -> out/TAG.json + conversation id
    python g8.py check TAG                           # export PPTX, editability check, half-empty cards, numbers -> out/TAG-check.json
Screenshots: start a backend with DATA_DIR=out/data and run ../08-richtext/baseline.py shots TAG PORT CONV, then overview.
"""
import json
import os
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
OUT = HERE / "out"
ROOT = HERE.parents[1]
os.environ["DATA_DIR"] = str(OUT / "data")
sys.path.insert(0, str(ROOT / "backend"))
sys.path.insert(0, str(ROOT / "scripts"))

OUTLINE = {"title": "如果 RSA 被 AI 攻破以后有什么影响", "audience": "企业 IT 和安全负责人", "goal": "理解风险并启动迁移",
           "storyline": "前提与边界 → 直接影响 → 行业冲击 → 应对路线", "template_id": "plain", "gen_mode": "html", "image_mode": "none",
           "page_count": 16, "sections": []}
BRIEF = {"light": "", "dark": "深色底，冷静的安全报告气质"}


def effort(e: str) -> None:
    os.environ["OPENAI_REASONING_EFFORT_DESIGN"] = e
    from app.config import get_settings
    get_settings.cache_clear()


def cmd_style(topic: str, brief: str = ""):
    from app.layout.color import luminance
    from app.services import free_design as fd
    o = {**OUTLINE, "title": topic, "audience": "", "goal": "", "storyline": "", "style_brief": brief}
    style, info = fd.call_style(o, conv_id="g8-style")
    print(json.dumps({"topic": topic, "brief_in": brief, "style": style, "dark": luminance(style["palette"]["bg"]) < 0.18, **info}, ensure_ascii=False))


def sample_setup(db):
    import io
    from PIL import Image, ImageDraw
    from app.layout.samples import sample_contents
    from app.services.assets import save_asset
    im = Image.new("RGB", (1600, 900), "#DDE3EA")
    d = ImageDraw.Draw(im)
    for i in range(0, 1600, 80):
        d.line([(i, 0), (i - 500, 900)], fill="#C9D2DC", width=24)
    d.rectangle([560, 300, 1040, 600], outline="#8A97A8", width=10)
    buf = io.BytesIO()
    im.save(buf, "PNG")
    a = save_asset(db, buf.getvalue(), "upload", source={"name": "sample.png"})
    out = [dict(c, image={"asset_id": a.id}) if "image" in c else c for c in sample_contents("sample")]
    for c in out:  # the sample table's 2nd header is 10 characters; write_slides validates (limit 8), so shorten it here only
        if c["layout"] == "table":
            c["table"]["columns"] = ["依赖环节" if h == "依赖 RSA 的环节" else h for h in c["table"]["columns"]]
    return out


def cmd_design():
    from app.db import SessionLocal, init_db
    from app.layout.engine import free_frame, section_indices
    from app.services import free_design as fd
    from app.services.templates import deck_template
    init_db()
    db = SessionLocal()
    contents = sample_setup(db)
    style, _ = fd.call_style({**OUTLINE, "style_brief": ""}, conv_id="g2")
    deck = {"gen_mode": "html", "template_id": "plain", "theme": fd.theme_of(style), "style": {"brief": style["brief"], "card": style["card"]}}
    tpl = deck_template(deck)
    sec = section_indices(contents)
    out = {}
    for lay in ("cards", "cover"):
        i = next(k for k, c in enumerate(contents) if c["layout"] == lay)
        fr = free_frame(contents[i], tpl, deck["theme"], {}, sec[i], i + 1)
        r = fd.design_page(fd.Job(i, contents[i], fr, [], {}, sec[i]), style["brief"], conv_id="g2")
        out[lay] = {"use": r["use"], "attempts": [{k: a.get(k) for k in ("seconds", "input_tokens", "output_tokens", "hard", "soft", "stats")}
                                                  for a in r["attempts"]], "elements": len(r["elements"] or [])}
    print(json.dumps(out, ensure_ascii=False, indent=1))


def cmd_gen(tag: str, tone: str, eff: str):
    effort(eff)
    from app.agent import tools_deck
    from app.agent.tools import ToolContext
    from app.db import SessionLocal, init_db
    from app.models import Conversation
    init_db()
    db = SessionLocal()
    contents = sample_setup(db)
    conv = Conversation(title=f"G8 {tag}", stage="generating", gen_mode="html",
                        outline_json=json.dumps({**OUTLINE, "style_brief": BRIEF[tone]}, ensure_ascii=False))
    db.add(conv)
    db.commit()
    events = []
    t0 = time.time()
    ctx = ToolContext(db=db, conv=conv, emit=lambda e, d: events.append((round(time.time() - t0, 1), e, d)), cancelled=lambda: False)
    out = tools_deck.write_slides(ctx, {"slides": contents})
    secs = round(time.time() - t0, 1)
    calls = [json.loads(x) for x in (OUT / "data" / "design_calls.jsonl").read_text(encoding="utf-8").splitlines()]
    calls = [c for c in calls if c.get("conv") == conv.id]
    res = {"tag": tag, "tone": tone, "effort": eff, "conv": conv.id, "deck": out.get("deck_id"), "seconds": secs, "result": out,
           "progress": [(t, d.get("label")) for t, e, d in events if e == "tool_progress"],
           "calls": calls}
    (OUT / f"{tag}.json").write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
    designable = sum(1 for s in out["slides"] if s["layout"] != "big_image")
    print(f"{tag}: {secs}s, free {out['free_pages']}/{designable}, fallback {out['fallback']}, style {out['style']!r}, conv {conv.id}")


def empty_cards(slide: dict) -> list[dict]:
    """Cards (filled rect >= 120 x 60) whose contents (text measured by its real height) leave >= 40 % of the card empty."""
    from app.layout.measure import text_height
    out = []
    els = [e for e in slide["elements"] if e.get("role") == "free"]
    for c in els:
        if not (c["type"] == "shape" and c["shape"]["kind"] == "rect" and c["shape"].get("fill") and c["w"] >= 120 and c["h"] >= 60):
            continue
        inside = [e for e in els if e is not c and e["type"] != "shape" and e["x"] >= c["x"] - 2 and e["y"] >= c["y"] - 2
                  and e["x"] + e["w"] <= c["x"] + c["w"] + 2 and e["y"] + e["h"] <= c["y"] + c["h"] + 2]
        if not any(e["type"] == "text" for e in inside):
            continue
        bottom = c["y"]
        for e in inside:
            if e["type"] == "text":
                need = text_height(e["text"], e["w"])[0]
                v = e["text"].get("valign", "top")
                top = e["y"] + (e["h"] - need) / 2 if v == "middle" else (e["y"] + e["h"] - need if v == "bottom" else e["y"])
                bottom = max(bottom, top + need)
            else:
                bottom = max(bottom, e["y"] + e["h"])
        empty = (c["y"] + c["h"] - bottom) / c["h"]
        if empty >= 0.4:
            out.append({"card": [c["x"], c["y"], c["w"], c["h"]], "empty": round(empty, 2)})
    return out


def cmd_check(tag: str):
    from check_pptx_editable import problems
    from app.db import SessionLocal, init_db
    from app.services import deck_ops
    from app.services.assets import resolve_src
    from app.services.pptx_export import export_deck
    init_db()
    db = SessionLocal()
    run = json.loads((OUT / f"{tag}.json").read_text(encoding="utf-8"))
    deck = deck_ops.current(db, run["deck"])[2]
    pptx = OUT / f"{tag}.pptx"
    export_deck(deck, pptx, resolve_src)
    probs = problems(deck, pptx)
    pages = []
    for i, s in enumerate(deck["slides"], 1):
        pages.append({"page": i, "layout": s["layout"], "free": bool(s.get("free")), "empty_cards": empty_cards(s) if s.get("free") else []})
    calls = [c for c in run["calls"] if c["call"] == "design"]
    res = {"tag": tag, "seconds": run["seconds"], "free_pages": run["result"]["free_pages"],
           "designable": sum(1 for s in deck["slides"] if s["layout"] != "big_image"), "fallback": run["result"]["fallback"],
           "style": run["result"]["style"], "palette": deck["theme"]["palette"], "fonts": deck["theme"]["fonts"],
           "design_calls": len(calls), "retries": sum(1 for c in calls if c["attempt"] == 2),
           "input_tokens": sum(c.get("input_tokens") or 0 for c in run["calls"]), "output_tokens": sum(c.get("output_tokens") or 0 for c in run["calls"]),
           "page_seconds": [c["seconds"] for c in calls if c.get("seconds")],
           "pages_with_empty_cards": [p["page"] for p in pages if p["empty_cards"]], "editable_problems": probs, "pages": pages,
           "first_attempt_hard": sum(1 for c in calls if c["attempt"] == 1 and c.get("hard")), "first_attempts": sum(1 for c in calls if c["attempt"] == 1)}
    (OUT / f"{tag}-check.json").write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps({k: v for k, v in res.items() if k != "pages"}, ensure_ascii=False))


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    cmd, args = sys.argv[1], sys.argv[2:]
    {"style": cmd_style, "design": cmd_design, "gen": cmd_gen, "check": cmd_check}[cmd](*args)
