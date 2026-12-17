"""v0.3.2 Phase 1: template check (rule check, candidates, model choice, text_area in the engine, import / endpoint)."""
import hashlib
import json
from pathlib import Path

import pytest
from PIL import Image, ImageDraw

from app.services.fonts import manifest

pytestmark = pytest.mark.skipif(not manifest(), reason="fonts not downloaded")
FIX = Path(__file__).parent / "fixtures"


def _palette():
    return {"bg": "#F5F6F8", "primary": "#2F5BEA", "secondary": "#6B7A99", "accent": "#C46A12", "text": "#1F2430", "text_muted": "#5B6475"}


def bg_icon(path):
    im = Image.new("RGB", (1920, 1080), "#F5F6F8")
    d = ImageDraw.Draw(im)
    cx, cy, r = 960, 540, 130
    d.ellipse([cx - r, cy - r, cx + r, cy + r], outline="#3D5170", width=10)
    d.polygon([(cx - 70, cy + 6), (cx + 78, cy - 58), (cx + 13, cy + 72)], fill="#3D5170")
    im.save(path)


def bg_split(path):
    """left 45% light with stripes, right dark with white dots: like the user's toc page."""
    im = Image.new("RGB", (1920, 1080), "#F3F0E8")
    d = ImageDraw.Draw(im)
    d.rectangle([864, 0, 1920, 1080], fill="#22304A")
    for i in range(6):
        x = int(1920 * (0.05 + i * 0.013))
        d.rectangle([x, 86, x + 8, 994], fill="#B9B2A3")
    for i in range(4):
        cy = int(1080 * (0.2 + i * 0.2))
        d.ellipse([979 - 54, cy - 54, 979 + 54, cy + 54], fill="#FFFFFF")
    im.save(path)


def bg_plain_light(path):
    Image.new("RGB", (1920, 1080), "#F7F7F7").save(path)


def make_tpl(tid, makers: dict, is_dark=False, safe=None):
    """A template in <DATA_DIR>/templates/<tid> whose backgrounds are pictures made by makers[kind] (None: plain colour)."""
    from app.config import get_settings
    from app.services.template_gen import safe_area
    d = get_settings().data_path / "templates" / tid
    d.mkdir(parents=True, exist_ok=True)
    bgs = {}
    for kind in ("cover", "toc", "section", "content"):
        mk = makers.get(kind)
        if mk is None:
            bgs[kind] = {"src": None, "color": "#F5F6F8", "is_dark": False, "safe_area": {"x": 0.08, "y": 0.08, "w": 0.84, "h": 0.84}}
            continue
        mk(d / f"{kind}.jpg")
        bgs[kind] = {"src": f"{kind}.jpg", "color": "#F5F6F8", "is_dark": is_dark,
                     "safe_area": safe or safe_area((d / f"{kind}.jpg").read_bytes())}
    t = {"version": 2, "id": tid, "name": tid, "source": "imported", "style_brief": "", "palette": _palette(),
         "fonts": {"title": "Noto Sans SC", "body": "Noto Sans SC"}, "backgrounds": bgs}
    (d / "template.json").write_text(json.dumps(t, ensure_ascii=False), encoding="utf-8")
    from app.services.templates import load_template
    return load_template(tid)


# --------------------------------------------------------------------------------------------- T1 rule check
def test_rule_check_reports_three_kinds():
    from app.layout import tplcheck
    icon = make_tpl("icon", {"cover": bg_icon, "toc": bg_icon, "section": bg_icon})
    issues = {p["issue"] for p in tplcheck.rule_check(icon, "cover")}
    assert "busy" in issues  # the centred title sits on the icon
    split = make_tpl("split", {"cover": bg_split, "toc": bg_split, "section": bg_split})
    probs = tplcheck.rule_check(split, "toc")
    assert {"split", "contrast"} <= {p["issue"] for p in probs}
    assert all(p["text"].startswith("目录的") for p in probs)
    # contrast alone: white text on a light, clean picture (the colour was worked out for another area)
    light = make_tpl("light", {"cover": bg_plain_light})
    slide = tplcheck.sample_slide(light, "cover")
    assert tplcheck.rule_check(light, "cover", slide) == []
    for e in slide["elements"]:
        if e["type"] == "text":
            e["text"]["color"] = "#FFFFFF"
    assert {p["issue"] for p in tplcheck.rule_check(light, "cover", slide)} == {"contrast"}


