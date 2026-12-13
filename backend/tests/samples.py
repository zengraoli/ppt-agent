"""Build small sample files of every supported type (no external fixtures needed)."""
import io
from pathlib import Path

from PIL import Image


def minimal_pdf(text: str) -> bytes:
    stream = f"BT /F1 24 Tf 72 720 Td ({text}) Tj ET".encode()
    objs = [b"<< /Type /Catalog /Pages 2 0 R >>", b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
            b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents 4 0 R /Resources << /Font << /F1 5 0 R >> >> >>",
            b"<< /Length %d >>\nstream\n" % len(stream) + stream + b"\nendstream",
            b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>"]
    out, offsets = io.BytesIO(), []
    out.write(b"%PDF-1.4\n")
    for i, o in enumerate(objs, 1):
        offsets.append(out.tell())
        out.write(b"%d 0 obj\n" % i + o + b"\nendobj\n")
    xref = out.tell()
    out.write(b"xref\n0 %d\n0000000000 65535 f \n" % (len(objs) + 1))
    for off in offsets:
        out.write(b"%010d 00000 n \n" % off)
    out.write(b"trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n" % (len(objs) + 1, xref))
    return out.getvalue()


def make_samples(d: Path) -> dict[str, Path]:
    import docx
    import openpyxl
    from pptx import Presentation
    d.mkdir(parents=True, exist_ok=True)
    files = {}
    p = d / "a.pdf"
    p.write_bytes(minimal_pdf("Floating Garden report"))
    files["pdf"] = p
    doc = docx.Document()
    doc.add_heading("浮游花园课程汇报", 1)
    doc.add_heading("一、项目背景", 2)
    doc.add_paragraph("用 p5.js 实现的生成艺术作品。")
    t = doc.add_table(rows=2, cols=2)
    t.cell(0, 0).text, t.cell(0, 1).text, t.cell(1, 0).text, t.cell(1, 1).text = "算法", "作用", "流场", "花粉飘动"
    files["docx"] = d / "b.docx"
    doc.save(files["docx"])
    prs = Presentation()
    s = prs.slides.add_slide(prs.slide_layouts[1])
    s.shapes.title.text = "第一页标题"
    s.placeholders[1].text = "要点一\n要点二"
    files["pptx"] = d / "c.pptx"
    prs.save(files["pptx"])
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.append(["月份", "销量"])
    for i in range(250):
        ws.append([f"M{i}", i * 10])
    files["xlsx"] = d / "d.xlsx"
    wb.save(files["xlsx"])
    files["csv"] = d / "e.csv"
    files["csv"].write_bytes("城市,人口\n北京,2189\n上海,2487\n".encode("gbk"))
    files["md"] = d / "f.md"
    files["md"].write_text("# 标题\n\n正文内容。", encoding="utf-8")
    files["txt"] = d / "g.txt"
    files["txt"].write_bytes("纯文本，GBK 编码的中文。".encode("gbk"))
    buf = io.BytesIO()
    Image.new("RGB", (800, 450), "#88aacc").save(buf, "PNG")
    files["png"] = d / "h.png"
    files["png"].write_bytes(buf.getvalue())
    buf = io.BytesIO()
    Image.new("RGB", (640, 480), "#cc8844").save(buf, "JPEG")
    files["jpg"] = d / "i.jpg"
    files["jpg"].write_bytes(buf.getvalue())
    return files
