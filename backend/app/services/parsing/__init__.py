"""Parse uploaded documents into plain text / Markdown (task doc section 13)."""
import codecs
import csv
import io
from pathlib import Path

from charset_normalizer import from_bytes

from ...errors import UserFacingError

DOC_EXT = {".pdf", ".docx", ".pptx", ".xlsx", ".csv", ".md", ".markdown", ".txt"}
IMG_EXT = {".png", ".jpg", ".jpeg"}
OLD_FORMATS = {".doc": "Word 97-2003 (.doc)", ".ppt": "PowerPoint 97-2003 (.ppt)", ".xls": "Excel 97-2003 (.xls)"}
MAX_ROWS = 200
MAX_BYTES = 50 * 1024 * 1024


def check_supported(name: str) -> str:
    ext = Path(name).suffix.lower()
    if ext in OLD_FORMATS:
        raise UserFacingError(f"不支持老格式 {OLD_FORMATS[ext]}，请在 Office / WPS 里另存为新格式（.docx / .pptx / .xlsx）后再上传。",
                              "unsupported", retryable=False)
    if ext not in DOC_EXT | IMG_EXT:
        raise UserFacingError(f"不支持的文件类型 {ext or '（无扩展名）'}。支持 PDF、Word、PPT、Excel、CSV、Markdown、TXT、PNG、JPG。",
                              "unsupported", retryable=False)
    return "image" if ext in IMG_EXT else "document"


def decode_text(data: bytes) -> str:
    if data.startswith((codecs.BOM_UTF16_LE, codecs.BOM_UTF16_BE)):
        return data.decode("utf-16")
    for enc in ("utf-8-sig", "gb18030"):
        try:
            return data.decode(enc)
        except UnicodeDecodeError:
            pass
    best = from_bytes(data).best()
    return str(best) if best else data.decode("utf-8", errors="replace")


def _md_table(rows: list[list]) -> str:
    rows = [["" if v is None else str(v).replace("\n", " ").replace("|", "\\|") for v in r] for r in rows]
    rows = [r for r in rows if any(c.strip() for c in r)]
    if not rows:
        return "（空表）"
    width = max(len(r) for r in rows)
    rows = [r + [""] * (width - len(r)) for r in rows]
    body = rows[1:MAX_ROWS + 1]
    out = ["| " + " | ".join(rows[0]) + " |", "|" + "---|" * width] + ["| " + " | ".join(r) + " |" for r in body]
    if len(rows) > MAX_ROWS + 1:
        out.append(f"\n（表格共 {len(rows) - 1} 行，只保留前 {MAX_ROWS} 行）")
    return "\n".join(out)


def parse_pdf(path: Path) -> str:
    from pypdf import PdfReader
    pages = []
    for i, page in enumerate(PdfReader(str(path)).pages, 1):
        t = (page.extract_text() or "").strip()
        if t:
            pages.append(f"## 第 {i} 页\n{t}")
    if not pages:
        raise UserFacingError("这个 PDF 没有文字层（可能是扫描件），无法读取文字。可以把关键页截图后作为图片上传。", "no_text", False)
    return "\n\n".join(pages)


def parse_docx(path: Path) -> str:
    import docx
    from docx.table import Table
    from docx.text.paragraph import Paragraph
    d = docx.Document(str(path))
    out = []
    for child in d.element.body.iterchildren():
        tag = child.tag.rsplit("}", 1)[-1]
        if tag == "p":
            p = Paragraph(child, d)
            text = p.text.strip()
            if not text:
                continue
            style = (p.style.name or "").lower() if p.style is not None else ""
            level = None
            if style.startswith(("heading", "标题")):
                digits = "".join(ch for ch in style if ch.isdigit())
                level = int(digits) if digits else 1
            elif style == "title":
                level = 1
            out.append(("#" * min(level, 6) + " " + text) if level else text)
        elif tag == "tbl":
            out.append(_md_table([[c.text for c in r.cells] for r in Table(child, d).rows]))
    return "\n\n".join(out)


def parse_pptx(path: Path) -> str:
    from pptx import Presentation
    out = []
    for i, slide in enumerate(Presentation(str(path)).slides, 1):
        title_shape = slide.shapes.title
        title = title_shape.text_frame.text.strip() if title_shape is not None else ""
        texts = []
        for shp in slide.shapes:
            if title_shape is not None and shp.shape_id == title_shape.shape_id:
                continue
            if shp.has_text_frame and shp.text_frame.text.strip():
                texts.append(shp.text_frame.text.strip())
            elif getattr(shp, "has_table", False):
                texts.append(_md_table([[c.text for c in r.cells] for r in shp.table.rows]))
        block = f"## 第 {i} 页" + (f"：{title}" if title else "") + ("\n" + "\n".join(texts) if texts else "")
        if slide.has_notes_slide and slide.notes_slide.notes_text_frame.text.strip():
            block += f"\n（备注）{slide.notes_slide.notes_text_frame.text.strip()}"
        out.append(block)
    return "\n\n".join(out)


def parse_xlsx(path: Path) -> str:
    import openpyxl
    wb = openpyxl.load_workbook(str(path), read_only=True, data_only=True)
    out = []
    for ws in wb.worksheets:
        rows = []
        for r in ws.iter_rows(values_only=True):
            rows.append(list(r))
            if len(rows) > MAX_ROWS + 1:
                break
        table = _md_table(rows)
        total = ws.max_row or 0
        if total > MAX_ROWS + 1 and "只保留" not in table:
            table += f"\n\n（表格共约 {total - 1} 行，只保留前 {MAX_ROWS} 行）"
        out.append(f"## 工作表：{ws.title}\n{table}")
    wb.close()
    return "\n\n".join(out)


def parse_csv(path: Path) -> str:
    text = decode_text(path.read_bytes())
    try:
        dialect = csv.Sniffer().sniff(text[:4096])
    except csv.Error:
        dialect = csv.excel
    return _md_table(list(csv.reader(io.StringIO(text), dialect)))


PARSERS = {".pdf": parse_pdf, ".docx": parse_docx, ".pptx": parse_pptx, ".xlsx": parse_xlsx, ".csv": parse_csv}


def parse_document(path: Path) -> str:
    fn = PARSERS.get(path.suffix.lower())
    if fn is None:
        return decode_text(path.read_bytes())
    try:
        return fn(path)
    except UserFacingError:
        raise
    except Exception as e:
        raise UserFacingError(f"文件解析失败（{type(e).__name__}），文件可能已损坏或被加密。", "parse_failed", False) from e
