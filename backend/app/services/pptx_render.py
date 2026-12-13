"""Slide thumbnails of a .pptx: Office COM on Windows when available (WPS / PowerPoint), otherwise a structural
preview drawn with Pillow from the extracted structure (tests, Linux)."""
import io
import os
import shutil
import sys
import tempfile
from pathlib import Path

from PIL import Image, ImageDraw

W, H = 1280, 720


def com_available() -> bool:
    if os.environ.get("PPT_AGENT_NO_COM") or sys.platform != "win32":
        return False
    try:
        import win32com.client  # noqa: F401
    except ImportError:
        return False
    return True


def render_com(path: Path, indices: list[int] | None = None, width: int = 1280) -> dict[int, bytes]:
    """{1-based slide index: PNG bytes} rendered by the Office application behind PowerPoint.Application."""
    import pythoncom
    import win32com.client
    pythoncom.CoInitialize()
    tmp = Path(tempfile.mkdtemp())
    src = tmp / "deck.pptx"
    shutil.copy(path, src)
    app = win32com.client.DispatchEx("PowerPoint.Application")
    out = {}
    try:
        pres = app.Presentations.Open(str(src.resolve()), True, False, False)
        try:
            height = round(width * pres.PageSetup.SlideHeight / pres.PageSetup.SlideWidth)
            for i in indices or range(1, pres.Slides.Count + 1):
                f = tmp / f"s{i:02d}.png"
                pres.Slides(i).Export(str(f.resolve()), "PNG", width, height)
                out[i] = f.read_bytes()
        finally:
            pres.Close()
    finally:
        try:
            app.Quit()
        except Exception:  # noqa: BLE001
            pass
        pythoncom.CoUninitialize()
        shutil.rmtree(tmp, ignore_errors=True)
    return out


def _paste(canvas: Image.Image, data: bytes, box: tuple[float, float, float, float], scale: float) -> None:
    try:
        im = Image.open(io.BytesIO(data)).convert("RGBA")
    except Exception:  # noqa: BLE001
        return
    x, y, w, h = (round(v * scale) for v in box)
    if w <= 0 or h <= 0:
        return
    r = im.resize((w, h))
    canvas.paste(r, (x, y), r)


def render_structural(structure: dict, indices: list[int] | None = None, width: int = 640, skip_ids: set | None = None) -> dict[int, bytes]:
    """Draw backgrounds, rectangles, pictures and text positions (text as grey bars)."""
    scale = width / W
    out = {}
    skip_ids = skip_ids or set()
    for s in structure["slides"]:
        if indices and s["index"] not in indices:
            continue
        bg = s["background"]
        canvas = Image.new("RGBA", (width, round(H * scale)), bg.get("color") or "#FFFFFF")
        if bg["type"] == "image" and bg.get("image") in structure["media"]:
            try:
                im = Image.open(io.BytesIO(structure["media"][bg["image"]]["data"])).convert("RGBA")
                canvas.paste(im.resize(canvas.size), (0, 0))
            except Exception:  # noqa: BLE001
                pass
        d = ImageDraw.Draw(canvas)
        for sh in s["shapes"]:
            if sh["id"] in skip_ids:
                continue
            x, y, w, h = (sh[k] * scale for k in ("x", "y", "w", "h"))
            if sh["kind"] == "picture" and sh.get("image") in structure["media"]:
                _paste(canvas, structure["media"][sh["image"]]["data"], (sh["x"], sh["y"], sh["w"], sh["h"]), scale)
            elif sh["kind"] in ("rect", "roundRect", "ellipse"):
                r = sh.get("radius", 0) * scale
                kw = {"fill": sh.get("fill"), "outline": sh.get("stroke"), "width": max(1, round(sh.get("stroke_width", 0) * scale))}
                if sh["kind"] == "ellipse":
                    d.ellipse([x, y, x + w, y + h], **kw)
                else:
                    d.rounded_rectangle([x, y, x + w, y + h], radius=r, **kw)
            elif sh["kind"] == "line":
                d.line([x, y, x + w, y + h], fill=sh.get("stroke") or "#888888", width=max(1, round(sh.get("stroke_width", 1) * scale)))
            elif sh["kind"] in ("freeform", "graphic"):
                d.rectangle([x, y, x + w, y + h], outline="#B0B0B0", width=1)
            if sh.get("text"):
                lh = max(3, (sh.get("font_size") or 18) * scale * 0.6)
                lines = max(1, min(4, int(h / (lh * 2))))
                for k in range(lines):
                    ly = y + k * lh * 2 + lh / 2
                    d.rectangle([x + 2, ly, x + max(4, w * (0.9 if k < lines - 1 else 0.6)), ly + lh], fill=sh.get("text_color") or "#9A9A9A")
        buf = io.BytesIO()
        canvas.convert("RGB").save(buf, "PNG")
        out[s["index"]] = buf.getvalue()
    return out


def contact_sheet(thumbs: dict[int, bytes], cols: int = 6, thumb_w: int = 320) -> bytes:
    """Overview of up to 24 pages with page numbers, for the model."""
    items = sorted(thumbs.items())[:24]
    th = round(thumb_w * 9 / 16)
    rows = -(-len(items) // cols)
    sheet = Image.new("RGB", (cols * (thumb_w + 8) + 8, rows * (th + 30) + 8), "#FFFFFF")
    d = ImageDraw.Draw(sheet)
    for k, (i, data) in enumerate(items):
        x, y = 8 + (k % cols) * (thumb_w + 8), 8 + (k // cols) * (th + 30)
        sheet.paste(Image.open(io.BytesIO(data)).convert("RGB").resize((thumb_w, th)), (x, y + 22))
        d.rectangle([x, y, x + 40, y + 20], fill="#000000")
        d.text((x + 6, y + 4), f"P{i}", fill="#FFFFFF")
    buf = io.BytesIO()
    sheet.save(buf, "JPEG", quality=85)
    return buf.getvalue()