def test_plain_colour_and_builtin_templates_not_reported():
    from app.layout import tplcheck
    from app.services.templates import load_template
    plain = make_tpl("plaincol", {})
    assert all(tplcheck.rule_check(plain, k) == [] for k in tplcheck.KINDS)
    for tid in ("plain", "deep-blue-tech", "mist-paper", "morandi-watercolor"):
        t = load_template(tid)
        assert [p for k in tplcheck.KINDS for p in tplcheck.rule_check(t, k)] == [], tid


def test_large_text_needs_three_to_one():
    from app.layout import tplcheck
    t = make_tpl("lt", {"cover": bg_plain_light})
    slide = tplcheck.sample_slide(t, "cover")
    title = next(e for e in slide["elements"] if e.get("role") == "title")
    sub = next(e for e in slide["elements"] if e.get("role") == "subtitle")
    title["text"]["color"] = sub["text"]["color"] = "#8A8A8A"  # about 3.3:1 on #F7F7F7
    assert title["text"]["size"] >= 24
    sub["text"]["size"] = 20
    issues = {(p["role"], p["issue"]) for p in tplcheck.rule_check(t, "cover", slide)}
    assert ("title", "contrast") not in issues and ("subtitle", "contrast") in issues


# --------------------------------------------------------------------------------------------- T2 candidates and choice
def test_candidates_size_and_dedupe():
    from app.layout import tplcheck
    t = make_tpl("cand", {"cover": bg_icon, "toc": bg_icon})
    im = tplcheck.bg_image(t, "cover")
    for kind in ("cover", "toc"):
        cands = tplcheck.candidate_areas(im, kind)
        mw, mh = tplcheck.MIN_SIZE[kind]
        assert cands and all(c["w"] >= mw - 0.01 and c["h"] >= mh - 0.01 for c in cands)
        rects = [(c["x"], c["y"], c["w"], c["h"]) for c in cands]
        assert all(tplcheck._overlap(a, b) <= tplcheck.MAX_OVERLAP for i, a in enumerate(rects) for b in rects[i + 1:])
        assert [c["w"] * c["h"] for c in cands] == sorted((c["w"] * c["h"] for c in cands), reverse=True)


def test_check_writes_text_area_and_only_shows_fitting_candidates():
    from app.layout import tplcheck
    t = make_tpl("pick", {"cover": bg_icon, "toc": bg_icon, "section": bg_icon})
    shown = []

    def chooser(pic, cands, kind):
        shown.append((kind, cands))
        assert pic[:3] == b"\xff\xd8\xff" and len(cands) <= 5
        return {"choice": "A", "align": "left"}
    out, check = tplcheck.check_template(t, chooser=chooser)
    assert check["model_calls"] == len(shown) >= 1
    for kind, cands in shown:
        for c in cands:  # every candidate shown to the model passes the rule check with the sample text
            assert tplcheck.fits(tplcheck.with_area(t, kind, c), kind, tplcheck.bg_image(t, kind))
        p = check["pages"][kind]
        assert p["status"] == "fixed" and p["text_area"]["align"] == "left"
        assert out["backgrounds"][kind]["text_area"] == p["text_area"]
        assert tplcheck.rule_check(out, kind) == []
    assert check["pages"]["end"]["status"] in ("ok", "fixed")


def test_at_most_two_fallbacks_then_problem(monkeypatch):
    from app.layout import tplcheck
    t = make_tpl("fb", {"cover": bg_icon})
    real = tplcheck.fits
    state = {"chosen": False, "after": 0}

    def fits(tpl, kind, im):
        if kind != "cover":
            return real(tpl, kind, im)
        if state["chosen"]:
            state["after"] += 1
            return False
        return real(tpl, kind, im)

    def chooser(pic, cands, kind):
        state["chosen"] = kind == "cover"
        return {"choice": "A", "align": "center"}
    monkeypatch.setattr(tplcheck, "fits", fits)
    out, check = tplcheck.check_template(t, chooser=chooser)
    assert check["pages"]["cover"]["status"] == "problem" and check["pages"]["cover"]["problems"]
    assert state["after"] == 1 + tplcheck.MAX_FALLBACKS
    assert "text_area" not in out["backgrounds"]["cover"]


def test_without_model_and_when_the_model_fails():
    from app.layout import tplcheck
    t = make_tpl("nomodel", {"cover": bg_icon})
    _, check = tplcheck.check_template(t, chooser=None)
    assert check["pages"]["cover"]["status"] == "fixed" and check["model_calls"] == 0 and "没用模型" in check["notes"][0]

    def broken(*a):
        raise RuntimeError("no key")
    _, check = tplcheck.check_template(t, chooser=broken)
    assert check["pages"]["cover"]["status"] == "fixed" and "模型调用失败" in check["notes"][0]


