"""v0.3.1 Phase 1 baseline and regression (task doc 5.6 and the note at the start of Phase 1).

    python baseline.py export                 # sample decks (plain, deep-blue-tech) -> out/base/<tpl>.json / .pptx / slide XML
    python baseline.py compare                # re-export the saved Deck JSON with the current code, compare slide XML byte for byte;
                                              # also re-run layout_deck() on the same contents and compare elements (ids ignored)
    python baseline.py shots TAG PORT CONV..  # browser screenshots of every page of the given conversations -> out/shots/TAG/
    python baseline.py diffshots A B          # pixel comparison of two screenshot sets

Data for the browser instance lives in out/data (start it with DATA_DIR pointing there); data/ is not touched.
"""
import copy
import io
import json
import os
import sys
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
OUT = HERE / "out"
ROOT = HERE.parents[1]
os.environ.setdefault("DATA_DIR", str(OUT / "data"))
sys.path.insert(0, str(ROOT / "backend"))

TEMPLATES = ["plain", "deep-blue-tech"]


def sample_images() -> dict:
    from PIL import Image, ImageDraw
    from app.config import get_settings
    d = get_settings().data_path / "assets"
    d.mkdir(parents=True, exist_ok=True)
    p = d / "sample.png"
    if not p.exists():  # same placeholder as scripts/seed_sample_deck.py
        im = Image.new("RGB", (1600, 900), "#DDE3EA")
        dr = ImageDraw.Draw(im)
        for i in range(0, 1600, 80):
            dr.line([(i, 0), (i - 500, 900)], fill="#C9D2DC", width=24)
        dr.rectangle([560, 300, 1040, 600], outline="#8A97A8", width=10)
        im.save(p, "PNG")
    return {"sample": {"url": "/assets/sample.png", "width": 1600, "height": 900}}


def build(tid: str) -> dict:
    from app.layout.engine import layout_deck, theme_for
    from app.layout.samples import sample_contents
    from app.services import templates as tpl
    t = tpl.load_template(tid)
    contents = [dict(c, image={"asset_id": "sample"}) if "image" in c else c for c in sample_contents("sample")]
    return layout_deck(contents, t, theme_for(t), sample_images(), f"样例 {tid}", f"base-{tid}"), contents


def slide_xml(pptx: Path) -> dict:
    with zipfile.ZipFile(pptx) as z:
        return {n: z.read(n) for n in z.namelist() if n.startswith("ppt/slides/slide") and n.endswith(".xml")}


def export(deck: dict, path: Path) -> None:
    from app.services.assets import resolve_src
    from app.services.pptx_export import export_deck
    export_deck(deck, path, resolve_src)


def strip_ids(x):
    if isinstance(x, dict):
        return {k: strip_ids(v) for k, v in x.items() if k not in ("id", "slide_id")}
    if isinstance(x, list):
        return [strip_ids(v) for v in x]
    return x


def cmd_export():
    d = OUT / "base"
    d.mkdir(parents=True, exist_ok=True)
    for tid in TEMPLATES:
        deck, contents = build(tid)
        (d / f"{tid}.json").write_text(json.dumps(deck, ensure_ascii=False), encoding="utf-8")
        (d / f"{tid}.contents.json").write_text(json.dumps(contents, ensure_ascii=False), encoding="utf-8")
        export(deck, d / f"{tid}.pptx")
        xs = slide_xml(d / f"{tid}.pptx")
        for n, b in xs.items():
            (d / f"{tid}-{Path(n).name}").write_bytes(b)
        print(tid, len(deck["slides"]), "slides,", len(xs), "slide XML saved")


def cmd_compare():
    from app.layout.engine import layout_deck, theme_for
    from app.services import templates as tpl
    d = OUT / "base"
    ok = True
    for tid in TEMPLATES:
        deck = json.loads((d / f"{tid}.json").read_text(encoding="utf-8"))
        tmp = OUT / f"compare-{tid}.pptx"
        export(deck, tmp)
        now = slide_xml(tmp)
        # since the Phase 5 review every paragraph carries hangingPunct="0"; apart from it the XML must stay byte-identical (5.6)
        diff = [n for n in now if now[n].replace(b' hangingPunct="0"', b"") != (d / f"{tid}-{Path(n).name}").read_bytes()]
        hp = sum(now[n].count(b"<a:pPr") == now[n].count(b'hangingPunct="0"') for n in now)
        print(f"{tid}: slide XML {len(now) - len(diff)}/{len(now)} identical apart from hangingPunct; every paragraph has it on {hp}/{len(now)} slides", diff or "")
        ok &= hp == len(now)
        ok &= not diff
        t = tpl.load_template(tid)
        contents = json.loads((d / f"{tid}.contents.json").read_text(encoding="utf-8"))
        again = layout_deck(contents, t, theme_for(t), sample_images(), f"样例 {tid}", f"base-{tid}")
        same = strip_ids(again["slides"]) == strip_ids(deck["slides"])
        print(f"{tid}: layout_deck() elements identical (ids ignored): {same}")
        ok &= same
    print("ALL IDENTICAL" if ok else "DIFFERENCES FOUND")


def cmd_shots(tag: str, port: str, convs: list[str]):
    from playwright.sync_api import sync_playwright
    d = OUT / "shots" / tag
    d.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as p:
        b = p.chromium.launch()
        pg = b.new_page(viewport={"width": 1600, "height": 1000})
        for cid in convs:
            pg.goto(f"http://127.0.0.1:{port}/c/{cid}")
            pg.wait_for_selector("[data-testid=thumbnails]")
            pg.evaluate("document.fonts.ready")
            pg.wait_for_timeout(1500)
            thumbs = pg.locator("[data-testid=thumbnails] button:has(.slide-canvas)")
            for i in range(thumbs.count()):
                thumbs.nth(i).click()
                pg.wait_for_timeout(400)
                big = pg.evaluate("(() => { const a = [...document.querySelectorAll('.slide-canvas')]; let k = 0; a.forEach((e, i) => { if (e.getBoundingClientRect().width > a[k].getBoundingClientRect().width) k = i }); return k })()")
                pg.locator(".slide-canvas").nth(big).screenshot(path=str(d / f"{cid}-{i + 1:02d}.png"))
            print(cid, thumbs.count(), "pages")
        b.close()


def cmd_diffshots(a: str, b: str):
    import numpy as np
    from PIL import Image
    da, db = OUT / "shots" / a, OUT / "shots" / b
    worst = 0
    for f in sorted(da.glob("*.png")):
        g = db / f.name
        if not g.exists():
            print("missing", f.name)
            worst = 999
            continue
        x, y = np.asarray(Image.open(f).convert("RGB"), dtype=int), np.asarray(Image.open(g).convert("RGB"), dtype=int)
        if x.shape != y.shape:
            print(f.name, "size differs", x.shape, y.shape)
            worst = 999
            continue
        n = int((np.abs(x - y).max(axis=2) > 8).sum())
        worst = max(worst, n)
        if n:
            print(f.name, "pixels differing:", n)
    print("max differing pixels per page:", worst)


if __name__ == "__main__":
    cmd = sys.argv[1]
    if cmd == "export":
        cmd_export()
    elif cmd == "compare":
        cmd_compare()
    elif cmd == "shots":
        cmd_shots(sys.argv[2], sys.argv[3], sys.argv[4:])
    elif cmd == "diffshots":
        cmd_diffshots(sys.argv[2], sys.argv[3])
