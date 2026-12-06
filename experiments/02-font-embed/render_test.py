"""V2: render variants in PowerPoint and WPS via COM with the font NOT installed; compare to references."""
import sys
import time
from pathlib import Path

import numpy as np
import win32com.client
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parent))
from fontinstall import install, uninstall  # noqa: E402

OUT = Path(__file__).resolve().parent / "out"
ROOT = Path(__file__).resolve().parents[2]
TTF = ROOT / "assets/fonts/LXGWWenKai-Regular.ttf"
APPS = {"powerpoint": "PowerPoint.Application", "wps": "KWPP.Application"}


def render(app_name: str, pptx: Path, png: Path, edit_test: bool = False) -> dict:
    app = win32com.client.DispatchEx(APPS[app_name])
    info = {}
    try:
        pres = app.Presentations.Open(str(pptx.resolve()), False, False, False)
        pres.Slides(1).Export(str(png.resolve()), "PNG", 1280, 720)
        if edit_test:
            info["read_only"] = bool(pres.ReadOnly)
            shp = pres.Slides(1).Shapes(1)
            shp.TextFrame.TextRange.Text = "编辑后的文字 Edited"
            info["edited_text"] = shp.TextFrame.TextRange.Text
            info["font_after_edit"] = shp.TextFrame.TextRange.Font.NameFarEast
            tmp = OUT / f"edited_{app_name}_{pptx.stem}.pptx"
            pres.SaveAs(str(tmp.resolve()))
            info["saved"] = tmp.exists()
        pres.Close()
    finally:
        try:
            app.Quit()
        except Exception:
            pass
    time.sleep(1)
    return info


def diff(a: Path, b: Path) -> float:
    x = np.asarray(Image.open(a).convert("L").resize((640, 360)), dtype=np.float32)
    y = np.asarray(Image.open(b).convert("L").resize((640, 360)), dtype=np.float32)
    return float(np.abs(x - y).mean())


if __name__ == "__main__":
    variants = ["direct_full", "direct_subset", "com_flag_full"]
    results = {}
    for app in APPS:
        install(TTF, "LXGW WenKai")
        try:
            render(app, OUT / "base.pptx", OUT / f"ref_{app}.png")
        finally:
            uninstall(TTF, "LXGW WenKai")
        render(app, OUT / "base.pptx", OUT / f"fallback_{app}.png")
        for v in variants:
            png = OUT / f"{v}_{app}.png"
            info = render(app, OUT / f"{v}.pptx", png, edit_test=True)
            d_ref, d_fb = diff(png, OUT / f"ref_{app}.png"), diff(png, OUT / f"fallback_{app}.png")
            results[(app, v)] = dict(d_ref=round(d_ref, 2), d_fallback=round(d_fb, 2),
                                     uses_embedded=d_ref < d_fb / 3, **info)
            print(app, v, results[(app, v)], flush=True)
    print("ref vs fallback (ppt):", round(diff(OUT / "ref_powerpoint.png", OUT / "fallback_powerpoint.png"), 2))
    print("ref vs fallback (wps):", round(diff(OUT / "ref_wps.png", OUT / "fallback_wps.png"), 2))
