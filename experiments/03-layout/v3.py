"""V3: layout consistency between browser rendering and exported PPTX (rendered by WPS via COM).

Measure mode: background/shapes/images removed and every text element gets a unique colour, so its ink
bounding box can be located in both renders. Checks: overflow (ink outside its box), overlap between
elements, and position deviation.

Since the v0.3.1 Phase 5 review the pass rule is (task doc 13): the same number of lines in both renders, and the start
of the text (top, plus left / centre / right by alignment) within 6 px, or 8 px for vertically centred boxes (round 8). The extra width of a line at its far end
(WPS glyphs run a little wider) is only recorded ("width_diff"). "dev_px" is still the old all-edges number.
Images in the deck may be product URLs (/assets/...): set DATA_DIR to the data directory that holds them.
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
.img{background-size:cover;background-position:center;background-repeat:no-repeat}
"""


def esc(s: str) -> str:
    return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def para_html(p: dict, i: int) -> str:
    """Same rules as web/src/deck/SlideView.tsx TextBody (v0.3.1 task doc 5.1): paragraph overrides and runs."""
    st = []
    if "size" in p:
        st.append(f"font-size:{p['size']}px")
    if "line_height" in p:
        st.append(f"line-height:{p['line_height']}")
    if "color" in p:
        st.append(f"color:{p['color']}")
    if "bold" in p:
        st.append(f"font-weight:{700 if p['bold'] else 400}")
    if "font" in p:
        st.append(f"font-family:'{p['font']}'")
    if i and "space_before" in p:
        st.append(f"margin-top:{p['space_before']}px")
    elif i and p.get("bullet"):
        st.append("margin-top:0.5em")
    if p.get("runs"):
        body = "".join(f'<span style="{"font-weight:" + ("700" if r["bold"] else "400") + ";" if "bold" in r else ""}'
                       f'{"color:" + r["color"] if "color" in r else ""}">{esc(r["text"])}</span>' for r in p["runs"])
    else:
        body = esc(p["text"])
    return f'<p class="{"b" if p.get("bullet") else ""}" style="{";".join(st)}">{body}</p>'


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
            ps = "".join(para_html(p, i) for i, p in enumerate(t["paragraphs"]))
            parts.append(f'<div class="el txt" data-id="{el["id"]}" style="{st}"><div class="inner">{ps}</div></div>')
        elif el["type"] == "image":
            fit = "contain" if el["image"].get("fit") == "contain" else "cover"
            parts.append(f'<div class="el img" style="{box}background-size:{fit};background-image:url(\'{src_url(el["image"]["src"])}\')"></div>')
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
            c = COLORS[i % len(COLORS)]
            e["text"]["color"] = c
            for p in e["text"]["paragraphs"]:  # mixed-style paragraphs and runs carry their own colours
                if "color" in p:
                    p["color"] = c
                for r in p.get("runs") or []:
                    if "color" in r:
                        r["color"] = c
            colors[e["id"]] = c
    return d, colors


def serve() -> int:
    handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(ROOT))
    handler.log_message = lambda *a: None
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv.server_address[1]


def local_file(src: str) -> Path:
    """A deck image src as a file: product URLs (/assets/..., /icons/...) through the product resolver (DATA_DIR),
    anything else relative to this folder."""
    if src.startswith("/"):
        from app.services.assets import resolve_src
        return Path(resolve_src(src)).resolve()
    return (HERE / src).resolve()


def served_url(src: str) -> str:
    """URL under the little server (it serves ROOT); files outside ROOT are copied into out/img first."""
    import shutil
    f = local_file(src)
    try:
        rel = f.relative_to(ROOT)
    except ValueError:
        dst = OUT / "img" / f.name
        dst.parent.mkdir(exist_ok=True)
        if not dst.exists():
            shutil.copy(f, dst)
        rel = dst.relative_to(ROOT)
    return "/" + str(rel).replace("\\", "/")


