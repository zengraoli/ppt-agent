"""Files handed to the model as images / PDF pages (read_file with as="pages", create_template with a PDF reference).

Tool results only store a reference ({"file_id", "kind", "pages"}); the bytes are re-read when the input is built, and
only for the current turn (older turns get a one-line note, the agent can read again)."""
import base64
import io
import re
from pathlib import Path

from PIL import Image

from ..models import File

MAX_PDF_PAGES = 100            # per request (Responses API limit for PDF input)
MAX_PDF_BYTES = 30 * 1024 * 1024
IMAGE_SIDE = 1600


class PartError(ValueError):
    """User/agent facing reason (Chinese)."""


def is_pdf(f: File) -> bool:
    return f.name.lower().endswith(".pdf")


def pdf_page_count(path: Path) -> int:
    from pypdf import PdfReader
    return len(PdfReader(str(path)).pages)


def parse_pages(spec: str | None, total: int) -> list[int]:
    """"1-3,7" -> [1, 2, 3, 7] (1-based, clipped to the document). Empty -> all pages."""
    if not spec or not str(spec).strip():
        return list(range(1, total + 1))
    pages: list[int] = []
    for part in re.split(r"[,，、\s]+", str(spec).strip()):
        if not part:
            continue
        m = re.fullmatch(r"(\d+)\s*[-–~到]\s*(\d+)", part)
        if m:
            a, b = int(m.group(1)), int(m.group(2))
            pages += list(range(min(a, b), max(a, b) + 1))
        elif part.isdigit():
            pages.append(int(part))
        else:
            raise PartError(f"页码写法看不懂：{part}（例如 1-3,7）")
    out = sorted({p for p in pages if 1 <= p <= total})
    if not out:
        raise PartError(f"没有这些页：这个 PDF 共 {total} 页")
    return out


def pdf_subset(path: Path, pages: list[int]) -> bytes:
    from pypdf import PdfReader, PdfWriter
    reader = PdfReader(str(path))
    w = PdfWriter()
    for p in pages:
        w.add_page(reader.pages[p - 1])
    buf = io.BytesIO()
    w.write(buf)
    return buf.getvalue()


def render_pages(path: Path, pages: list[int], width: int = 1600) -> list[bytes]:
    """PNG renders of PDF pages (pypdfium2)."""
    import pypdfium2 as pdfium
    doc = pdfium.PdfDocument(str(path))
    try:
        out = []
        for p in pages:
            page = doc[p - 1]
            scale = width / max(1.0, page.get_width())
            im = page.render(scale=scale).to_pil().convert("RGB")
            buf = io.BytesIO()
            im.save(buf, "PNG")
            out.append(buf.getvalue())
            page.close()
        return out
    finally:
        doc.close()


def image_data_url(path: Path, side: int = IMAGE_SIDE) -> str:
    im = Image.open(path).convert("RGB")
    im.thumbnail((side, side))
    buf = io.BytesIO()
    im.save(buf, "JPEG", quality=88)
    return "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode()


def check_pdf_pages(pages: list[int], data: bytes) -> None:
    if len(pages) > MAX_PDF_PAGES:
        raise PartError(f"一次最多看 {MAX_PDF_PAGES} 页，现在 {len(pages)} 页；请分几次读（pages 参数）")
    if len(data) > MAX_PDF_BYTES:
        raise PartError(f"这些页有 {len(data) // 1024 // 1024} MB，超过一次 30 MB 的上限；请少读几页")


def parts_for(db, refs: list[dict]) -> list[dict]:
    """Model input parts for stored references; files that disappeared are skipped."""
    out: list[dict] = []
    for ref in refs or []:
        f = db.get(File, ref.get("file_id", ""))
        if f is None or not Path(f.path).exists():
            continue
        if ref.get("kind") == "image":
            out.append({"type": "input_image", "image_url": image_data_url(Path(f.path))})
        elif ref.get("kind") == "pdf":
            data = pdf_subset(Path(f.path), ref["pages"])
            out.append({"type": "input_file", "filename": f.name,
                        "file_data": "data:application/pdf;base64," + base64.b64encode(data).decode()})
    return out


def describe(refs: list[dict]) -> str:
    """One-line note that replaces attachments in older turns."""
    bits = []
    for ref in refs or []:
        if ref.get("kind") == "image":
            bits.append(f"图片 file_id={ref.get('file_id')}")
        elif ref.get("kind") == "pdf":
            ps = ref.get("pages") or []
            rng = f"第 {ps[0]}–{ps[-1]} 页" if len(ps) > 1 and ps == list(range(ps[0], ps[-1] + 1)) else "第 " + "、".join(map(str, ps)) + " 页"
            bits.append(f"PDF file_id={ref.get('file_id')} {rng}")
    return "（之前看过：" + "；".join(bits) + "。内容没有保留在历史里，需要时重新调用 read_file）" if bits else ""
