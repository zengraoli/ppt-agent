"""Embedded fonts in WPS (the app behind PowerPoint.Application on this machine). None of these fonts is installed in Windows,
so WPS can only show them from the copy embedded in the PPTX.

    python wps_fonts.py        # out/fonts/<case>.pptx (embed=True, same exporter as the product) -> WPS renders out/fonts/<case>.png
                               # out/fonts/reference.png: the same text drawn with the TTF files (what it should look like)

Cases: "all" (every font on one slide, set on the box) and one file per font (only that font embedded).
"""
import json
import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
OUT = HERE / "out" / "fonts"
ROOT = HERE.parents[1]
os.environ.setdefault("DATA_DIR", str(HERE / "out" / "data"))
sys.path.insert(0, str(ROOT / "backend"))

FONTS = ["Smiley Sans Oblique", "ZCOOL XiaoWei", "ZCOOL QingKe HuangYou", "LXGW WenKai", "Ma Shan Zheng"]
TEXT = "永和九年岁在癸丑 字体测试 ABC 123"


def box(i, fam, y):
    t = {"font": fam, "size": 36, "color": "#111111", "bold": False, "line_height": 1.3, "align": "left", "valign": "top",
         "paragraphs": [{"text": f"{TEXT}（{fam}）"}]}
    return {"id": f"t{i}", "type": "text", "role": "free", "x": 40, "y": y, "w": 1200, "h": 60, "text": t}


def deck(fams):
    els = [box(i, f, 40 + i * 130) for i, f in enumerate(fams)]
    return {"id": "fonts", "title": "fonts", "template_id": "plain", "gen_mode": "html",
            "theme": {"palette": {"bg": "#FFFFFF", "primary": "#111111", "secondary": "#555555", "accent": "#C2410C", "text": "#111111",
                                  "text_muted": "#555555"}, "fonts": {"title": fams[0], "body": fams[0]}},
            "slides": [{"id": "s1", "layout": "bullets", "content": {"layout": "bullets", "title": "fonts"}, "background": {"color": "#FFFFFF"},
                        "elements": els, "notes": "", "free": {"body": {"x": 0, "y": 0, "w": 1280, "h": 720}}, "overflow": False}]}


def reference(fams, path):
    from PIL import Image, ImageDraw, ImageFont
    from app.services.fonts import font_files
    im = Image.new("RGB", (1280, 720), "white")
    dr = ImageDraw.Draw(im)
    for i, f in enumerate(fams):
        dr.text((40, 40 + i * 130), f"{TEXT}（{f}）", font=ImageFont.truetype(str(font_files(f)["regular"]), 48), fill="#111111")
    im.save(path)


def main():
    import pythoncom
    import win32com.client
    from app.services.assets import resolve_src
    from app.services.fonts import font_files
    from app.services.pptx_export import export_deck
    OUT.mkdir(parents=True, exist_ok=True)
    cases = {"all": FONTS, **{f.replace(" ", "_"): [f] for f in FONTS}}
    for name, fams in cases.items():
        export_deck(deck(fams), OUT / f"{name}.pptx", resolve_src, embed=True, font_files=font_files)
    reference(FONTS, OUT / "reference.png")
    pythoncom.CoInitialize()
    app = win32com.client.DispatchEx("PowerPoint.Application")
    res = {}
    try:
        for name in cases:
            pres = app.Presentations.Open(str((OUT / f"{name}.pptx").resolve()), True, False, False)
            pres.Slides(1).Export(str((OUT / f"{name}.png").resolve()), "PNG", 1280, 720)
            sh = pres.Slides(1).Shapes
            res[name] = [sh(j).TextFrame.TextRange.Font.Name for j in range(1, sh.Count + 1) if sh(j).HasTextFrame]
            pres.Close()
    finally:
        try:
            app.Quit()
        except Exception:  # noqa: BLE001
            pass
        pythoncom.CoUninitialize()
    (OUT / "result.json").write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps(res, ensure_ascii=False))


if __name__ == "__main__":
    main()
