"""v0.3.2 Phase 2: skill files, the skills table and built-in sync, the skill library API (task doc 4.2, 4.3, 6.1)."""
import io
import json
import sqlite3
from pathlib import Path

import pytest

from app.services import skills as sk

ROOT = Path(__file__).resolve().parents[2]
ACADEMIC = (ROOT / "experiments" / "11-skills" / "skills" / "academic-talk.md").read_text(encoding="utf-8")


# --------------------------------------------------------------------------------------------- S1 parsing and checks
def test_parse_with_header():
    d = sk.parse_markdown(ACADEMIC)
    assert d["name"] == "学术汇报" and d["category"] == "academic" and d["version"] == 2
    assert d["config"]["gen_mode"] == "html" and d["config"]["page_count"]["default"] == 12 and d["config"]["density"] == "sparse"
    assert d["config"]["questions"] == ["这次汇报大约讲多长时间？", "听众是同方向的同行，还是其他方向的老师和同学？"]
    assert d["config"]["upstream"] == [{"name": "academic-pptx-skill", "url": "https://github.com/Gabberflast/academic-pptx-skill", "license": "MIT"}]
    assert d["markdown"].startswith("# 目标") and "---" not in d["markdown"][:5]
    assert sk.validate(d) == []
    assert sk.section(d["markdown"], "页面结构").startswith("按下面的顺序")


def test_parse_without_header_and_odd_keys():
    d = sk.parse_markdown("# 我的路演法\n\n先讲痛点，再讲方案。\n第二行。\n\n## 内容规则\n- 每页一个数字\n")
    assert d["name"] == "我的路演法" and d["description"] == "先讲痛点，再讲方案。 第二行。"
    assert d["config"]["questions"] == [] and d["config"]["gen_mode"] is None and d["version"] == 1
    d = sk.parse_markdown("---\nname: 甲\nfoo: bar\ngen_mode: svg\ntitle: 不认识\nquestion: 一？\nquestion: 二？\nquestion: 三？\n"
                          "question: 四？\ndescription: 简述：含冒号\n---\n正文")
    assert d["name"] == "甲" and d["description"] == "简述：含冒号" and d["config"]["gen_mode"] is None  # svg is not a mode (yet)
    assert len(d["config"]["questions"]) == 4 and any("最多 3 个" in p for p in sk.validate(d))
    assert "foo" not in json.dumps(d) and "不认识" not in json.dumps(d)


def test_limits():
    base = sk.parse_markdown(ACADEMIC)
    assert any("名称最多 40 字" in p for p in sk.validate({**base, "name": "名" * 41}))
    assert any("名称不能为空" in p for p in sk.validate({**base, "name": "  "}))
    assert any("规则正文最多 20,000 字" in p for p in sk.validate({**base, "markdown": "字" * 20001}))
    assert any("简述最多 200 字" in p for p in sk.validate({**base, "description": "字" * 201}))
    assert any("分类名" in p for p in sk.validate({**base, "category": "a/b"}))
    cfg = json.loads(json.dumps(base["config"]))
    cfg["questions"] = ["问" * 201]
    assert any("每个问题最多 200 字" in p for p in sk.validate({**base, "config": cfg}))
    cfg["questions"], cfg["page_count"]["default"] = [], 99
    assert any("默认页数" in p for p in sk.validate({**base, "config": cfg}))


def test_round_trip_and_script_lines():
    d = sk.parse_markdown(ACADEMIC)
    assert sk.parse_markdown(sk.to_markdown({**d, "version": 2})) == d
    w = sk.script_warnings("## 步骤\n先运行 python build.py\n然后 pip install python-pptx\n```bash\nnpx slides export\n```\n普通的一行\n$ ls\n")
    assert [x["line"] for x in w] == [2, 3, 5, 8]


# --------------------------------------------------------------------------------------------- S2 table and sync
@pytest.fixture()
def skills_dir(tmp_path, monkeypatch):
    from app.config import Settings
    d = tmp_path / "skills"
    d.mkdir()
    monkeypatch.setattr(Settings, "builtin_skills_path", property(lambda s: d))
    return d


