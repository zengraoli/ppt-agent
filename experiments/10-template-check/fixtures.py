"""Two test templates made with python-pptx and imported through the product's import_pptx (rules only, no model):
- lr: left light / right dark, with stripes on the light side and white dots on the dark side (like the user's toc page);
- icon: light background with an icon in the middle (like the user's cover page).
The decoration is baked into the background pictures, which is exactly the case the template check is for."""
import json
import os
import sys
from pathlib import Path

from PIL import Image, ImageDraw

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
OUT = HERE / "out"
FX = OUT / "fixtures"


def bg_lr(path):
    W, H = 1920, 1080
    im = Image.new("RGB", (W, H), "#F3F0E8")
    d = ImageDraw.Draw(im)
    d.rectangle([int(W * 0.45), 0, W, H], fill="#22304A")
    for i in range(6):  # stripes on the light side
        x = int(W * (0.05 + i * 0.013))
        d.rectangle([x, int(H * 0.08), x + 8, int(H * 0.92)], fill="#B9B2A3")
    for i in range(4):  # white dots on the dark side
        cy = int(H * (0.2 + i * 0.2))
        r = int(H * 0.05)
        cx = int(W * 0.51)
        d.ellipse([cx - r, cy - r, cx + r, cy + r], fill="#FFFFFF")
    im.save(path)
    return path


def bg_icon(path):
    W, H = 1920, 1080
    im = Image.new("RGB", (W, H), "#F5F6F8")
    d = ImageDraw.Draw(im)
    cx, cy, r = W // 2, H // 2, int(H * 0.12)
    d.ellipse([cx - r, cy - r, cx + r, cy + r], outline="#3D5170", width=10)
    d.polygon([(cx - r * 0.55, cy + r * 0.05), (cx + r * 0.6, cy - r * 0.45), (cx + r * 0.1, cy + r * 0.55)], fill="#3D5170")
    im.save(path)
    return path


def ensure_fixtures() -> list[str]:
    """Import both fixtures once; returns their template ids."""
    rec = OUT / "fixtures.json"
    if rec.exists():
        ids = json.loads(rec.read_text(encoding="utf-8"))
        if all((OUT / "data" / "templates" / i / "template.json").exists() for i in ids):
            return ids
    sys.path.insert(0, str(ROOT / "backend" / "tests"))
    sys.path.insert(0, str(ROOT / "backend"))
    import test_template_import as tti
    from app import db
    from app.services import pptx_render
    from app.services.template_build import import_pptx
    pptx_render.com_available = lambda: False
    db.init_db()
    ids = []
    orig = tti._img
    for name, maker in (("左浅右深", bg_lr), ("正中图标", bg_icon)):
        d = FX / name
        d.mkdir(parents=True, exist_ok=True)

        def _img(path, size, color, alpha=False, maker=maker):
            if path.name in ("cover.png", "section.png"):
                return maker(path)
            return orig(path, size, color, alpha)
        tti._img = _img
        pptx = tti.make_template(d)
        tti._img = orig
        s = db.SessionLocal()
        res = import_pptx(s, pptx, f"{name}.pptx", name=f"测试-{name}", use_model=False, force=True)
        s.close()
        ids.append(res["template"]["id"])
    rec.write_text(json.dumps(ids), encoding="utf-8")
    return ids


if __name__ == "__main__":
    os.environ.setdefault("DATA_DIR", str(OUT / "data"))
    print(ensure_fixtures())
