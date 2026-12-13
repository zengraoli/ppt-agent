from fastapi import APIRouter, Depends, HTTPException, UploadFile
from sqlalchemy.orm import Session

from ..db import get_db
from ..services.assets import asset_url, save_asset

router = APIRouter(prefix="/api/assets", tags=["assets"])


@router.post("")
async def upload_asset(file: UploadFile, db: Session = Depends(get_db)):
    data = await file.read(20 * 1024 * 1024 + 1)
    if len(data) > 20 * 1024 * 1024:
        raise HTTPException(400, "图片不能超过 20 MB")
    try:
        a = save_asset(db, data, "upload", source={"name": file.filename})
    except Exception as e:  # noqa: BLE001
        raise HTTPException(400, "无法识别的图片格式") from e
    return {"asset_id": a.id, "url": asset_url(a), "width": a.width, "height": a.height}