def test_old_database_gets_table_and_column(tmp_path, monkeypatch):
    from app import db
    from app.config import get_settings
    db.init_db()
    path = get_settings().data_path / "app.db"
    con = sqlite3.connect(path)
    con.execute("DROP TABLE skills")
    con.execute("ALTER TABLE conversations DROP COLUMN skill_json")
    con.commit()
    assert "skill_json" not in [r[1] for r in con.execute("PRAGMA table_info(conversations)")]
    con.close()
    db.init_db()
    con = sqlite3.connect(path)
    assert "skill_json" in [r[1] for r in con.execute("PRAGMA table_info(conversations)")]
    assert con.execute("SELECT name FROM sqlite_master WHERE name='skills'").fetchone()
    con.close()


def test_sync_builtin(client, skills_dir):
    from app import db
    from app.models import Skill
    (skills_dir / "academic-talk.md").write_text(ACADEMIC, encoding="utf-8")
    (skills_dir / "other.md").write_text("---\nname: 另一个\ncategory: work\n---\n## 目标\n甲", encoding="utf-8")
    (skills_dir / "NOTICES.md").write_text("# 来源\n", encoding="utf-8")
    s = db.SessionLocal()
    mine = sk.create(s, {"name": "我的", "markdown": "规则"})
    sk.sync_builtin(s)
    assert {r.id for r in s.query(Skill).filter_by(source="builtin")} == {"academic-talk", "other"}
    (skills_dir / "other.md").write_text("---\nname: 改过的\nversion: 3\n---\n新正文", encoding="utf-8")
    (skills_dir / "academic-talk.md").unlink()
    sk.sync_builtin(s)
    rows = {r.id: r for r in s.query(Skill)}
    assert "academic-talk" not in rows and rows["other"].name == "改过的" and rows["other"].version == 3 and rows["other"].markdown == "新正文"
    assert rows[mine.id].name == "我的" and rows[mine.id].source == "custom"
    s.close()


# --------------------------------------------------------------------------------------------- S3 API
def test_api_list_get_create_update_delete_copy(client, skills_dir):
    (skills_dir / "academic-talk.md").write_text(ACADEMIC, encoding="utf-8")
    from app import db
    s = db.SessionLocal()
    sk.sync_builtin(s)
    s.close()
    r = client.get("/api/skills").json()
    assert [c["id"] for c in r["categories"]][:5] == ["work", "business", "academic", "teaching", "style"]
    assert r["skills"][0]["id"] == "academic-talk" and "markdown" not in r["skills"][0] and r["skills"][0]["category_name"] == "学术"
    full = client.get("/api/skills/academic-talk").json()
    assert full["markdown"].startswith("# 目标") and full["config"]["density"] == "sparse" and isinstance(full["demos"], list)
    assert client.get("/api/skills/nope").status_code == 404
    assert client.put("/api/skills/academic-talk", json={"name": "x"}).status_code == 403
    assert client.delete("/api/skills/academic-talk").status_code == 403
    r = client.post("/api/skills", json={"name": "", "markdown": "x"})
    assert r.status_code == 400 and "名称不能为空" in r.json()["detail"]
    r = client.post("/api/skills", json={"name": "名" * 41})
    assert r.status_code == 400 and "40" in r.json()["detail"]
    mine = client.post("/api/skills", json={"name": "周报", "category": "我的分类", "questions": ["哪一周？", " "], "page_count": 8,
                                             "markdown": "## 目标\n写清本周进展"}).json()
    assert mine["source"] == "custom" and mine["version"] == 1 and mine["config"]["questions"] == ["哪一周？"]
    assert {"id": "我的分类", "name": "我的分类"} in client.get("/api/skills").json()["categories"]
    upd = client.put(f"/api/skills/{mine['id']}", json={"name": "周报 2", "markdown": "新"}).json()
    assert upd["version"] == 2 and upd["name"] == "周报 2"
    cp = client.post("/api/skills/academic-talk/copy").json()
    assert cp["name"] == "学术汇报（副本）" and cp["source"] == "custom" and cp["markdown"] == full["markdown"] and cp["config"] == full["config"]
    assert client.put(f"/api/skills/{cp['id']}", json={"name": "我的学术", "markdown": "改了"}).status_code == 200
    assert client.get("/api/skills/academic-talk").json()["markdown"] == full["markdown"]  # the built-in one is untouched
    assert client.delete(f"/api/skills/{mine['id']}").json()["ok"] and client.get(f"/api/skills/{mine['id']}").status_code == 404


