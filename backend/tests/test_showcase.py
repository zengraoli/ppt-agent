"""v0.3.2 Phase 5: showcase (collect, addresses, sources, read-only, path checks, publish) and the skill draft material."""
import io
import json
from pathlib import Path

import pytest
from PIL import Image

from app.services import showcase as sc

FIX = Path(__file__).parent / "fixtures"


def png(color, size=(400, 300)):
    buf = io.BytesIO()
    Image.new("RGB", size, color).save(buf, "PNG")
    return buf.getvalue()


def img_el(src):
    return {"id": "i" + src[-6:], "type": "image", "x": 10, "y": 10, "w": 100, "h": 80, "image": {"src": src, "fit": "cover"}}


def make_deck(db, *, kinds=("generated_image",), template_id="plain", gen_mode=None, skill=None, big=False):
    from app.models import Conversation
    from app.services.assets import asset_url, save_asset
    from app.services.deck_ops import create_deck
    conv = Conversation(title="示例", skill_json=json.dumps(skill, ensure_ascii=False) if skill else None)
    db.add(conv)
    db.commit()
    deck = json.loads((FIX / "deck_v3.json").read_text(encoding="utf-8"))
    deck["id"] = "deck-" + conv.id
    deck["template_id"] = template_id
    deck["slides"][3]["content"] = {"layout": "bullets", "title": "试点结果：三个月借出 412 次",
                                    "points": ["三个月里共借出工具 412 次，复借率 37%", "电钻和梯子占借出量的一半以上"]}
    if gen_mode:
        deck.update(gen_mode=gen_mode, style={"brief": "米白底配墨绿", "card": None, "cover_bg": ""})
    for i, k in enumerate(kinds):
        data = png((i * 40, 120, 200), (3000, 2000)) if not big else Image.effect_noise((2600, 2600), 120).convert("RGB")
        if big:
            buf = io.BytesIO()
            data.save(buf, "PNG")
            data = buf.getvalue()
        a = save_asset(db, data, k)
        deck["slides"][min(i + 1, len(deck["slides"]) - 1)]["elements"].append(img_el(asset_url(a)))
    deck["slides"][0]["elements"].append(img_el("/assets/templates/deep-blue-tech/cover.jpg"))
    deck["slides"][0]["elements"].append(img_el("/icons/rocket.png?color=FF0000"))
    create_deck(db, conv, deck)
    return conv, deck


@pytest.fixture()
def db(client):
    from app import db as dbm
    s = dbm.SessionLocal()
    yield s
    s.close()


@pytest.fixture()
def demos(tmp_path, monkeypatch):
    from app.config import Settings
    d = tmp_path / "demos"
    d.mkdir()
    monkeypatch.setattr(Settings, "builtin_demos_path", property(lambda s: d))
    return d


# --------------------------------------------------------------------------------------------- D1 collect
def test_collect_copies_pictures_and_records_sources(db, client, demos):
    from app.services.assets import resolve_src
    conv, deck = make_deck(db, kinds=("generated_image", "upload", "news_image"), skill={"id": "work-report", "name": "工作汇报", "version": 1})
    r = client.post("/api/showcase", json={"deck_id": deck["id"]})
    assert r.status_code == 200
    demo = r.json()
    d = sc.local_dir() / demo["id"]
    assert sorted(i["origin"] for i in demo["images"]) == ["ai", "user", "web"] and len(list((d / "img").iterdir())) == 3
    assert demo["skill"] == {"id": "work-report", "name": "工作汇报"} and demo["template_builtin"] and demo["pages"] == len(deck["slides"])
    saved = json.loads((d / "deck.json").read_text(encoding="utf-8"))
    srcs = [e["image"]["src"] for s in saved["slides"] for e in s["elements"] if e["type"] == "image"]
    mine = [s for s in srcs if s.startswith(f"/assets/showcase/{demo['id']}/img/")]
    assert len(mine) == 3 and all(resolve_src(s) and resolve_src(s).is_file() for s in mine)
    assert "/assets/templates/deep-blue-tech/cover.jpg" in srcs and "/icons/rocket.png?color=FF0000" in srcs  # left alone
    assert client.get(f"/assets/showcase/{demo['id']}/img/{Path(mine[0]).name}").status_code == 200
    # it is a copy: changing the deck afterwards does not change the showcase entry
    from app.services import deck_ops
    _, _, cur = deck_ops.current(db, deck["id"])
    cur["title"] = "改过的标题"
    deck_ops.save_version(db, deck["id"], cur, "手动编辑") if hasattr(deck_ops, "save_version") else None
    assert client.get(f"/api/showcase/{demo['id']}").json()["deck"]["title"] == deck["title"]
    items = client.get("/api/showcase").json()
    assert items[0]["id"] == demo["id"] and items[0]["source"] == "local" and items[0]["cover"]["elements"] and items[0]["note"] == ""


