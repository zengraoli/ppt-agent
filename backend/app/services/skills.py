"""Skills (v0.3.2 task doc 4.2, 4.3, 6.1, 6.4, 6.6): a way of making a deck = rule text (Markdown, never executed) plus a
few settings. Built-in skills are the files assets/skills/<id>.md, mirrored into the skills table at start-up; custom skills
live only in the table. A conversation that uses a skill keeps a frozen snapshot (conversations.skill_json)."""
import json
import re

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..config import get_settings
from ..models import Skill, new_id, now

CATEGORIES = {"work": "工作汇报", "business": "咨询与商业", "academic": "学术", "teaching": "教学与科普", "style": "设计风格"}
SECTIONS = ["目标", "需要询问的信息", "内容规则", "页面结构", "视觉规则", "检查清单", "方法来源与许可"]
LIMITS = {"name": 40, "description": 200, "scenarios": 500, "question": 200, "markdown": 20000, "category": 20}
MAX_QUESTIONS, PAGES = 3, (3, 40)
NOTES_CHARS = 600
SKIP_FILES = {"NOTICES.md", "README.md"}
SCRIPT = re.compile(r"(^|\s)(python3?|node|npx|npm|pip3?\s+install|pip|bash|sh|powershell|pwsh|cmd|curl|wget|git\s+clone|brew|apt(-get)?)(\s|$)"
                    r"|^\s*[$>]\s+\S|\.(py|sh|ps1|js)\b", re.I)


class SkillError(ValueError):
    """A Chinese message for the user (400)."""


# ------------------------------------------------------------------------------------------------ file format (4.2)
def _int(v) -> int | None:
    try:
        return int(str(v).strip())
    except (TypeError, ValueError):
        return None


def parse_markdown(text: str) -> dict:
    """A skill file -> fields. Header lines are "key: value" (split at the first colon; question / upstream may repeat;
    unknown keys ignored). Without a header: name = first level-1 heading, description = first paragraph."""
    text = (text or "").replace("\r\n", "\n").lstrip("\ufeff")
    head, body, questions, upstream = {}, text, [], []
    m = re.match(r"^---[ \t]*\n(.*?)\n---[ \t]*(\n|$)", text, re.S)
    if m:
        body = text[m.end():]
        for line in m.group(1).splitlines():
            if ":" not in line:
                continue
            k, v = (s.strip() for s in line.split(":", 1))
            if k == "question":
                if v:
                    questions.append(v)
            elif k == "upstream":
                parts = [s.strip() for s in v.split("|")]
                upstream.append({"name": parts[0], "url": parts[1] if len(parts) > 1 else "", "license": parts[2] if len(parts) > 2 else ""})
            elif k in ("name", "description", "category", "scenarios", "version", "gen_mode", "template_id", "page_count", "min_pages",
                       "max_pages", "density", "checked_at"):
                head[k] = v
    else:
        h1 = re.search(r"^#\s+(.+)$", body, re.M)
        if h1:
            head["name"] = h1.group(1).strip()
        paras = [p.strip() for p in re.split(r"\n\s*\n", body) if p.strip() and not p.strip().startswith("#")]
        if paras:
            head["description"] = re.sub(r"\s+", " ", paras[0])
    return {"name": head.get("name", ""), "description": head.get("description", ""), "category": head.get("category", ""),
            "scenarios": head.get("scenarios", ""), "version": _int(head.get("version")) or 1, "markdown": body.strip(),
            "config": {"gen_mode": head.get("gen_mode") if head.get("gen_mode") in ("template", "html") else None,
                       "template_id": head.get("template_id") or None,
                       "page_count": {"default": _int(head.get("page_count")), "min": _int(head.get("min_pages")),
                                      "max": _int(head.get("max_pages"))},
                       "questions": questions, "upstream": upstream, "checked_at": head.get("checked_at") or None,
                       "density": "sparse" if head.get("density") == "sparse" else None}}


