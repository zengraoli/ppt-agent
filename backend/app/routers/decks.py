import tempfile
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session
from starlette.background import BackgroundTask

from ..db import get_db
from ..services import deck_ops
from ..services.assets import resolve_src
from ..services.fonts import font_files

router = APIRouter(prefix="/api/decks", tags=["decks"])


def _current(db: Session, deck_id: str):
    try:
        return deck_ops.current(db, deck_id)
    except KeyError:
        raise HTTPException(404, "PPT 不存在") from None


@router.get("/{deck_id}")
def get_deck(deck_id: str, db: Session = Depends(get_db)):
    _, v, deck = _current(db, deck_id)
    return {**deck, "version_id": v.id, "version_seq": v.seq}


@router.put("/{deck_id}")
def put_deck(deck_id: str, deck: dict, db: Session = Depends(get_db)):
    _current(db, deck_id)
    if not isinstance(deck.get("slides"), list):
        raise HTTPException(400, "数据格式不对")
    deck.pop("version_id", None)
    deck.pop("version_seq", None)
    v = deck_ops.save_manual(db, deck_id, deck)
    return {"version_id": v.id, "version_seq": v.seq}


@router.get("/{deck_id}/versions")
def versions(deck_id: str, db: Session = Depends(get_db)):
    _current(db, deck_id)
    return deck_ops.list_versions(db, deck_id)


@router.get("/{deck_id}/versions/{vid}")
def version(deck_id: str, vid: str, db: Session = Depends(get_db)):
    try:
        return deck_ops.get_version(db, deck_id, vid)
    except KeyError:
        raise HTTPException(404, "版本不存在") from None


@router.post("/{deck_id}/versions/{vid}/restore")
def restore(deck_id: str, vid: str, db: Session = Depends(get_db)):
    try:
        v = deck_ops.restore(db, deck_id, vid)
    except KeyError:
        raise HTTPException(404, "版本不存在") from None
    return {"version_id": v.id, "version_seq": v.seq}


@router.get("/{deck_id}/export.pptx")
def export_pptx(deck_id: str, embed_fonts: int = 0, db: Session = Depends(get_db)):
    from ..services.pptx_export import export_deck
    _, _, deck = _current(db, deck_id)
    tmp = Path(tempfile.mkdtemp()) / "deck.pptx"
    export_deck(deck, tmp, resolve_src, embed=bool(embed_fonts), font_files=font_files)
    name = (deck.get("title") or "presentation").strip().replace("/", "_")[:60] + ".pptx"
    return FileResponse(tmp, filename=name, media_type="application/vnd.openxmlformats-officedocument.presentationml.presentation",
                        background=BackgroundTask(lambda: tmp.unlink(missing_ok=True)))


PLACEHOLDER = {
    "cover": {"title": "标题", "subtitle": "副标题"},
    "toc": {"title": "目录", "points": ["第一部分", "第二部分", "第三部分"]},
    "section": {"title": "章节标题", "subtitle": "一句说明"},
    "bullets": {"title": "标题", "points": ["要点一", "要点二", "要点三"]},
    "cards": {"title": "标题", "items": [{"title": "小标题", "text": "说明文字"}] * 3},
    "image_text": {"title": "标题", "points": ["要点一", "要点二"], "image_side": "right"},
    "big_image": {"title": "标题", "caption": "图片说明"},
    "statement": {"statement": "一句话结论"},
    "end": {"title": "谢谢"},
    "flow": {"title": "标题", "steps": [{"title": "第一步", "text": "说明文字"}, {"title": "第二步", "text": "说明文字"},
                                       {"title": "第三步", "text": "说明文字"}]},
    "timeline": {"title": "标题", "steps": [{"label": "阶段一", "title": "事件", "text": "说明文字"},
                                           {"label": "阶段二", "title": "事件", "text": "说明文字"},
                                           {"label": "阶段三", "title": "事件", "text": "说明文字"}]},
    "table": {"title": "标题", "table": {"columns": ["项目", "列一", "列二"], "rows": [["第一行", "内容", "内容"], ["第二行", "内容", "内容"]]}},
    "compare": {"title": "标题", "columns": [{"title": "左栏", "items": [{"title": "小标题", "text": "说明"}] * 2},
                                            {"title": "右栏", "items": [{"title": "小标题", "text": "说明"}] * 2}]},
    "phases": {"title": "标题", "steps": [{"label": "阶段一", "title": "名称", "points": ["要点", "要点"]},
                                         {"label": "阶段二", "title": "名称", "points": ["要点", "要点"]},
                                         {"label": "阶段三", "title": "名称", "points": ["要点", "要点"]}]},
    "icon_cards": {"title": "标题", "items": [{"title": "小标题", "text": "说明文字", "icon": "lightbulb"},
                                             {"title": "小标题", "text": "说明文字", "icon": "target"},
                                             {"title": "小标题", "text": "说明文字", "icon": "rocket"}]},
    "stats": {"title": "标题", "stats": [{"value": "100", "label": "指标", "text": "一句解释"},
                                        {"value": "50%", "label": "指标", "text": "一句解释"}, {"value": "3", "label": "指标", "text": "一句解释"}]},
}


def placeholder_asset(db: Session) -> str:
    import io
    from PIL import Image
    from ..models import Asset
    from ..services.assets import save_asset
    row = db.query(Asset).filter(Asset.kind == "placeholder").first()
    if row:
        return row.id
    buf = io.BytesIO()
    Image.new("RGB", (1600, 900), "#D9DED9").save(buf, "PNG")
    return save_asset(db, buf.getvalue(), "placeholder").id


@router.post("/{deck_id}/layout")
def layout_placeholder(deck_id: str, body: dict, db: Session = Depends(get_db)):
    """Lay out a new page with placeholder content (manual "add page"). Not saved; the client inserts it."""
    from ..agent.tools_deck import images_for
    from ..layout.engine import layout_slide
    from ..services.templates import load_template
    _, _, deck = _current(db, deck_id)
    lay = body.get("layout", "bullets")
    content = {"layout": lay, **PLACEHOLDER.get(lay, PLACEHOLDER["bullets"]), "notes": ""}
    if lay in ("image_text", "big_image"):
        content["image"] = {"asset_id": placeholder_asset(db)}

    class _Ctx:
        pass
    c = _Ctx()
    c.db = db
    return layout_slide(content, load_template(deck.get("template_id")), deck["theme"], images_for(c, [content]))
