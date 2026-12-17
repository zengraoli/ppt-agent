"""PPTX template import: check, extract, rule-based classification and assembly. Fixtures are generated here with
python-pptx (never copied from kimi/)."""
import io
import json
from pathlib import Path

import pytest
from PIL import Image
from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE
from pptx.oxml.ns import qn
from pptx.util import Emu, Pt

from app.services.fonts import manifest

pytestmark = pytest.mark.skipif(not manifest(), reason="fonts not downloaded")
PX = 9525  # EMU per canvas px on a 13.333 in wide slide


def px(v):
    return Emu(round(v * PX))


def _img(path: Path, size, color, alpha=False):
    im = Image.new("RGBA" if alpha else "RGB", size, color)
    if alpha:  # transparent background with an opaque blob, like a plant cut-out
        im = Image.new("RGBA", size, (0, 0, 0, 0))
        im.paste(color, (size[0] // 4, size[1] // 4, size[0] * 3 // 4, size[1]))
    im.save(path)
    return path


def make_template(tmp: Path) -> Path:
    from app.services.pptx_export import _set_background
    prs = Presentation()
    prs.slide_width, prs.slide_height = px(1280), px(720)
    blank = prs.slide_layouts[6]
    cover_bg = _img(tmp / "cover.png", (320, 180), "#DDE8C8")
    section_bg = _img(tmp / "section.png", (320, 180), "#E8EEDC")
    plant = _img(tmp / "plant.png", (200, 240), (60, 120, 40, 255), alpha=True)
    photo = _img(tmp / "photo.jpg", (400, 300), "#7A8A99")
    whole = Image.new("RGBA", (300, 400), (0, 0, 0, 0))  # a complete cut-out: transparent on every side
    whole.paste((70, 130, 50, 255), (60, 40, 240, 360))
    whole.save(tmp / "whole.png")

    def text(slide, x, y, w, h, s, size=18, color="333333", font="微软雅黑", bold=False):
        tb = slide.shapes.add_textbox(px(x), px(y), px(w), px(h))
        r = tb.text_frame.paragraphs[0].add_run()
        r.text = s
        r.font.size, r.font.bold = Pt(size), bold
        r.font.color.rgb = RGBColor.from_string(color)
        r._r.get_or_add_rPr().append(r._r.makeelement(qn("a:ea"), {"typeface": font}))
        return tb

    s = prs.slides.add_slide(blank)  # 1 cover
    _set_background(s, cover_bg, None)
    text(s, 300, 260, 680, 90, "POWERPOINT TEMPLATE", 40, "5E7A02", bold=True)
    s = prs.slides.add_slide(blank)  # 2 toc
    _set_background(s, cover_bg, None)
    text(s, 120, 80, 300, 60, "目录 CONTENTS", 28, "5E7A02")
    for i in range(4):
        r = s.shapes.add_shape(MSO_SHAPE.RECTANGLE, px(150 + i * 250), px(260), px(200), px(200))
        r.fill.solid()
        r.fill.fore_color.rgb = RGBColor.from_string("5E7A02")
        r.text_frame.text = f"0{i + 1} 单击添加标题"
    for n in range(2):  # 3, 5: sections (same background image twice)
        s = prs.slides.add_slide(blank)
        _set_background(s, section_bg, None)
        text(s, 300, 260, 680, 120, "单击添加标题", 44, "49600B", font="微软雅黑", bold=True)
        if n == 0:
            for k in range(3):  # content pages 4, 6, 7 after the first section
                c = prs.slides.add_slide(blank)
                _set_background(c, None, "#F7F6F1")
                fr = c.shapes.add_shape(MSO_SHAPE.RECTANGLE, px(12), px(12), px(1256), px(696))
                fr.fill.background()
                fr.line.color.rgb = RGBColor.from_string("8E9B03")
                fr.line.width = Pt(1.5)
                tb = c.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, px(46), px(37), px(460), px(84))
                tb.fill.background()
                tb.line.color.rgb = RGBColor.from_string("8E9B03")
                text(c, 87, 45, 360, 68, "单击添加标题", 28, "49600B", bold=True)
                text(c, 90, 190, 500, 160, "Lorem ipsum dolor sit amet, Vestibulum ante ipsum primis", 14, "263022", font="Calibri")
                c.shapes.add_picture(str(plant), px(1080), px(520), px(180), px(190))
                if k == 1:
                    c.shapes.add_picture(str(photo), px(700), px(160), px(500), px(380))
                if k == 2:
                    c.shapes.add_picture(str(tmp / "whole.png"), px(60), px(500), px(150), px(200))
                if k == 2:  # a group whose child coordinate space is scaled 2x and offset
                    g = c.shapes.add_group_shape()
                    a = g.shapes.add_shape(MSO_SHAPE.RECTANGLE, px(0), px(0), px(200), px(100))
                    b = g.shapes.add_shape(MSO_SHAPE.OVAL, px(200), px(100), px(200), px(100))
                    for shp in (a, b):
                        shp.fill.solid()
                        shp.fill.fore_color.rgb = RGBColor.from_string("B5C18A")
                    x = g._element.find(qn("p:grpSpPr")).find(qn("a:xfrm"))
                    x.find(qn("a:off")).set("x", str(px(600)))
                    x.find(qn("a:off")).set("y", str(px(300)))
                    x.find(qn("a:ext")).set("cx", str(px(200)))
                    x.find(qn("a:ext")).set("cy", str(px(100)))
                    x.find(qn("a:chOff")).set("x", "0")
                    x.find(qn("a:chOff")).set("y", "0")
                    x.find(qn("a:chExt")).set("cx", str(px(400)))
                    x.find(qn("a:chExt")).set("cy", str(px(200)))
    out = tmp / "生成的模板.pptx"
    prs.save(out)
    return out


@pytest.fixture()
def pptx_file(tmp_path):
    return make_template(tmp_path)


def test_check_rejects(tmp_path, pptx_file, monkeypatch):
    from app.services import template_import as ti
    ti.check(pptx_file)
    old = tmp_path / "a.ppt"
    old.write_bytes(b"x")
    with pytest.raises(ti.ImportProblem, match="另存为"):
        ti.check(old)
    bad = tmp_path / "b.pptx"
    bad.write_bytes(b"not a zip")
    with pytest.raises(ti.ImportProblem, match="损坏"):
        ti.check(bad)
    monkeypatch.setattr(ti, "MAX_FILE", 1000)
    with pytest.raises(ti.ImportProblem, match="50 MB"):
        ti.check(pptx_file)
    monkeypatch.setattr(ti, "MAX_FILE", 50 * 1024 * 1024)
    monkeypatch.setattr(ti, "MAX_UNZIPPED", 1000)
    with pytest.raises(ti.ImportProblem, match="300 MB"):
        ti.check(pptx_file)
    monkeypatch.setattr(ti, "MAX_UNZIPPED", 300 * 1024 * 1024)
    monkeypatch.setattr(ti, "MAX_SLIDES", 3)
    with pytest.raises(ti.ImportProblem, match="60 页"):
        ti.check(pptx_file)


def test_extract(pptx_file):
    from app.services.template_import import extract
    s = extract(pptx_file)
    assert len(s["slides"]) == 7
    assert s["slides"][0]["background"]["type"] == "image" and s["slides"][3]["background"] == {"type": "color", "color": "#F7F6F1"}
    assert s["slides"][2]["background"]["image"] == s["slides"][6]["background"]["image"]  # same section picture
    c = s["slides"][3]["shapes"]
    frame = next(x for x in c if x["kind"] == "rect" and x.get("stroke"))
    assert (round(frame["x"]), round(frame["y"]), round(frame["w"]), round(frame["h"])) == (12, 12, 1256, 696)
    assert frame["stroke"] == "#8E9B03" and "recurring" in frame["tags"] and not frame.get("fill")
    box = next(x for x in c if x["kind"] == "roundRect")
    assert round(box["x"]) == 46 and round(box["w"]) == 460 and box["radius"] > 0
    title = next(x for x in c if x.get("text") == "单击添加标题")
    assert "placeholder_text" in title["tags"] and title["font"] == "微软雅黑" and title["text_color"] == "#49600B"
    assert abs(title["font_size"] - 28 / 0.75) < 0.5  # pt -> canvas px
    assert "placeholder_text" in next(x for x in c if (x.get("text") or "").startswith("Lorem"))["tags"]
    plant = next(x for x in c if x["kind"] == "picture")
    assert plant["alpha"] and "edge_art" in plant["tags"] and "photo" not in plant["tags"]
    photo = next(x for x in s["slides"][4]["shapes"] if x["kind"] == "picture" and not x["alpha"])
    assert "photo" in photo["tags"]
    grp = [x for x in s["slides"][5]["shapes"] if x.get("group")]
    rect = next(x for x in grp if x["kind"] == "rect")
    oval = next(x for x in grp if x["kind"] == "ellipse")
    # child space 400x200 mapped onto 200x100 at (600, 300)
    assert (round(rect["x"]), round(rect["y"]), round(rect["w"]), round(rect["h"])) == (600, 300, 100, 50)
    assert (round(oval["x"]), round(oval["y"])) == (700, 350) and rect["fill"] == "#B5C18A"
    toc_rects = [x for x in s["slides"][1]["shapes"] if x["kind"] == "rect"]
    assert len(toc_rects) == 4 and all(x["fill"] == "#5E7A02" for x in toc_rects)


def test_rules_and_build(client, pptx_file, monkeypatch):
    from app.services import pptx_render
    from app.services.template_build import import_pptx
    from app import db
    monkeypatch.setattr(pptx_render, "com_available", lambda: False)
    s = db.SessionLocal()
    res = import_pptx(s, pptx_file, pptx_file.name, use_model=False)
    s.close()
    t, rep = res["template"], res["report"]
    assert rep["renderer"] == "structural" and rep["by"] == "rules"
    assert rep["pages"] == {"cover": 1, "toc": 2, "section": 3, "content": 4, "end": 3}
    from app.config import get_settings
    d = get_settings().data_path / "templates" / t["id"]
    tj = json.loads((d / "template.json").read_text(encoding="utf-8"))
    assert tj["version"] == 2 and tj["source"] == "imported" and tj["origin_file"] == pptx_file.name
    assert tj["backgrounds"]["cover"]["src"] == "cover.jpg" and (d / "cover.jpg").exists()
    assert tj["backgrounds"]["content"]["src"] is None and tj["backgrounds"]["content"]["color"] == "#F7F6F1"
    assert tj["backgrounds"]["end"]["src"] == "end.jpg"  # borrowed from the section page
    decor = tj["decor"]["content"]
    assert any(e["type"] == "shape" and e["shape"]["stroke"] == "#8E9B03" and e["w"] == 1256 for e in decor)
    imgs = [e for e in decor if e["type"] == "image"]
    assert len(imgs) == 1 and (d / imgs[0]["image"]["src"]).exists() and Image.open(d / imgs[0]["image"]["src"]).mode == "RGBA"
    title = tj["slots"]["content"]["title"]
    assert (title["x"], title["y"], title["h"]) == (46, 37, 84) and title["box"]["hug"] and title["box"]["stroke"] == "#8E9B03"
    assert title["color"] == "#49600B"
    body = tj["slots"]["content"]["body"]
    assert body["y"] >= 37 + 84 and body["x"] + body["w"] <= 1268 and body["y"] + body["h"] <= 708
    assert tj["font_map"]["微软雅黑"] == "Noto Sans SC" and tj["font_map"]["Calibri"] == "Noto Sans SC" and tj["fonts"]["title"] == "Noto Sans SC"
    pal = tj["palette"]
    assert pal["bg"] == "#F7F6F1" and pal["primary"] in ("#5E7A02", "#8E9B03", "#49600B", "#B5C18A")
    from app.layout.color import contrast
    assert contrast(pal["text"], pal["bg"]) >= 4.5
    assert any(x["reason"] == "占位文字" for x in rep["dropped"])
    assert t["id"] in [x["id"] for x in client.get("/api/templates").json()]
    assert next(x for x in client.get("/api/templates").json() if x["id"] == t["id"])["source"] == "imported"
    # the imported template lays out cleanly
    from app.layout.engine import layout_slide, theme_for
    from app.layout.samples import SAMPLES
    from app.services.templates import load_template
    lt = load_template(t["id"])
    for k in ("flow", "table", "icon_cards", "cards", "phases", "compare", "timeline", "stats", "bullets"):
        sl = layout_slide(SAMPLES[k], lt, theme_for(lt), {}, page_index=4)
        assert not sl["overflow"], k
        assert sum(1 for e in sl["elements"] if e.get("locked")) == len(decor)
    assert str(get_settings().builtin_templates_path) not in str(d)  # imported templates never go to assets/


@pytest.fixture()
def offline_import(monkeypatch):
    from app.services import pptx_render, template_build
    monkeypatch.setattr(pptx_render, "com_available", lambda: False)
    real = template_build.classify
    monkeypatch.setattr(template_build, "classify", lambda s, th, use_model=True: real(s, th, False))
    from app.services import files
    monkeypatch.setattr(files, "summarize", lambda text, name: text[:200])


def _sse(body: str) -> list[tuple[str, dict]]:
    out = []
    for block in body.split("\n\n"):
        lines = block.strip().split("\n")
        if len(lines) == 2 and lines[0].startswith("event: "):
            out.append((lines[0][7:], json.loads(lines[1][6:])))
    return out


def test_import_endpoint_and_cancel(client, pptx_file, offline_import):
    with open(pptx_file, "rb") as fh:
        r = client.post("/api/templates/import", files={"file": (pptx_file.name, fh)}, data={"name": "我的绿色模板"})
    ev = _sse(r.text)
    steps = [d["label"] for e, d in ev if e == "progress" and d["state"] == "start"]
    assert steps == ["读取文件", "识别页面类型", "提取部件", "生成预览", "检查封面和目录"]
    done = ev[-1][1]
    assert ev[-1][0] == "done" and done["template"]["name"] == "我的绿色模板" and done["template"]["source"] == "imported"
    assert len(done["samples"]) == 6 and done["report"]["pages"]["cover"] == 1 and done["report"]["renderer"] == "structural"
    assert done["report"]["thumbs"]["content"].endswith("/thumbs/content.jpg") and client.get(done["report"]["thumbs"]["content"]).status_code == 200
    tid = done["template"]["id"]
    from app.services.templates import template_dir
    d = template_dir(tid)
    assert d.exists()
    assert client.delete(f"/api/templates/{tid}").json()["ok"] and not d.exists()  # cancel removes the import
    bad = pptx_file.with_suffix(".ppt")
    bad.write_bytes(b"x")
    with open(bad, "rb") as fh:
        ev = _sse(client.post("/api/templates/import", files={"file": (bad.name, fh)}).text)
    assert ev[-1][0] == "error" and "另存为" in ev[-1][1]["message"]


def test_template_pptx_is_template_ref_and_agent_imports_it(client, pptx_file, offline_import, monkeypatch):
    import time
    from tests.test_agent import call, run
    cid = client.post("/api/conversations", json={}).json()["id"]
    with open(pptx_file, "rb") as fh:
        fid = client.post(f"/api/conversations/{cid}/files", files={"file": (pptx_file.name, fh)}).json()["id"]
    for _ in range(40):
        f = client.get(f"/api/files/{fid}").json()
        if f["status"] != "parsing":
            break
        time.sleep(0.25)
    assert f["role"] == "template_ref" and "PPT 模板文件，共 7 页" in f["summary"]
    ev, fake = run(client, monkeypatch, [[call("import_template", {"file_id": fid}, "c1")], "导入好了"], cid,
                   {"text": "用我给的ppt模板做一份10页左右的ppt", "file_ids": [fid]})
    dev = fake.requests[0]["input"][0]["content"]
    assert "判断用途：template_ref" in dev and "import_template" in {t["name"] for t in fake.requests[0]["tools"]}
    created = [d for e, d in ev if e == "template_created"]
    assert created
    conv = client.get(f"/api/conversations/{cid}").json()
    assert conv["template_id"] == created[0]["template_id"]
    out = json.loads(fake.requests[1]["input"][-1]["output"])
    assert out["template_id"] == conv["template_id"] and out["pages"]["content"] == 4
    from app.services.templates import template_dir
    assert "data" in str(template_dir(conv["template_id"]))


def test_prompt_template_rules():
    from app.agent.prompts import SYSTEM
    assert "import_template" in SYSTEM and "template_ref" in SYSTEM and "create_template" in SYSTEM


def _import(client, pptx_file, **kw):
    from app import db
    from app.services.template_build import import_pptx
    s = db.SessionLocal()
    try:
        return import_pptx(s, pptx_file, pptx_file.name, use_model=False, **kw)
    finally:
        s.close()


def test_corner_art_and_full_width_body(client, pptx_file, offline_import):
    from app.config import get_settings
    from app.layout.engine import _hits, layout_slide, theme_for
    from app.layout.samples import SAMPLES
    from app.services.templates import load_template
    res = _import(client, pptx_file)
    tid = res["template"]["id"]
    tj = json.loads((get_settings().data_path / "templates" / tid / "template.json").read_text(encoding="utf-8"))
    imgs = [e for e in tj["decor"]["content"] if e["type"] == "image"]
    assert len(imgs) == 1
    img = imgs[0]
    # the complete cut-out (page 6, transparent on all sides) wins over the page's own plant that is cut at its bottom edge
    kept = next(k for k in res["report"]["kept"] if k["kind"] == "picture")
    assert kept["page"] == 6 and kept["as"] == "装饰图（完整）"
    assert [k for k in res["report"]["kept"] if k["kind"] == "picture"] == [kept]  # nothing else kept or baked into the background
    assert [d["reason"] for d in res["report"]["dropped"] if d["kind"] == "picture" and d["page"] == 4] == ["换成了能完整放下的小装饰图"]
    assert abs(img["w"] / img["h"] - 300 / 400) < 0.02 and img["h"] <= 180  # whole picture, no letterbox, <= 25 % of the page
    frame = next(e for e in tj["decor"]["content"] if e["type"] == "shape" and e["w"] > 1000)
    stroke = frame["shape"]["stroke_width"]
    assert img["x"] + img["w"] <= frame["x"] + frame["w"] - stroke and img["y"] + img["h"] <= frame["y"] + frame["h"] - stroke  # inside the frame line
    assert img["x"] < 640 and img["y"] > 360  # bottom-left corner, like the picture it came from
    body = tj["slots"]["content"]["body"]
    assert body["x"] == 40 and body["w"] == 1200  # whole frame width
    avoid = tj["slots"]["content"]["avoid"]
    assert avoid == [{k: img[k] for k in ("x", "y", "w", "h")}]
    t = load_template(tid)
    th = theme_for(t)
    short = layout_slide(SAMPLES["cards"], t, th, {}, page_index=3)
    cards = [e for e in short["elements"] if e.get("role") == "card"]
    assert cards[0]["x"] == 40 and cards[-1]["x"] + cards[-1]["w"] == 1240 and not _hits(short["elements"], avoid)
    bottom = body["y"] + body["h"]
    for k in ("table", "flow", "phases", "bullets", "icon_cards", "compare", "timeline", "stats", "cards"):
        c = {**SAMPLES[k], "takeaway": "这一页最想让人记住的一句话。", "source": "来源：NIST IR 8547"}
        sl = layout_slide(c, t, th, {}, page_index=3)
        assert not sl["overflow"] and not _hits(sl["elements"], avoid), k
        src = next(e for e in sl["elements"] if e.get("role") == "source")
        tk = next(e for e in sl["elements"] if e.get("role") == "takeaway_box")
        # bar and source stay at the bottom of the page; only their left end moves to the right of the art
        assert src["y"] + src["h"] == bottom and tk["y"] > img["y"], k
        assert tk["x"] >= img["x"] + img["w"] and tk["x"] + tk["w"] == 1240, k
        content = [e for e in sl["elements"] if e.get("role") in ("card", "header_band", "cell", "body", "step_title", "stat_value", "node")]
        assert min(e["x"] for e in content) <= 60 and max(e["x"] + e["w"] for e in content) >= 1215, k  # full width


def test_same_file_is_imported_once(client, pptx_file, offline_import, monkeypatch, tmp_path):
    from app.services import template_build
    first = _import(client, pptx_file)
    monkeypatch.setattr(template_build, "classify", lambda *a, **k: (_ for _ in ()).throw(AssertionError("model called")))
    copy = tmp_path / "另一个名字.pptx"
    copy.write_bytes(pptx_file.read_bytes())
    again = _import(client, copy)
    assert again["template"]["id"] == first["template"]["id"] and again["report"]["reused"]
    ids = [t["id"] for t in client.get("/api/templates").json() if t["source"] == "imported"]
    assert ids.count(first["template"]["id"]) == 1 and len(ids) == 1
    with open(copy, "rb") as fh:
        ev = _sse(client.post("/api/templates/import", files={"file": (copy.name, fh)}).text)
    assert ev[-1][0] == "done" and ev[-1][1]["report"]["reused"] and ev[-1][1]["template"]["id"] == first["template"]["id"]
    assert [d["label"] for e, d in ev if e == "progress" and d["state"] == "start"] == ["读取文件", "识别页面类型", "提取部件", "生成预览"]
    monkeypatch.undo()
    from app.services import pptx_render
    monkeypatch.setattr(pptx_render, "com_available", lambda: False)
    real = template_build.classify
    monkeypatch.setattr(template_build, "classify", lambda s, th, use_model=True: real(s, th, False))
    forced = _import(client, copy, force=True)  # "重新识别"
    assert forced["template"]["id"] != first["template"]["id"] and not forced["report"].get("reused")
    # an import from an older assembly version is not reused
    from app.config import get_settings
    for tid in (first["template"]["id"], forced["template"]["id"]):
        p = get_settings().data_path / "templates" / tid / "template.json"
        tj = json.loads(p.read_text(encoding="utf-8"))
        tj["import_version"] = 1
        p.write_text(json.dumps(tj, ensure_ascii=False), encoding="utf-8")
    assert not _import(client, copy)["report"].get("reused")
