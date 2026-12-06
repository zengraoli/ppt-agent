"""Render a .pptx to per-slide PNGs via PowerPoint COM (Windows only), plus a contact sheet."""
import sys
from pathlib import Path

import win32com.client
from PIL import Image


def render(pptx: Path, out: Path, width: int = 1280) -> list[Path]:
    out.mkdir(parents=True, exist_ok=True)
    app = win32com.client.Dispatch("PowerPoint.Application")
    pres = app.Presentations.Open(str(pptx.resolve()), ReadOnly=True, Untitled=False, WithWindow=False)
    try:
        height = round(width * pres.PageSetup.SlideHeight / pres.PageSetup.SlideWidth)
        paths = []
        for i, slide in enumerate(pres.Slides, 1):
            path = out / f"slide{i:02d}.png"
            slide.Export(str(path.resolve()), "PNG", width, height)
            paths.append(path)
    finally:
        pres.Close()
    return paths


def contact_sheet(paths: list[Path], out: Path, cols: int = 4, thumb: int = 480) -> None:
    images = [Image.open(p).convert("RGB") for p in paths]
    w, h = thumb, round(thumb * images[0].height / images[0].width)
    rows = -(-len(images) // cols)
    sheet = Image.new("RGB", (cols * w, rows * h), "white")
    for i, im in enumerate(images):
        sheet.paste(im.resize((w, h)), ((i % cols) * w, (i // cols) * h))
    sheet.save(out)


if __name__ == "__main__":
    src, dst = Path(sys.argv[1]), Path(sys.argv[2])
    contact_sheet(render(src, dst), dst / "_sheet.png")
    print("rendered to", dst)
