"""Showcase API (v0.3.2 task doc 9)."""
import tempfile
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel
from sqlalchemy.orm import Session
from starlette.background import BackgroundTask

from ..db import get_db
from ..services import showcase as sc

router = APIRouter(prefix="/api/showcase", tags=["showcase"])


class CollectIn(BaseModel):
    deck_id: str
    title: str | None = None


@router.get("")
def list_showcase():
    return sc.list_all()


@router.get("/{sid}")
def get_showcase(sid: str):
    r = sc.deck_of(sid)
    if r is None:
        raise HTTPException(404, "示例不存在")
    demo, deck = r
    return {"demo": demo, "deck": deck}


@router.post("")
def collect(body: CollectIn, db: Session = Depends(get_db)):
    try:
        return sc.collect(db, body.deck_id, body.title)
    except sc.ShowcaseError as e:
        raise HTTPException(404, str(e)) from None


@router.delete("/{sid}")
def delete(sid: str):
    try:
        sc.delete(sid)
    except KeyError:
        raise HTTPException(404, "示例不存在") from None
    except PermissionError:
        raise HTTPException(403, "随产品发布的示例不能删除") from None
    return {"ok": True}


@router.get("/{sid}/export.pptx")
def export(sid: str):
    from ..services.assets import resolve_src
    from ..services.fonts import font_files
    from ..services.pptx_export import export_deck
    r = sc.deck_of(sid)
    if r is None:
        raise HTTPException(404, "示例不存在")
    deck = r[1]
    tmp = Path(tempfile.mkdtemp()) / "deck.pptx"
    export_deck(deck, tmp, resolve_src, embed=False, font_files=font_files)
    name = (deck.get("title") or "presentation").strip().replace("/", "_")[:60] + ".pptx"
    return FileResponse(tmp, filename=name, media_type="application/vnd.openxmlformats-officedocument.presentationml.presentation",
                        background=BackgroundTask(lambda: tmp.unlink(missing_ok=True)))