def test_read_only_and_path_checks(db, client, demos):
    from app.services.assets import resolve_src
    _, deck = make_deck(db)
    demo = client.post("/api/showcase", json={"deck_id": deck["id"]}).json()
    (demos / "shipped-one").mkdir()
    (demos / "shipped-one" / "demo.json").write_text(json.dumps({**demo, "id": "shipped-one"}), encoding="utf-8")
    (demos / "shipped-one" / "deck.json").write_text(json.dumps({"title": "x", "slides": []}), encoding="utf-8")
    r = client.get("/api/showcase/shipped-one").json()
    assert r["demo"]["source"] == "shipped" and "没有逐条核实" in r["demo"]["note"]
    assert client.delete("/api/showcase/shipped-one").status_code == 403
    assert client.get("/api/showcase/..%2F..%2Fapp.db").status_code == 404
    assert sc.find("../x") is None and sc.find("a/b") is None
    for bad in ("/assets/showcase/../app.db", f"/assets/showcase/{demo['id']}/../../app.db", "/assets/demos/../../.env", "/assets/showcase/"):
        assert resolve_src(bad) is None, bad
    assert client.get("/assets/showcase/..%2F..%2Fapp.db").status_code == 404
    # no editing API: showcase decks are not in the decks table
    assert client.get(f"/api/decks/{demo['id']}").status_code == 404
    assert client.get(f"/api/showcase/{demo['id']}/export.pptx").status_code == 200
    assert client.delete(f"/api/showcase/{demo['id']}").json()["ok"] and not (sc.local_dir() / demo["id"]).exists()
    assert client.delete(f"/api/showcase/{demo['id']}").status_code == 404
    assert client.post("/api/showcase", json={"deck_id": "nope"}).status_code == 404


def test_made_with_in_skill_detail(db, client, demos):
    _, deck = make_deck(db, skill={"id": "work-report", "name": "工作汇报", "version": 1})
    demo = client.post("/api/showcase", json={"deck_id": deck["id"]}).json()
    assert {"id": demo["id"], "title": demo["title"], "source": "local"} in client.get("/api/skills/work-report").json()["demos"]


# --------------------------------------------------------------------------------------------- D3 publish
def test_publish_refusals(db, client, demos):
    _, d1 = make_deck(db, kinds=("generated_image", "news_image"))
    web = sc.collect(db, d1["id"])
    with pytest.raises(sc.ShowcaseError, match="网上找来的图"):
        sc.publish(web["id"], "with-web")
    _, d2 = make_deck(db, kinds=(), template_id="imported123")
    tpl = sc.collect(db, d2["id"])
    assert tpl["template_builtin"] is False
    with pytest.raises(sc.ShowcaseError, match="导入或生成的模板"):
        sc.publish(tpl["id"], "third-party")
    _, d3 = make_deck(db, kinds=("upload", "generated_image"))
    user = sc.collect(db, d3["id"])
    with pytest.raises(sc.ShowcaseError, match="--allow-user-images") as e:
        sc.publish(user["id"], "user-pics")
    assert next(i["file"] for i in user["images"] if i["origin"] == "user") in str(e.value)
    _, d4 = make_deck(db, kinds=("generated_image",) * 3, big=True)
    big = sc.collect(db, d4["id"])
    with pytest.raises(sc.ShowcaseError, match="超过 3 MB"):
        sc.publish(big["id"], "too-big")
    assert not any(p.name.startswith(".") for p in demos.iterdir()) and not (demos / "too-big").exists()
    with pytest.raises(sc.ShowcaseError, match="slug"):
        sc.publish(user["id"], "Bad Slug")
    assert list(demos.iterdir()) == []


def test_publish_ok(db, client, demos):
    from app.services.assets import resolve_src
    _, deck = make_deck(db, kinds=("generated_image", "upload"), gen_mode="html", skill={"id": "pitch-deck", "name": "融资路演", "version": 1})
    loc = sc.collect(db, deck["id"])
    r = sc.publish(loc["id"], "pitch-sample", allow_user_images=True)
    d = demos / "pitch-sample"
    demo = json.loads((d / "demo.json").read_text(encoding="utf-8"))
    assert demo["id"] == "pitch-sample" and demo["style_brief"] == "米白底配墨绿" and all(i["file"].endswith(".jpg") for i in demo["images"])
    for i in demo["images"]:
        with Image.open(d / "img" / i["file"]) as im:
            assert im.format == "JPEG" and im.width <= 1600
    srcs = [e["image"]["src"] for s in json.loads((d / "deck.json").read_text(encoding="utf-8"))["slides"] for e in s["elements"] if e["type"] == "image"]
    assert sum(s.startswith("/assets/demos/pitch-sample/img/") for s in srcs) == 2 and not any("/assets/showcase/" in s for s in srcs)
    assert all(resolve_src(s) for s in srcs if s.startswith("/assets/demos/"))
    notice = (demos / "NOTICE.md").read_text(encoding="utf-8")
    assert "## pitch-sample（" in notice and "AI 生成" in notice and "用户上传" in notice and r["bytes"] < 3 * 1024 * 1024
    with pytest.raises(sc.ShowcaseError, match="已经存在"):
        sc.publish(loc["id"], "pitch-sample", allow_user_images=True)
    sc.publish(loc["id"], "pitch-sample", allow_user_images=True, force=True)
    assert (demos / "NOTICE.md").read_text(encoding="utf-8").count("## pitch-sample（") == 1
    items = client.get("/api/showcase").json()
    shipped = next(e for e in items if e["id"] == "pitch-sample")
    assert shipped["source"] == "shipped" and shipped["note"]


