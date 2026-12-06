"""V3: layout consistency between browser rendering and exported PPTX (rendered by WPS via COM).

Measure mode: background/shapes/images removed and every text element gets a unique colour, so its ink
bounding box can be located in both renders. Checks: overflow (ink outside its box), overlap between
elements, and position deviation (<= 1% of 1280 px = 12.8 px).
"""
import copy
import functools
import http.server
import json
import sys
import threading
import time
from pathlib import Path

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[2]
HERE = Path(__file__).resolve().parent
OUT = HERE / "out"
sys.path.insert(0, str(ROOT / "backend"))
from app.services.pptx_export import export_deck  # noqa: E402

FONTS = json.loads((ROOT / "assets/fonts/fonts.json").read_text(encoding="utf-8"))
COLORS = ["#FF0000", "#00A000", "#0000FF", "#FF8000", "#A000FF", "#00A0A0", "#FF00C0", "#808000",
          "#0080FF", "#C00060", "#60C000", "#6000A0", "#00C080", "#C08000", "#4040A0"]


def font_css() -> str:
    rules = []
    for f in FONTS:
        rules.append(f"@font-face{{font-family:'{f['family']}';src:url('/assets/fonts/{f['woff2']}') format('woff2');"
                     f"font-weight:{f['weight']};font-style:normal;font-display:block}}")
    return "\n".join(rules)


SLIDE_CSS = """
body{margin:0;background:#888}
.slide{position:relative;width:1280px;height:720px;overflow:hidden;background-size:100% 100%;margin-bottom:20px}
.el{position:absolute;box-sizing:border-box}
.txt{display:flex;flex-direction:column;white-space:pre-wrap;overflow-wrap:anywhere;line-break:strict;
     -webkit-font-smoothing:antialiased}
.txt p{margin:0}
.txt p.b{position:relative;padding-left:1.1em}
.txt p.b::before{content:'\\2022';position:absolute;left:0;font-family:Arial}
.img{background-size:cover;background-position:center}
"""


def esc(s: str) -> str:
    return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def slide_html(s: dict, src_url) -> str:
    bg = s.get("background") or {}
    style = f"background-color:{bg.get('color') or '#fff'};"
    if bg.get("image"):
        style += f"background-image:url('{src_url(bg['image'])}');"
    parts = [f'<div class="slide" style="{style}">']
    for el in s["elements"]:
        box = f"left:{el['x']}px;top:{el['y']}px;width:{el['w']}px;height:{el['h']}px;"
        if el["type"] == "text":
            t = el["text"]
            jc = {"top": "flex-start", "middle": "center", "bottom": "flex-end"}[t.get("valign", "top")]
            st = (f"{box}font-family:'{t['font']}';font-size:{t['size']}px;line-height:{t['line_height']};"
                  f"color:{t['color']};font-weight:{700 if t.get('bold') else 400};text-align:{t['align']};justify-content:{jc}")
            ps = "".join(
                f'<p class="{"b" if p.get("bullet") else ""}" style="{"margin-top:0.5em" if i and p.get("bullet") else ""}">{esc(p["text"])}</p>'
                for i, p in enumerate(t["paragraphs"]))
            parts.append(f'<div class="el txt" data-id="{el["id"]}" style="{st}"><div class="inner">{ps}</div></div>')
        elif el["type"] == "image":
            parts.append(f'<div class="el img" style="{box}background-image:url(\'{src_url(el["image"]["src"])}\')"></div>')
        elif el["type"] == "shape":
            sh = el["shape"]
            st = box + f"background:{sh.get('fill') or 'transparent'};border-radius:{'50%' if sh['kind'] == 'ellipse' else str(sh.get('radius') or 0) + 'px'};"
            parts.append(f'<div class="el" style="{st}"></div>')
    parts.append("</div>")
    return "".join(parts)


def deck_html(deck: dict, src_url) -> str:
    return (f"<!doctype html><html><head><meta charset='utf-8'><style>{font_css()}{SLIDE_CSS}</style></head><body>"
            + "".join(slide_html(s, src_url) for s in deck["slides"]) + "</body></html>")


def measure_deck(deck: dict) -> tuple[dict, dict]:
    d = copy.deepcopy(deck)
    colors = {}
    for s in d["slides"]:
        s["background"] = {"color": "#FFFFFF"}
        s["elements"] = [e for e in s["elements"] if e["type"] == "text"]
        for i, e in enumerate(s["elements"]):
            e["text"]["color"] = COLORS[i % len(COLORS)]
            colors[e["id"]] = COLORS[i % len(COLORS)]
    return d, colors


def serve() -> int:
    handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(ROOT))
    handler.log_message = lambda *a: None
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv.server_address[1]


def browser_render(deck: dict, name: str, port: int) -> dict:
    from playwright.sync_api import sync_playwright
    rel = lambda src: "/" + str((HERE / src).resolve().relative_to(ROOT)).replace("\\", "/")
    html = OUT / f"{name}.html"
    html.write_text(deck_html(deck, rel), encoding="utf-8")
    url = f"http://127.0.0.1:{port}/" + str(html.relative_to(ROOT)).replace("\\", "/")
    overflow = {}
    with sync_playwright() as p:
        b = p.chromium.launch()
        page = b.new_page(viewport={"width": 1280, "height": 720})
        page.goto(url)
        page.evaluate("document.fonts.ready")
        page.wait_for_timeout(500)
        overflow = page.evaluate("""() => Object.fromEntries([...document.querySelectorAll('.txt')].map(el => {
            const inner = el.querySelector('.inner'); return [el.dataset.id, {h: inner.offsetHeight, w: inner.scrollWidth,
            boxh: el.clientHeight, boxw: el.clientWidth}]}))""")
        for i, el in enumerate(page.query_selector_all(".slide")):
            el.screenshot(path=str(OUT / f"{name}_browser_{i + 1:02d}.png"))
        b.close()
    return overflow


