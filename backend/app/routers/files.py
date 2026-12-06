import re

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, UploadFile
from sqlalchemy.orm import Session

from ..config import get_settings
from ..db import get_db
from ..errors import UserFacingError
from ..models import Conversation, File, new_id
from ..services.assets import guess_mime
from ..services.files import file_dict, process_file
from ..services.parsing import MAX_BYTES, check_supported

router = APIRouter(tags=["files"])


@router.post("/api/files")
async def upload_loose(file: UploadFile, background: BackgroundTasks, db: Session = Depends(get_db)):
    """Upload not tied to a conversation (template workshop reference images)."""
    return await upload(None, file, background, db)


@router.post("/api/conversations/{conv_id}/files")
async def upload(conv_id: str | None, file: UploadFile, background: BackgroundTasks, db: Session = Depends(get_db)):
    if conv_id is not None and db.get(Conversation, conv_id) is None:
        raise HTTPException(404, "对话不存在")
    name = file.filename or "file"
    try:
        kind = check_supported(name)
    except UserFacingError as e:
        raise HTTPException(400, e.message) from e
    data = await file.read(MAX_BYTES + 1)
    if len(data) > MAX_BYTES:
        raise HTTPException(400, "单个文件不能超过 50 MB。")
    if not data:
        raise HTTPException(400, "文件是空的。")
    fid = new_id()
    d = get_settings().data_path / "uploads" / (conv_id or "_loose")
    d.mkdir(parents=True, exist_ok=True)
    safe = re.sub(r'[\\/:*?"<>|\s]+', "_", name)[-80:]
    path = d / f"{fid}_{safe}"
    path.write_bytes(data)
    f = File(id=fid, conversation_id=conv_id, name=name, mime=file.content_type or guess_mime(name), size=len(data),
             path=str(path), kind=kind, status="parsing")
    db.add(f)
    db.commit()
    background.add_task(process_file, fid)
    return file_dict(f)


@router.get("/api/files/{file_id}")
def get_file(file_id: str, db: Session = Depends(get_db)):
    f = db.get(File, file_id)
    if f is None:
        raise HTTPException(404, "文件不存在")
    return file_dict(f)


@router.get("/api/conversations/{conv_id}/files")
def list_files(conv_id: str, db: Session = Depends(get_db)):
    from sqlalchemy import select
    return [file_dict(f) for f in db.scalars(select(File).where(File.conversation_id == conv_id).order_by(File.created_at))]