def test_publish_script(db, client, demos):
    import os
    import subprocess
    import sys
    from app.config import get_settings
    _, deck = make_deck(db, kinds=("news_image",))
    loc = sc.collect(db, deck["id"])
    root = Path(__file__).resolve().parents[2]
    env = {**os.environ, "DATA_DIR": str(get_settings().data_path), "PYTHONIOENCODING": "utf-8"}
    r = subprocess.run([sys.executable, str(root / "scripts" / "publish_demo.py"), loc["id"], "--slug", "x-web"], capture_output=True,
                       text=True, encoding="utf-8", env=env, timeout=120)
    assert r.returncode == 1 and "拒绝：带了网上找来的图" in r.stdout


# --------------------------------------------------------------------------------------------- K1 draft material
def test_skill_draft_material_and_endpoint(db, client, monkeypatch):
    from app.services import openai_client, skills
    conv, deck = make_deck(db, kinds=())
    conv.outline_json = json.dumps({"title": "浮游花园课程汇报", "audience": "老师", "goal": "讲清算法", "storyline": "问题→方法→结果",
                                    "sections": [{"title": "算法", "slides": [{"title": "泰森多边形", "layout": "bullets", "points": ["要点正文 123"]}]}]},
                                   ensure_ascii=False)
    db.commit()
    m = skills.draft_material(db, conv)
    text = json.dumps(m, ensure_ascii=False)
    assert m["outline"]["sections"][0]["slides"] == [{"layout": "bullets", "title": "泰森多边形"}] and "要点正文" not in text
    from app.schemas.content import body_text
    body = [x for s in deck["slides"] for x in body_text(s.get("content") or {}) if len(x) >= 6]
    assert body and not any(b in text for b in body)  # no page text
    assert m["deck"]["pages"] == len(deck["slides"]) and m["deck"]["layouts"]
    seen = {}

    def fake(instr, content, name, schema, effort=None):
        seen.update(instr=instr, content=content)
        return {"name": "课程汇报法", "description": "一句", "category": "teaching", "scenarios": "课程汇报", "gen_mode": "",
                "page_count": 12, "questions": ["一", "二", "三", "四"], "markdown": "## 目标\n甲"}
    monkeypatch.setattr(openai_client, "structured", fake)
    r = client.post(f"/api/conversations/{conv.id}/skill-draft").json()
    assert r["name"] == "课程汇报法" and r["category"] == "teaching" and r["config"]["questions"] == ["一", "二", "三"] and r["config"]["gen_mode"] is None
    assert "不出现它的具体事实" in seen["instr"] and all(f"## {s}" in seen["instr"] for s in skills.SECTIONS)
    empty = client.post("/api/conversations", json={}).json()["id"]
    assert client.post(f"/api/conversations/{empty}/skill-draft").status_code == 400


# --------------------------------------------------------------------------------------------- D4 the shipped examples
def test_shipped_demos_pass_the_publish_checks():
    from app.config import get_settings
    from app.services.assets import resolve_src
    base = get_settings().builtin_demos_path
    dirs = sorted(d for d in base.iterdir() if d.is_dir())
    assert len(dirs) == 10
    notice = (base / "NOTICE.md").read_text(encoding="utf-8")
    for d in dirs:
        demo = json.loads((d / "demo.json").read_text(encoding="utf-8"))
        deck = json.loads((d / "deck.json").read_text(encoding="utf-8"))
        assert demo["id"] == d.name and demo["skill"] and f"## {d.name}（" in notice, d.name
        assert all(i["origin"] == "ai" for i in demo["images"]), d.name  # no web pictures, no user pictures
        assert demo["gen_mode"] == "html" or demo["template_builtin"], d.name
        assert sum(p.stat().st_size for p in d.rglob("*") if p.is_file()) <= 3 * 1024 * 1024, d.name
        for s in deck["slides"]:
            for e in s["elements"]:
                if e["type"] == "image" and e["image"]["src"].startswith("/assets/"):
                    assert e["image"]["src"].startswith((f"/assets/demos/{d.name}/img/", "/assets/templates/")), d.name
                    assert resolve_src(e["image"]["src"]) is not None, e["image"]["src"]