def test_api_parse(client):
    text = "# 外面下载的技能\n\n一句简述。\n\n## 步骤\n1. 运行 python make_ppt.py\n2. pip install python-pptx\n"
    r = client.post("/api/skills/parse", files={"file": ("x.md", io.BytesIO(text.encode()), "text/markdown")}).json()
    assert r["skill"]["name"] == "外面下载的技能" and r["skill"]["description"] == "一句简述。" and r["problems"] == []
    assert [w["line"] for w in r["warnings"]] == [6, 7] and "不会执行" in r["warning_text"]
    r = client.post("/api/skills/parse", files={"file": ("a.md", io.BytesIO("没有标题的正文".encode()), "text/markdown")}).json()
    assert r["skill"]["name"] == "a" and r["warnings"] == [] and r["warning_text"] == ""
    assert client.post("/api/skills/parse", files={"file": ("a.zip", io.BytesIO(b"PK"), "application/zip")}).status_code == 400
    big = client.post("/api/skills/parse", files={"file": ("b.md", io.BytesIO(b"a" * (1024 * 1024 + 1)), "text/markdown")})
    assert big.status_code == 400 and "1 MB" in big.json()["detail"]
    assert client.post("/api/skills/parse", files={"file": ("c.md", io.BytesIO(b"\xff\xfe\x00"), "text/markdown")}).status_code == 400


def test_api_tidy(client, monkeypatch):
    from app.services import openai_client
    seen = {}

    def plain(instructions, text, effort="low"):
        seen.update(instructions=instructions, text=text)
        return "## 目标\n整理后的规则"
    monkeypatch.setattr(openai_client, "plain", plain)
    r = client.post("/api/skills/tidy", json={"markdown": "随便写的规则 python x.py"})
    assert r.json() == {"markdown": "## 目标\n整理后的规则"} and seen["text"] == "随便写的规则 python x.py"
    assert all(f"## {s}" in seen["instructions"] for s in sk.SECTIONS) and "不添加原文没有的规则" in seen["instructions"]
    assert client.post("/api/skills/tidy", json={"markdown": "  "}).status_code == 400


# --------------------------------------------------------------------------------------------- B1 built-in skill files
BUILTIN = ["work-report", "year-end-review", "consulting-report", "proposal", "pitch-deck", "academic-talk", "thesis-defense",
           "courseware", "science-explainer", "bento-grid"]


def test_builtin_skill_files():
    from app.config import get_settings
    base = get_settings().builtin_skills_path
    assert sorted(p.stem for p in base.glob("*.md") if p.name not in sk.SKIP_FILES) == sorted(BUILTIN)
    for sid in BUILTIN:
        d = sk.parse_markdown((base / f"{sid}.md").read_text(encoding="utf-8"))
        assert sk.validate(d) == [], sid
        assert d["name"] and d["description"] and d["category"] in sk.CATEGORIES and d["config"]["page_count"]["default"], sid
        assert len(d["markdown"]) <= 5000, sid
        assert all(sk.section(d["markdown"], s) for s in sk.SECTIONS), sid
        items = [x for x in sk.section(d["markdown"], "检查清单").splitlines() if x.startswith("- ")]
        assert len(items) >= 8, sid
        assert not sk.script_warnings(d["markdown"]), sid
        assert "封面深色" not in d["markdown"] and "深色封面" not in d["markdown"].replace("不要深色封面", ""), sid
    ups = {u["name"] for sid in BUILTIN for u in sk.parse_markdown((base / f"{sid}.md").read_text(encoding="utf-8"))["config"]["upstream"]}
    assert ups == {"CyberPPT", "Mck-ppt-design-skill", "academic-pptx-skill", "thesis-defense-pptx-skill", "ppt-agent-skill"}
    notices = (base / "NOTICES.md").read_text(encoding="utf-8")
    for u in ups:
        assert f"## {u}" in notices and (base / "licenses" / f"{u}.LICENSE").exists(), u


def test_builtin_skills_synced_at_start(client):
    r = client.get("/api/skills").json()
    assert sorted(s["id"] for s in r["skills"] if s["source"] == "builtin") == sorted(BUILTIN)
    assert client.put("/api/skills/work-report", json={"name": "x"}).status_code == 403
    assert client.delete("/api/skills/bento-grid").status_code == 403