def validate(d: dict) -> list[str]:
    """Problems in Chinese; empty when the skill can be saved."""
    out = []
    if not (d.get("name") or "").strip():
        out.append("名称不能为空")
    for k, label in (("name", "名称"), ("description", "简述"), ("scenarios", "适用场景"), ("markdown", "规则正文")):
        if len(d.get(k) or "") > LIMITS[k]:
            out.append(f"{label}最多 {LIMITS[k]:,} 字，现在 {len(d[k]):,} 字")
    cat = d.get("category") or ""
    if "/" in cat or "\\" in cat or len(cat) > LIMITS["category"]:
        out.append(f"分类名不能含 / 和 \\，最多 {LIMITS['category']} 字")
    cfg = d.get("config") or {}
    qs = cfg.get("questions") or []
    if len(qs) > MAX_QUESTIONS:
        out.append(f"开工前要问的问题最多 {MAX_QUESTIONS} 个，现在 {len(qs)} 个")
    if any(len(q) > LIMITS["question"] for q in qs):
        out.append(f"每个问题最多 {LIMITS['question']} 字")
    if cfg.get("gen_mode") not in (None, "template", "html"):
        out.append("建议的生成方式只能是模板、HTML 自由设计或不指定")
    for k, label in (("default", "默认页数"), ("min", "最少页数"), ("max", "最多页数")):
        v = (cfg.get("page_count") or {}).get(k)
        if v is not None and not PAGES[0] <= v <= PAGES[1]:
            out.append(f"{label}要在 {PAGES[0]}–{PAGES[1]} 页之间")
    return out


def script_warnings(markdown: str) -> list[dict]:
    """Lines that ask to run scripts / install things / use a command line (shown on upload: these are not executed)."""
    out, in_code = [], False
    for i, line in enumerate((markdown or "").splitlines(), 1):
        s = line.strip()
        if s.startswith("```"):
            in_code = not in_code
            continue
        if (in_code and s) or SCRIPT.search(s):
            out.append({"line": i, "text": s[:120]})
    return out


def to_markdown(d: dict) -> str:
    """Fields -> a skill file (same format as the built-in files)."""
    cfg = d.get("config") or {}
    pc = cfg.get("page_count") or {}
    lines = ["---", f"name: {d.get('name', '')}", f"description: {d.get('description', '')}", f"category: {d.get('category', '')}",
             f"scenarios: {d.get('scenarios', '')}", f"version: {d.get('version', 1)}"]
    for k, v in (("gen_mode", cfg.get("gen_mode")), ("template_id", cfg.get("template_id")), ("page_count", pc.get("default")),
                 ("min_pages", pc.get("min")), ("max_pages", pc.get("max")), ("density", cfg.get("density"))):
        if v:
            lines.append(f"{k}: {v}")
    lines += [f"question: {q}" for q in cfg.get("questions") or []]
    lines += [f"upstream: {u.get('name', '')} | {u.get('url', '')} | {u.get('license', '')}" for u in cfg.get("upstream") or []]
    if cfg.get("checked_at"):
        lines.append(f"checked_at: {cfg['checked_at']}")
    return "\n".join(lines + ["---", d.get("markdown", "")]) + "\n"


# ------------------------------------------------------------------------------------------------ table (4.3, 6.1)
def _config(row: Skill) -> dict:
    return json.loads(row.config_json or "{}")


def row_dict(row: Skill, full: bool = False) -> dict:
    cfg = _config(row)
    out = {"id": row.id, "name": row.name, "description": row.description, "category": row.category,
           "category_name": CATEGORIES.get(row.category, row.category or "未分类"), "scenarios": row.scenarios, "source": row.source,
           "version": row.version, "gen_mode": cfg.get("gen_mode"), "page_count": (cfg.get("page_count") or {}).get("default"),
           "updated_at": row.updated_at.isoformat() if row.updated_at else None}
    if full:
        out.update(config=cfg, markdown=row.markdown)
    return out


def list_all(db: Session) -> dict:
    rows = list(db.scalars(select(Skill).order_by(Skill.source, Skill.created_at, Skill.id)))
    cats = [{"id": k, "name": v} for k, v in CATEGORIES.items()]
    for r in rows:
        if r.category and r.category not in CATEGORIES and r.category not in [c["id"] for c in cats]:
            cats.append({"id": r.category, "name": r.category})
    return {"categories": cats, "skills": [row_dict(r) for r in rows]}


def sync_builtin(db: Session) -> None:
    """assets/skills/<id>.md -> rows with source = builtin (updated from the file, removed when the file is gone).
    Custom skills are never touched."""
    base = get_settings().builtin_skills_path
    files = {p.stem: p for p in sorted(base.glob("*.md")) if p.name not in SKIP_FILES} if base.exists() else {}
    for row in db.scalars(select(Skill).where(Skill.source == "builtin")):
        if row.id not in files:
            db.delete(row)
    for sid, p in files.items():
        d = parse_markdown(p.read_text(encoding="utf-8"))
        row = db.get(Skill, sid)
        if row is not None and row.source != "builtin":
            continue  # a custom skill with the same id keeps its own content
        row = row or Skill(id=sid, source="builtin", created_at=now())
        row.name, row.description, row.category, row.scenarios = d["name"] or sid, d["description"], d["category"], d["scenarios"]
        row.version, row.markdown, row.config_json = d["version"], d["markdown"], json.dumps(d["config"], ensure_ascii=False)
        db.merge(row)
    db.commit()