def test_borrowed_background_gets_its_own_entry():
    """toc borrows the content background here: its text_area must not move the content pages."""
    from app.layout import tplcheck
    t = make_tpl("borrow", {"cover": bg_plain_light, "content": bg_split})
    t["backgrounds"].pop("toc")
    out, check = tplcheck.check_template(t, chooser=None)
    assert check["pages"]["toc"]["status"] == "fixed"
    assert "text_area" in out["backgrounds"]["toc"] and "text_area" not in out["backgrounds"]["content"]
    assert out["backgrounds"]["toc"]["src"] == "content.jpg"


# --------------------------------------------------------------------------------------------- T3 engine
def test_engine_uses_text_area():
    from app.layout import engine, tplcheck
    from app.layout.color import contrast
    t = make_tpl("eng", {"cover": bg_split, "toc": bg_split, "section": bg_split})
    area = {"x": 0.594, "y": 0.028, "w": 0.391, "h": 0.944, "align": "left"}
    for kind in ("cover", "toc", "section", "end"):
        tt = tplcheck.with_area(t, kind, area)
        slide = tplcheck.sample_slide(tt, kind)
        r = engine.area_for(tt["backgrounds"][kind])
        texts = [e for e in slide["elements"] if e["type"] == "text"]
        assert texts and all(e["x"] >= r.x - 1 and e["x"] + e["w"] <= r.right + 1 and e["y"] >= r.y - 1 and e["y"] + e["h"] <= r.bottom + 1
                             for e in texts), kind
        bgc = engine.background_color(tt, kind)
        assert all(contrast(e["text"]["color"], bgc) >= 3.0 for e in texts)  # colours follow the dark text area
        if kind != "toc":
            assert all(e["text"]["align"] == "left" for e in texts)
    toc = tplcheck.sample_slide(tplcheck.with_area(t, "toc", area), "toc", tplcheck.TOC_FULL)
    nums = [e for e in toc["elements"] if e.get("role") == "number"]
    assert len(nums) == 8 and len({e["x"] for e in nums}) == 1  # narrow area: one column


def canon(sl):
    sl = json.loads(json.dumps(sl))
    sl.pop("id", None)
    for e in sl["elements"]:
        e.pop("id", None)
    return hashlib.sha256(json.dumps(sl, ensure_ascii=False, sort_keys=True).encode()).hexdigest()


def test_without_text_area_layout_unchanged_since_v031():
    """16 sample pages x 4 templates, hashed at 9e4a0d3 (ids removed)."""
    from app.layout.engine import layout_slide, theme_for
    from app.layout.samples import SAMPLES
    from app.services.templates import load_template
    base = json.loads((FIX / "layout_9e4a0d3.json").read_text(encoding="utf-8"))
    base.pop("_changes")  # deliberate changes since 9e4a0d3, each with its reason (v0.3.2 F2: plain statement)
    for tid, want in base.items():
        t = load_template(tid)
        th = theme_for(t)
        got = {k: canon(layout_slide(c, t, th, {}, page_index=i + 1)) for i, (k, c) in enumerate(SAMPLES.items())}
        assert got == want, tid


# --------------------------------------------------------------------------------------------- T4 import, endpoint, script
def _make_pptx(tmp_path):
    import sys
    sys.path.insert(0, str(Path(__file__).parent))
    from test_template_import import make_template
    return make_template(tmp_path)


def test_import_records_check(client, tmp_path, monkeypatch):
    from app import db
    from app.config import get_settings
    from app.services import pptx_render
    from app.services.template_build import IMPORT_VERSION, import_pptx
    assert IMPORT_VERSION == 4
    monkeypatch.setattr(pptx_render, "com_available", lambda: False)
    f = _make_pptx(tmp_path)
    s = db.SessionLocal()
    steps = []
    res = import_pptx(s, f, f.name, use_model=False, progress=lambda k, l, st: steps.append((k, st)))
    s.close()
    tj = json.loads((get_settings().data_path / "templates" / res["template"]["id"] / "template.json").read_text(encoding="utf-8"))
    assert set(tj["check"]["pages"]) == {"cover", "toc", "section", "end"} and tj["check"]["model_calls"] == 0
    assert ("check", "done") in steps and res["template"]["check"] == tj["check"]


