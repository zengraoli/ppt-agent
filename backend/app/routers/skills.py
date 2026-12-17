"""Skill library API (v0.3.2 task doc 6.1)."""
from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel
from sqlalchemy.orm import Session

from ..db import get_db
from ..services import skills as sk

router = APIRouter(prefix="/api/skills", tags=["skills"])
MAX_UPLOAD = 1024 * 1024


class SkillIn(BaseModel):
    name: str = ""
    description: str = ""
    category: str = ""
    scenarios: str = ""
    markdown: str = ""
    gen_mode: str | None = None
    template_id: str | None = None
    page_count: int | None = None
    min_pages: int | None = None
    max_pages: int | None = None
    questions: list[str] = []
    density: str | None = None
    upstream: list[dict] = []
    checked_at: str | None = None


class TidyIn(BaseModel):
    markdown: str


def _detail(db: Session, row) -> dict:
    return {**sk.row_dict(row, full=True), "demos": demos_of(row.id)}


def demos_of(skill_id: str) -> list[dict]:
    """Showcase entries made with this skill (filled in by the showcase service, v0.3.2 Phase 5)."""
    try:
        from ..services import showcase
    except ImportError:
        return []
    return showcase.made_with(skill_id)


@router.get("")
def list_skills(db: Session = Depends(get_db)):
    return sk.list_all(db)


@router.post("/parse")
async def parse(request: Request):
    """One uploaded .md (≤ 1 MB): parsed fields, problems and the lines that ask to run things. Nothing is saved."""
    form = await request.form()
    up = form.get("file")
    if up is None or not getattr(up, "filename", None):
        raise HTTPException(400, "请选择一个 Markdown 文件")
    if not up.filename.lower().endswith((".md", ".markdown", ".txt")):
        raise HTTPException(400, "只能上传单个 Markdown 文件（.md）")
    data = await up.read(MAX_UPLOAD + 1)
    if len(data) > MAX_UPLOAD:
        raise HTTPException(400, "文件不能超过 1 MB")
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError:
        raise HTTPException(400, "文件不是 UTF-8 编码的文本") from None
    d = sk.parse_markdown(text)
    if not d["name"]:
        d["name"] = up.filename.rsplit(".", 1)[0][:sk.LIMITS["name"]]
    warnings = sk.script_warnings(d["markdown"])
    return {"skill": d, "problems": sk.validate(d), "warnings": warnings,
            "warning_text": "这些内容不会执行：技能的规则只当文字交给模型参考。" if warnings else ""}


@router.post("/tidy")
def tidy(body: TidyIn):
    if not body.markdown.strip():
        raise HTTPException(400, "规则正文是空的")
    try:
        return {"markdown": sk.tidy(body.markdown)}
    except Exception as e:  # noqa: BLE001
        from ..errors import describe_exception
        raise HTTPException(502, describe_exception(e).message) from None


@router.get("/{sid}")
def get_skill(sid: str, db: Session = Depends(get_db)):
    row = sk.get(db, sid)
    if row is None:
        raise HTTPException(404, "技能不存在")
    return _detail(db, row)


@router.post("")
def create_skill(body: SkillIn, db: Session = Depends(get_db)):
    try:
        return _detail(db, sk.create(db, body.model_dump()))
    except sk.SkillError as e:
        raise HTTPException(400, str(e)) from None


@router.put("/{sid}")
def update_skill(sid: str, body: SkillIn, db: Session = Depends(get_db)):
    row = sk.get(db, sid)
    if row is None:
        raise HTTPException(404, "技能不存在")
    if row.source == "builtin":
        raise HTTPException(403, "内置技能不能修改，可以复制后修改")
    try:
        return _detail(db, sk.update(db, row, body.model_dump()))
    except sk.SkillError as e:
        raise HTTPException(400, str(e)) from None


@router.delete("/{sid}")
def delete_skill(sid: str, db: Session = Depends(get_db)):
    row = sk.get(db, sid)
    if row is None:
        raise HTTPException(404, "技能不存在")
    if row.source == "builtin":
        raise HTTPException(403, "内置技能不能删除")
    db.delete(row)
    db.commit()
    return {"ok": True}


@router.post("/{sid}/copy")
def copy_skill(sid: str, db: Session = Depends(get_db)):
    row = sk.get(db, sid)
    if row is None:
        raise HTTPException(404, "技能不存在")
    return _detail(db, sk.copy(db, row))
