"""Measure real text overflow in Chromium for the final pages of a V2 run (checks that the estimate in freelib.fit is not optimistic).

    python overflow.py TAG [TAG...]     -> out/overflow-TAG.json, prints boxes whose content is taller / wider than the box
"""
import json
import sys

import run


def measure(tag: str) -> dict:
    from playwright.sync_api import sync_playwright
    import functools
    import http.server
    import threading
    data = run.jload(f"v2-{tag}.json")
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(run.Handler, directory=str(run.ROOT)))
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    tmp = run.OUT / "_html"
    tmp.mkdir(parents=True, exist_ok=True)
    base = f"http://127.0.0.1:{srv.server_address[1]}/experiments/07-free-layout/out/_html/"
    res = {"boxes": 0, "over": []}
    with sync_playwright() as pw:
        br = pw.chromium.launch()
        pg = br.new_page(viewport={"width": 1280, "height": 720})
        for p in data["pages"]:
            s, free = run.final_slide(p)
            if not free:
                continue
            f = tmp / f"m-{p['name']}.html"
            f.write_text(run.page_html(s), encoding="utf-8")
            pg.goto(base + f.name)
            pg.evaluate("document.fonts.ready")
            pg.wait_for_timeout(100)
            boxes = pg.evaluate("""() => [...document.querySelectorAll('.txt')].map(b => {
                const inner = b.firstElementChild; const r = b.getBoundingClientRect(); const ir = inner.getBoundingClientRect();
                return {h: r.height, need: ir.height, w: r.width, sw: inner.scrollWidth, text: b.innerText.slice(0, 16)} })""")
            for b in boxes:
                res["boxes"] += 1
                if b["need"] > b["h"] + 1 or b["sw"] > b["w"] + 1:
                    res["over"].append({"page": p["name"], **{k: round(v, 1) if isinstance(v, float) else v for k, v in b.items()}})
        br.close()
    srv.shutdown()
    return res


if __name__ == "__main__":
    for tag in sys.argv[1:]:
        r = measure(tag)
        run.jsave(f"overflow-{tag}.json", r)
        print(tag, "text boxes", r["boxes"], "overflowing", len(r["over"]))
        for o in r["over"]:
            print("  ", o)
