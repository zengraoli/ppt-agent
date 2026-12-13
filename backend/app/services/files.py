"""Uploaded file processing: parse documents, summarise, describe images."""
import io
import json
import logging
from pathlib import Path

from PIL import Image

from ..db import SessionLocal
from ..errors import UserFacingError, describe_exception
from ..models import File
from .assets import asset_url, save_asset
from .parsing import parse_document

log = logging.getLogger(__name__)
SUMMARY_DIRECT_CHARS = 1500

IMAGE_SCHEMA = {
    "type": "object", "additionalProperties": False, "required": ["description", "role"],
    "properties": {
        "description": {"type": "string", "description": "一句话中文描述，不超过 60 字"},
        "role": {"type": "string", "enum": ["illustration", "content", "template_ref", "unknown"]},
    },
}


def summarize(text: str, name: str) -> str:
    if len(text) <= SUMMARY_DIRECT_CHARS:
        return text
    from .openai_client import plain
    head = text[:60000]
    return plain("你是资料整理助手。用中文给出文档摘要，不超过 800 字：主题、结构（章节）、关键事实和数据。只输出摘要。",
                 f"文件名：{name}\n\n{head}")[:1200]


def describe_image(data: bytes) -> dict:
    from .openai_client import image_url, structured
    im = Image.open(io.BytesIO(data)).convert("RGB")
    im.thumbnail((1024, 1024))
    buf = io.BytesIO()
    im.save(buf, "JPEG", quality=85)
    return structured(
        "判断用户上传的图片在做 PPT 时的用途：illustration=可直接放进 PPT 的配图（照片、插画、作品图）；"
        "content=内容资料（截图里的数据、表格、文字、图表，需要读取信息）；template_ref=PPT 页面或模板的截图，"
        "适合作为风格参考；unknown=判断不了。description 用一句话描述图片内容。",
        [{"type": "input_image", "image_url": image_url(buf.getvalue(), "image/jpeg")}], "image_info", IMAGE_SCHEMA)


def pdf_has_text(path: Path) -> bool:
    from pypdf import PdfReader
    try:
        return any((p.extract_text() or "").strip() for p in PdfReader(str(path)).pages)
    except Exception:  # noqa: BLE001  (broken file: let the normal parser report it)
        return True


def template_like(path: Path) -> int | None:
    """Page count when 40 % or more of the text boxes hold placeholder text (a template, not a document)."""
    from pptx import Presentation
    from .template_import import PLACEHOLDER_TEXT
    try:
        prs = Presentation(str(path))
    except Exception:  # noqa: BLE001
        return None
    boxes = hits = 0

    def walk(shapes):
        nonlocal boxes, hits
        for sh in shapes:
            if getattr(sh, "shapes", None) is not None and sh.shape_type == 6:  # group
                walk(sh.shapes)
            elif getattr(sh, "has_text_frame", False) and sh.has_text_frame and sh.text_frame.text.strip():
                boxes += 1
                hits += bool(PLACEHOLDER_TEXT.search(sh.text_frame.text))
    for slide in prs.slides:
        walk(slide.shapes)
    return len(prs.slides) if boxes and hits / boxes >= 0.4 else None


def process_file(file_id: str) -> None:
    """Runs in the background after upload."""
    db = SessionLocal()
    try:
        f = db.get(File, file_id)
        if f is None:
            return
        path = Path(f.path)
        meta = File.loads(f.meta_json) or {}
        try:
            if f.kind == "image":
                data = path.read_bytes()
                asset = save_asset(db, data, "upload", source={"file_id": f.id, "name": f.name})
                meta.update(width=asset.width, height=asset.height, asset_id=asset.id, url=asset_url(asset))
                info = describe_image(data)
                f.summary, f.role = info["description"], info["role"]
            elif path.suffix.lower() == ".pdf" and not pdf_has_text(path):
                # scans / design files exported as pictures: no text, but the pages can still be looked at
                from .file_parts import pdf_page_count
                n = pdf_page_count(path)
                meta.update(pages=n, chars=0)
                f.summary = f"这个 PDF 没有文字层（扫描件或图片导出的设计稿），共 {n} 页；用 read_file 的 as=pages 直接看页面。"
                f.role = "content"
            else:
                text = parse_document(path)
                if not text.strip():
                    raise UserFacingError("文件里没有读到文字。", "no_text", False)
                text_path = path.with_suffix(path.suffix + ".txt")
                text_path.write_text(text, encoding="utf-8")
                f.text_path = str(text_path)
                meta["chars"] = len(text)
                tpl_pages = template_like(path) if path.suffix.lower() == ".pptx" else None
                if tpl_pages:
                    f.summary, f.role = f"这是一个 PPT 模板文件，共 {tpl_pages} 页，文字大多是占位符。", "template_ref"
                    meta["template_pages"] = tpl_pages
                else:
                    f.summary = summarize(text, f.name)
                    f.role = "content"
            f.status = "ready"
        except Exception as e:  # noqa: BLE001
            err = describe_exception(e)
            log.warning("file %s failed: %s", file_id, err.message)
            meta["error"] = err.message
            f.status = "failed"
        f.meta_json = json.dumps(meta, ensure_ascii=False)
        db.commit()
    finally:
        db.close()


def file_dict(f: File) -> dict:
    meta = File.loads(f.meta_json) or {}
    return {"id": f.id, "name": f.name, "size": f.size, "mime": f.mime, "kind": f.kind, "role": f.role,
            "status": f.status, "summary": f.summary, "error": meta.get("error"), "url": meta.get("url"),
            "asset_id": meta.get("asset_id"), "width": meta.get("width"), "height": meta.get("height"),
            "chars": meta.get("chars")}


def read_text(f: File, offset: int = 0, limit: int = 6000) -> dict:
    if not f.text_path:
        return {"error": "这个文件没有可读取的文字"}
    text = Path(f.text_path).read_text(encoding="utf-8")
    chunk = text[offset:offset + limit]
    end = offset + len(chunk)
    return {"name": f.name, "offset": offset, "total_chars": len(text), "text": chunk,
            "next_offset": end if end < len(text) else None}