def browser_render(deck: dict, name: str, port: int) -> dict:
    from playwright.sync_api import sync_playwright
    rel = served_url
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
    # usage: python v3.py [DECK_JSON [NAME]]   (default out/deck_v3.json; NAME prefixes the output files)
    OUT.mkdir(exist_ok=True)
    src = Path(sys.argv[1]) if len(sys.argv) > 1 else OUT / "deck_v3.json"
    tag = (sys.argv[2] + "_") if len(sys.argv) > 2 else ""
    deck = json.loads(src.read_text(encoding="utf-8"))
    port = serve()
    # visual versions (with backgrounds)
    browser_render(deck, tag + "visual", port)
    resolve = local_file
    export_deck(deck, OUT / f"{tag}visual.pptx", resolve, embed=True, font_files=font_files)
    wps_render(OUT / f"{tag}visual.pptx", tag + "visual")
    # measurement versions
    mdeck, colors = measure_deck(deck)
    dom = browser_render(mdeck, tag + "measure", port)
    export_deck(mdeck, OUT / f"{tag}measure.pptx", resolve, embed=True, font_files=font_files)
    wps_render(OUT / f"{tag}measure.pptx", tag + "measure")
    rows, worst, worst_start, line_diff = [], 0.0, 0.0, []
    problems = []
    for si, s in enumerate(mdeck["slides"], 1):
        boxes = {}
        for e in s["elements"]:
            region = (e["x"] - 10, e["y"] - 10, e["x"] + e["w"] + 10, e["y"] + e["h"] + 10)
            bb = ink_bbox(OUT / f"{tag}measure_browser_{si:02d}.png", colors[e["id"]], region)
            bw = ink_bbox(OUT / f"{tag}measure_wps_{si:02d}.png", colors[e["id"]], region)
            d = dom[e["id"]]
            dom_over = d["h"] > d["boxh"] + 1 or d["w"] > d["boxw"] + 1
            row = {"slide": si, "id": e["id"], "role": e.get("role"), "browser": bb, "wps": bw, "dom_overflow": dom_over}
            if bb and bw:
                dev = max(abs(int(a) - int(b)) for a, b in zip(bb, bw))
                row["dev_px"] = dev
                worst = max(worst, dev)
                t = e["text"]
                pitch = min(p.get("line_height", t["line_height"]) * p.get("size", t["size"]) for p in t["paragraphs"])
                row["lines_same"] = abs((bb[3] - bb[1]) - (bw[3] - bw[1])) < 0.5 * pitch
                al = t.get("align", "left")
                hx = {"left": abs(int(bb[0]) - int(bw[0])), "right": abs(int(bb[2]) - int(bw[2])),
                      "center": abs((int(bb[0]) + int(bb[2])) - (int(bw[0]) + int(bw[2]))) / 2}.get(al, abs(int(bb[0]) - int(bw[0])))
                row["start_dev"] = max(abs(int(bb[1]) - int(bw[1])), hx)
                row["valign"] = t.get("valign", "top")
                row["width_diff"] = (int(bw[2]) - int(bw[0])) - (int(bb[2]) - int(bb[0]))
                worst_start = max(worst_start, row["start_dev"])
                if not row["lines_same"]:
                    line_diff.append(f"slide {si} {e['id']}")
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
    widths = [r["width_diff"] for r in rows if "width_diff" in r]
    (OUT / f"{tag}v3_report.json").write_text(json.dumps({"rows": rows, "problems": problems, "worst_dev_px": worst, "worst_start_px": worst_start,
                                                          "line_count_differs": line_diff, "width_diff_max": max(widths, default=0)},
                                                   indent=1, default=int), encoding="utf-8")
    for r in rows:
        print(r["slide"], r["id"], r["role"], "dev", r.get("dev_px"), "start", r.get("start_dev"), "lines_same", r.get("lines_same"),
              "width_diff", r.get("width_diff"), "browser", r["browser"], "wps", r["wps"])
    print("worst deviation px (all edges, old rule):", worst)
    print("line count differs:", len(line_diff), line_diff)
    mid = [r["start_dev"] for r in rows if r.get("valign") == "middle" and "start_dev" in r]
    rest = [r["start_dev"] for r in rows if r.get("valign") != "middle" and "start_dev" in r]
    print("worst start deviation px:", worst_start, "| vertically centred:", max(mid, default=0), "(limit 8) | others:", max(rest, default=0), "(limit 6)")
    print("width diff at the far end px: max", max(widths, default=0), "min", min(widths, default=0), "(recorded only)")
    print("problems:", len(problems))
    for p in problems:
        print("  ", p)


if __name__ == "__main__":
    main()