def _fields(data: dict) -> dict:
    """API body (flat) -> skill fields."""
    def num(k):
        return _int(data.get(k)) if data.get(k) not in (None, "") else None
    return {"name": (data.get("name") or "").strip(), "description": (data.get("description") or "").strip(),
            "category": (data.get("category") or "").strip(), "scenarios": (data.get("scenarios") or "").strip(),
            "markdown": (data.get("markdown") or "").strip(),
            "config": {"gen_mode": data.get("gen_mode") or None, "template_id": data.get("template_id") or None,
                       "page_count": {"default": num("page_count"), "min": num("min_pages"), "max": num("max_pages")},
                       "questions": [q.strip() for q in data.get("questions") or [] if q and q.strip()],
                       "upstream": data.get("upstream") or [], "checked_at": data.get("checked_at") or None,
                       "density": "sparse" if data.get("density") == "sparse" else None}}


def get(db: Session, sid: str) -> Skill | None:
    return db.get(Skill, sid)


def create(db: Session, data: dict) -> Skill:
    d = _fields(data)
    errs = validate(d)
    if errs:
        raise SkillError("；".join(errs))
    row = Skill(id=new_id(), source="custom", version=1, name=d["name"], description=d["description"], category=d["category"],
                scenarios=d["scenarios"], markdown=d["markdown"], config_json=json.dumps(d["config"], ensure_ascii=False))
    db.add(row)
    db.commit()
    return row


def update(db: Session, row: Skill, data: dict) -> Skill:
    d = _fields(data)
    errs = validate(d)
    if errs:
        raise SkillError("；".join(errs))
    row.name, row.description, row.category, row.scenarios, row.markdown = d["name"], d["description"], d["category"], d["scenarios"], d["markdown"]
    row.config_json = json.dumps(d["config"], ensure_ascii=False)
    row.version += 1
    db.commit()
    return row


def copy(db: Session, row: Skill) -> Skill:
    suffix = "（副本）"
    new = Skill(id=new_id(), source="custom", version=1, name=row.name[:LIMITS["name"] - len(suffix)] + suffix, description=row.description,
                category=row.category, scenarios=row.scenarios, markdown=row.markdown, config_json=row.config_json)
    db.add(new)
    db.commit()
    return new


# ------------------------------------------------------------------------------------------------ snapshot, notes (6.2–6.6)
def snapshot(row: Skill) -> dict:
    return {"id": row.id, "name": row.name, "version": row.version, "source": row.source, "category": row.category,
            "description": row.description, "scenarios": row.scenarios, "config": _config(row), "markdown": row.markdown}


def section(markdown: str, name: str) -> str:
    m = re.search(rf"^#{{1,3}}\s*{re.escape(name)}\s*\n(.*?)(?=^#{{1,3}}\s|\Z)", markdown or "", re.S | re.M)
    return m.group(1).strip() if m else ""


def design_notes(snap: dict | None) -> str:
    """The "视觉规则" section without Markdown marks, at most 600 characters ("" without the section)."""
    t = section((snap or {}).get("markdown", ""), "视觉规则")
    if not t:
        return ""
    t = re.sub(r"[*`]", "", t)
    t = re.sub(r"^\s*(?:[#>]+|[-+]|\d+[.、])\s*", "", t, flags=re.M)
    t = re.sub(r"\n{2,}", "\n", t).strip()
    return t[:NOTES_CHARS]


def is_sparse(snap: dict | None) -> bool:
    return ((snap or {}).get("config") or {}).get("density") == "sparse"


TIDY_INSTRUCTIONS = (
    "把用户给的一段 PPT 技能规则整理成标准格式。输出 Markdown 正文，只包含这 7 个二级标题，按顺序："
    + "、".join(f"## {s}" for s in SECTIONS) + "。"
    "只重新组织和精简原文，不添加原文没有的规则；原文里运行脚本、安装依赖、命令行、读写文件的步骤去掉；"
    "原文提到的来源、作者、许可保留在“方法来源与许可”里，没有就写“用户提供”。原文没有对应内容的节写“（原文没有）”。"
    "不要输出头部（---）和代码块，不要解释。")


def tidy(markdown: str) -> str:
    """One model call: the rule text rearranged into the 7 standard sections (nothing saved)."""
    from .openai_client import plain
    return plain(TIDY_INSTRUCTIONS, markdown[:LIMITS["markdown"]], effort="low")