def test_import_survives_a_broken_check(client, tmp_path, monkeypatch):
    from app import db
    from app.config import get_settings
    from app.layout import tplcheck
    from app.services import pptx_render
    from app.services.template_build import import_pptx
    monkeypatch.setattr(pptx_render, "com_available", lambda: False)

    def boom(*a, **k):
        raise ValueError("bad picture")
    monkeypatch.setattr(tplcheck, "check_template", boom)
    f = _make_pptx(tmp_path)
    s = db.SessionLocal()
    res = import_pptx(s, f, f.name, use_model=False)
    s.close()
    tj = json.loads((get_settings().data_path / "templates" / res["template"]["id"] / "template.json").read_text(encoding="utf-8"))
    assert "体检出错" in tj["check"]["error"] and tj["backgrounds"]["cover"]["src"] == "cover.jpg"


def test_check_endpoint(client, monkeypatch):
    from app.config import get_settings
    from app.layout import tplcheck
    monkeypatch.setattr(tplcheck, "model_chooser", lambda pic, cands, kind: {"choice": "A", "align": "center"})
    make_tpl("ep", {"cover": bg_icon, "toc": bg_icon, "section": bg_icon})
    r = client.post("/api/templates/ep/check")
    assert r.status_code == 200 and r.json()["pages"]["cover"]["status"] == "fixed" and r.json()["model_calls"] >= 1
    tj = json.loads((get_settings().data_path / "templates" / "ep" / "template.json").read_text(encoding="utf-8"))
    assert tj["check"] == r.json() and "text_area" in tj["backgrounds"]["cover"]
    assert client.get("/api/templates/ep").json()["check"]["pages"]["cover"]["status"] == "fixed"
    assert client.post("/api/templates/ep/check").json()["pages"]["cover"]["status"] == "fixed"  # re-check from scratch
    builtin = get_settings().builtin_templates_path / "mist-paper" / "template.json"
    before = builtin.read_bytes()
    r = client.post("/api/templates/mist-paper/check")
    assert r.status_code == 200 and r.json()["rules_only"] and all(p["status"] == "ok" for p in r.json()["pages"].values())
    assert builtin.read_bytes() == before
    assert client.post("/api/templates/nope/check").status_code == 404


def test_batch_script(tmp_path):
    import os
    import subprocess
    import sys
    from app.config import get_settings
    make_tpl("batch", {"cover": bg_icon})
    d = get_settings().data_path / "templates" / "batch"
    root = Path(__file__).resolve().parents[2]
    env = {**os.environ, "DATA_DIR": str(get_settings().data_path), "PYTHONIOENCODING": "utf-8"}
    r = subprocess.run([sys.executable, str(root / "scripts" / "check_templates.py"), str(d), "--no-model"], capture_output=True,
                       text=True, encoding="utf-8", env=env, timeout=120)
    assert r.returncode == 0, r.stderr
    line = json.loads(r.stdout.strip().splitlines()[-1])
    assert line["pages"]["cover"] == "fixed" and line["model_calls"] == 0
    assert "check" in json.loads((d / "template.json").read_text(encoding="utf-8"))


def test_plain_title_bar_not_on_statement_pages():
    """v0.3.2 F2: the bar left of the content title belongs to the title; statement pages have no top title."""
    from app.layout.engine import layout_slide, theme_for
    from app.layout.samples import SAMPLES
    from app.services.templates import PLAIN
    th = theme_for(PLAIN)

    def bars(lay):
        return [e for e in layout_slide(SAMPLES[lay], PLAIN, th, {})["elements"] if e.get("role") == "decor"]
    assert bars("statement") == []
    for lay in ("bullets", "cards", "table", "big_image", "flow"):
        b = bars(lay)
        assert len(b) == 1 and (b[0]["x"], b[0]["w"], b[0]["h"]) == (52, 6, 36) and "with_title" not in b[0], lay
    # the only change against 9e4a0d3: without the mark the statement page is what it was
    old = json.loads(json.dumps(PLAIN))
    old["decor"]["content"][0].pop("with_title")
    i = list(SAMPLES).index("statement")
    chg = json.loads((FIX / "layout_9e4a0d3.json").read_text(encoding="utf-8"))["_changes"]["plain/statement"]
    assert canon(layout_slide(SAMPLES["statement"], old, th, {}, page_index=i + 1)) == chg["before"]
    assert canon(layout_slide(SAMPLES["statement"], PLAIN, th, {}, page_index=i + 1)) == chg["after"]