def wps_render(pptx: Path, name: str) -> None:
    import win32com.client
    app = win32com.client.DispatchEx("PowerPoint.Application")
    try:
        pres = app.Presentations.Open(str(pptx.resolve()), True, False, False)
        for i in range(1, pres.Slides.Count + 1):
            pres.Slides(i).Export(str((OUT / f"{name}_wps_{i:02d}.png").resolve()), "PNG", 1280, 720)
        pres.Close()
    finally:
        app.Quit()


def font_files(family: str) -> dict:
    out = {}
    for f in FONTS:
        if f["family"] == family:
            out["bold" if f["weight"] >= 700 else "regular"] = ROOT / "assets/fonts" / f["ttf"]
    return out


def ink_bbox(png: Path, color: str, region) -> tuple | None:
    a = np.asarray(Image.open(png).convert("RGB"), dtype=np.int32)
    x0, y0, x1, y1 = [max(0, int(v)) for v in region]
    sub = a[y0:y1, x0:x1]
    target = np.array([int(color[i:i + 2], 16) for i in (1, 3, 5)])
    dist = np.abs(sub - target).sum(axis=2)
    # antialiased pixels blend toward white; accept pixels whose colour lies near the target->white segment, dark enough
    white = np.array([255, 255, 255])
    t = ((sub - target) * (white - target)).sum(axis=2) / max(1, ((white - target) ** 2).sum())
    proj = target + np.clip(t, 0, 1)[..., None] * (white - target)
    mask = (np.abs(sub - proj).sum(axis=2) < 30) & (t < 0.5)
    mask |= dist < 40
    ys, xs = np.nonzero(mask)
    if len(xs) < 5:
        return None
    return (x0 + xs.min(), y0 + ys.min(), x0 + xs.max() + 1, y0 + ys.max() + 1)


def main():
    OUT.mkdir(exist_ok=True)
    deck = json.loads((OUT / "deck_v3.json").read_text(encoding="utf-8"))
    port = serve()
    # visual versions (with backgrounds)
    browser_render(deck, "visual", port)
    resolve = lambda src: (HERE / src).resolve()
    export_deck(deck, OUT / "visual.pptx", resolve, embed=True, font_files=font_files)
    wps_render(OUT / "visual.pptx", "visual")
    # measurement versions
    mdeck, colors = measure_deck(deck)
    dom = browser_render(mdeck, "measure", port)
    export_deck(mdeck, OUT / "measure.pptx", resolve, embed=True, font_files=font_files)
    wps_render(OUT / "measure.pptx", "measure")
    rows, worst = [], 0.0
    problems = []
    for si, s in enumerate(mdeck["slides"], 1):
        boxes = {}
        for e in s["elements"]:
            region = (e["x"] - 10, e["y"] - 10, e["x"] + e["w"] + 10, e["y"] + e["h"] + 10)
            bb = ink_bbox(OUT / f"measure_browser_{si:02d}.png", colors[e["id"]], region)
            bw = ink_bbox(OUT / f"measure_wps_{si:02d}.png", colors[e["id"]], region)
            d = dom[e["id"]]
            dom_over = d["h"] > d["boxh"] + 1 or d["w"] > d["boxw"] + 1
            row = {"slide": si, "id": e["id"], "role": e.get("role"), "browser": bb, "wps": bw, "dom_overflow": dom_over}
            if bb and bw:
                dev = max(abs(int(a) - int(b)) for a, b in zip(bb, bw))
                row["dev_px"] = dev
                worst = max(worst, dev)
                for name, box in (("browser", bb), ("wps", bw)):
                    if box[0] < e["x"] - 3 or box[1] < e["y"] - 3 or box[2] > e["x"] + e["w"] + 3 or box[3] > e["y"] + e["h"] + 3:
                        problems.append(f"slide {si} {e['id']} ink outside box in {name}: {box} vs {(e['x'], e['y'], e['x'] + e['w'], e['y'] + e['h'])}")
                boxes[e["id"]] = (bb, bw)
            else:
                problems.append(f"slide {si} {e['id']} ink not found (browser={bb}, wps={bw})")
            if dom_over:
                problems.append(f"slide {si} {e['id']} DOM overflow {d}")
            rows.append(row)
        ids = list(boxes)
        for i in range(len(ids)):
            for j in range(i + 1, len(ids)):
                for k, name in ((0, "browser"), (1, "wps")):
                    a, b = boxes[ids[i]][k], boxes[ids[j]][k]
                    if a[0] < b[2] and b[0] < a[2] and a[1] < b[3] and b[1] < a[3]:
                        problems.append(f"slide {si} overlap {ids[i]} / {ids[j]} in {name}")
    (OUT / "v3_report.json").write_text(json.dumps({"rows": rows, "problems": problems, "worst_dev_px": worst},
                                                   indent=1, default=int), encoding="utf-8")
    for r in rows:
        print(r["slide"], r["id"], r["role"], "dev", r.get("dev_px"), "browser", r["browser"], "wps", r["wps"])
    print("worst deviation px:", worst, "(limit 12.8)")
    print("problems:", len(problems))
    for p in problems:
        print("  ", p)


if __name__ == "__main__":
    main()