# ------------------------------------------------------------------------------------------------ save a deck as a skill (8.2)
DRAFT_INSTRUCTIONS = (
    "根据一份已经做好的 PPT 的要求、大纲和成品结构，写一份可以复用的“技能”：以后做同一类 PPT 时照这个方法做。"
    "只写方法，不写这份 PPT 的内容：不出现它的具体事实、人名、机构名、产品名、地名和数字（可以写“一个关键数字”“主要竞争对手”这类泛称）。"
    "markdown 按顺序只包含这 7 个二级标题：" + "、".join(f"## {s}" for s in SECTIONS) + "。"
    "“页面结构”写有哪些页、什么顺序、每页回答什么问题，点名的页面给一个固定的名称，标题写成“名称：结论”；"
    "“内容规则”写每页最多几条、每条多长、导语和结论条用在哪些页上；“视觉规则”写配色、字体和版面气质，只用一种底色；"
    "“检查清单”写 6–8 条能数出来的项目；“方法来源与许可”写“由用户的一份 PPT 整理而来”。"
    "questions 最多 3 个开工前要问的问题。category 从 work、business、academic、teaching、style 里选最接近的一个。"
    "name 不超过 20 个字，description 一句话，scenarios 列 2–4 个适用场景。")
DRAFT_SCHEMA = {"type": "object", "additionalProperties": False,
                "required": ["name", "description", "category", "scenarios", "gen_mode", "page_count", "questions", "markdown"],
                "properties": {"name": {"type": "string"}, "description": {"type": "string"}, "category": {"type": "string"},
                               "scenarios": {"type": "string"}, "gen_mode": {"type": "string", "enum": ["template", "html", ""]},
                               "page_count": {"type": "integer"}, "questions": {"type": "array", "items": {"type": "string"}},
                               "markdown": {"type": "string"}}}


def draft_material(db: Session, conv) -> dict:
    """What the draft call sees (8.2): requirements, outline structure, deck structure, skill name; no page text, no files."""
    from ..agent.context import deck_json
    from ..models import Conversation
    from .templates import load_template
    outline = Conversation.loads(conv.outline_json) or {}
    deck = deck_json(db, conv.deck_id) or {}
    req = {k: v for k, v in (Conversation.loads(conv.requirements_json) or {}).items() if k != "style_hint"}
    layouts: dict[str, int] = {}
    for s in deck.get("slides", []):
        layouts[s["layout"]] = layouts.get(s["layout"], 0) + 1
    mode = deck.get("gen_mode") or conv.gen_mode or "template"
    skill = Conversation.loads(conv.skill_json)
    return {"requirements": req,
            "outline": {"title": outline.get("title", ""), "audience": outline.get("audience", ""), "goal": outline.get("goal", ""),
                        "storyline": outline.get("storyline", ""),
                        "sections": [{"title": sec.get("title", ""), "slides": [{"layout": sl.get("layout"), "title": sl.get("title", "")}
                                                                                for sl in sec.get("slides") or []]}
                                     for sec in outline.get("sections") or []]},
            "deck": {"pages": len(deck.get("slides", [])), "gen_mode": mode,
                     "template": None if mode == "html" else load_template(deck.get("template_id")).get("name"),
                     "style": (deck.get("style") or {}).get("brief", ""), "layouts": layouts,
                     "slides": [{"layout": s["layout"], "title": (s.get("content") or {}).get("title") or (s.get("content") or {}).get("statement", "")}
                                for s in deck.get("slides", [])]},
            "skill": skill.get("name") if skill else None}


def draft(db: Session, conv) -> dict:
    """One model call: a skill draft (the 4.2 fields) made from a finished deck; nothing saved."""
    from .openai_client import structured
    d = structured(DRAFT_INSTRUCTIONS, json.dumps(draft_material(db, conv), ensure_ascii=False), "skill_draft", DRAFT_SCHEMA, effort="medium")
    pc = d.get("page_count") or None
    return {"name": d["name"].strip()[:LIMITS["name"]], "description": d["description"].strip()[:LIMITS["description"]],
            "category": d["category"] if d["category"] in CATEGORIES else "", "scenarios": d["scenarios"].strip()[:LIMITS["scenarios"]],
            "markdown": d["markdown"].strip()[:LIMITS["markdown"]],
            "config": {"gen_mode": d["gen_mode"] or None, "template_id": None,
                       "page_count": {"default": pc if pc and PAGES[0] <= pc <= PAGES[1] else None, "min": None, "max": None},
                       "questions": [q.strip()[:LIMITS["question"]] for q in d["questions"] if q.strip()][:MAX_QUESTIONS],
                       "upstream": [], "checked_at": None, "density": None}}
