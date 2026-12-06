"""V2 step 1: base pptx using LXGW WenKai (not installed) + COM-embedded variant (font loaded temporarily)."""
import ctypes
import sys
import time
import zipfile
from pathlib import Path

from pptx import Presentation
from pptx.util import Emu, Pt
from pptx.oxml.ns import qn

ROOT = Path(__file__).resolve().parents[2]
OUT = Path(__file__).resolve().parent / "out"
FONT = "LXGW WenKai"
TTF = ROOT / "assets/fonts/LXGWWenKai-Regular.ttf"
TEXT = ["霞鹜文楷嵌入测试 ABC abc 123", "春眠不觉晓，处处闻啼鸟。夜来风雨声，花落知多少。"]


def set_font(run, name):
    run.font.name = name
    rpr = run._r.get_or_add_rPr()
    for tag in ("a:ea", "a:cs"):
        el = rpr.find(qn(tag))
        if el is None:
            el = rpr.makeelement(qn(tag), {})
            rpr.append(el)
        el.set("typeface", name)


def make_base(path: Path):
    prs = Presentation()
    prs.slide_width, prs.slide_height = Emu(12192000), Emu(6858000)
    s = prs.slides.add_slide(prs.slide_layouts[6])
    for i, t in enumerate(TEXT):
        tb = s.shapes.add_textbox(Emu(600000), Emu(1200000 + i * 1600000), Emu(11000000), Emu(1200000))
        r = tb.text_frame.paragraphs[0].add_run()
        r.text = t
        r.font.size = Pt(44 if i == 0 else 32)
        set_font(r, FONT)
    prs.save(path)


def com_embed(src: Path, dst: Path):
    import win32com.client
    from fontinstall import install, uninstall
    install(TTF, FONT)
    try:
        app = win32com.client.Dispatch("PowerPoint.Application")
        pres = app.Presentations.Open(str(src), ReadOnly=False, Untitled=False, WithWindow=False)
        fonts = [(pres.Fonts(i).Name, pres.Fonts(i).Embeddable) for i in range(1, pres.Fonts.Count + 1)]
        print("fonts:", fonts)
        pres.SaveAs(str(dst), 24, -1)  # ppSaveAsOpenXMLPresentation, EmbedTrueTypeFonts
        pres.Close()
        app.Quit()
    finally:
        uninstall(TTF, FONT)


if __name__ == "__main__":
    OUT.mkdir(exist_ok=True)
    base = OUT / "base.pptx"
    make_base(base)
    com = OUT / "com_embedded.pptx"
    com_embed(base.resolve(), com.resolve())
    z = zipfile.ZipFile(com)
    for n in z.namelist():
        if "font" in n.lower():
            data = z.read(n)
            print(n, len(data), data[:48].hex())
    print(z.read("ppt/presentation.xml").decode()[:3000])
    for n in ("[Content_Types].xml", "ppt/_rels/presentation.xml.rels"):
        print(n, z.read(n).decode())
    print("sizes: base", base.stat().st_size, "com", com.stat().st_size)
