"""v0.3.1 Phase 0 (task doc section 12, V1-V4): style calls, full-deck design runs, screenshots, PPTX export + checks.

    python run.py style                         # V1: 3 style calls -> out/styles.json
    python run.py design TAG STYLE [--effort low|medium] [--only a,b] [--no-cover]
                                                # V2: design the sample deck in style STYLE (key in styles.json) -> out/v2-TAG.json
    python run.py shot TAG                      # V3: out/TAG/NN-<layout>-engine.png / -free.png + out/TAG-overview.png
    python run.py export TAG                    # V3: out/TAG.pptx + object check (+ WPS edit via COM with --wps)
    python run.py summary TAG [TAG...]          # markdown tables for REPORT.md

All data goes to out/ (DATA_DIR=out/data); data/ and the running backend are not touched. Text model only, no image model.
"""
import concurrent.futures as cf
import copy
import functools
import http.server
import io
import json
import os
import shutil
import sys
import threading
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
OUT = HERE / "out"
ROOT = HERE.parents[1]
os.environ["DATA_DIR"] = str(OUT / "data")
sys.path.insert(0, str(ROOT / "backend"))
sys.path.insert(0, str(HERE))

import freelib as fl  # noqa: E402
from app.layout.engine import CONTENT_LAYOUTS, layout_slide, section_indices  # noqa: E402
from app.layout.samples import sample_contents  # noqa: E402
from app.schemas.content import validate  # noqa: E402

# ------------------------------------------------------------------------------------------------ inputs
OUTLINES = {
    "rsa": {"title": "如果 RSA 被 AI 攻破以后有什么影响", "audience": "企业 IT 和安全负责人", "goal": "理解风险并启动迁移",
            "storyline": "前提与边界 → 直接影响 → 行业冲击 → 应对路线", "style_brief": ""},
    "c919": {"title": "国产大飞机 C919 的研制历程和现状", "audience": "对航空感兴趣的大学生", "goal": "了解 C919 从立项到商业运营的过程",
             "storyline": "立项背景 → 研制难点 → 试飞取证 → 商业运营 → 未来", "style_brief": "深色底，庄重的航空工业感"},
    "tea": {"title": "中国茶文化入门：六大茶类", "audience": "茶艺爱好者和初学者", "goal": "分清六大茶类和基本冲泡方法",
            "storyline": "茶的起源 → 六大茶类 → 冲泡要点 → 茶与生活", "style_brief": ""},
}

DENSE = [
    {"layout": "bullets", "title": "前提：攻破指在可接受成本内分解 2048 位模数",
     "lead": "目前公开的分解纪录是 829 位的 RSA-250，用了约 2700 个 CPU 核年，离 2048 位还有很远的距离。",
     "points": ["2020 年 RSA-250 被分解，用了约 2700 个 CPU 核年，离 2048 位仍有好几个数量级的差距，目前没有已知的算法突破",
                "假设场景：某种 AI 辅助的数域筛法把分解 2048 位模数的成本降到一台服务器运行数周，攻击门槛从国家级降到普通团伙",
                "ECC、AES、SHA-2 等其他算法在本页假设中不受影响，只讨论 RSA 单独失效之后在各个系统里引发的连锁反应",
                "公钥本来就是公开的：一旦能低成本分解，所有历史上签发过和正在使用的 RSA 密钥会在同一时间全部暴露",
                "受影响的不只是网站，还包括 VPN、邮件加密、代码签名、智能卡、硬件安全模块等大量长期运行的系统",
                "很多设备的根证书和固件签名密钥写死在芯片里，无法远程更新，替换周期往往要以五到十年来计算"],
     "takeaway": "RSA 失效不是单点漏洞，而是所有用 RSA 的系统同时失去信任根。", "notes": "内容多的要点页。"},
    {"layout": "cards", "title": "四类数据和凭证面临不同程度的风险",
     "items": [{"title": "历史密文", "text": "用 RSA 交换密钥、没有前向保密的旧连接，被截获并长期保存的流量可以事后批量解密，医疗和外交数据首当其冲。"},
               {"title": "在线身份", "text": "TLS 证书、SSH 主机密钥和客户端证书都可被伪造，中间人攻击变得容易且难以察觉，用户看到的仍是正常的锁形图标。"},
               {"title": "软件信任", "text": "代码签名和固件签名可被冒充，恶意更新可以通过系统的验证进入手机、路由器和工控设备，而且很难被事后发现。"},
               {"title": "法律效力", "text": "电子合同、电子签章和电子发票依赖 RSA 签名的不可抵赖性，签名可伪造后，已签署文件的法律效力会受到质疑。"}],
     "takeaway": "越是需要长期保存或长期可信的东西，受到的冲击越大。", "notes": "内容多的卡片页。"},
]


def deck_contents() -> list[dict]:
    cs = [copy.deepcopy(c) for c in sample_contents("sample")]
    at = next(i for i, c in enumerate(cs) if c["layout"] == "end")
    return cs[:at] + copy.deepcopy(DENSE) + cs[at:]


def sample_images() -> dict:
    from PIL import Image, ImageDraw
    d = OUT / "data" / "assets"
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


def jload(name: str):
    return json.loads((OUT / name).read_text(encoding="utf-8"))


def jsave(name: str, obj) -> None:
    OUT.mkdir(exist_ok=True)
    (OUT / name).write_text(json.dumps(obj, ensure_ascii=False, indent=1), encoding="utf-8")


# ------------------------------------------------------------------------------------------------ V1
def cmd_style(args):
    with cf.ThreadPoolExecutor(3) as ex:
        res = dict(zip(OUTLINES, ex.map(lambda k: fl.call_style(OUTLINES[k]), OUTLINES)))
    from app.layout.color import contrast, luminance
    for k, r in res.items():
        s = r["style"]
        p = s["palette"]
        r["check"] = {"dark": luminance(p["bg"]) < 0.18, "text_bg": round(contrast(p["text"], p["bg"]), 2),
                      "muted_bg": round(contrast(p["text_muted"], p["bg"]), 2)}
        print(k, r["seconds"], "s", r["input_tokens"], r["output_tokens"], s["brief"], p, s["fonts"], s["card"], r["check"], r["notes"])
    jsave("styles.json", res)


# ------------------------------------------------------------------------------------------------ V2
def cmd_design(args):
    tag, skey = args[0], args[1]
    effort = args[args.index("--effort") + 1] if "--effort" in args else "low"
    only = args[args.index("--only") + 1].split(",") if "--only" in args else None
    use_cover = "--no-cover" not in args
    style = jload("styles.json")[skey]["style"]
    tpl, theme = fl.style_template(style), fl.style_theme(style)
    images = sample_images()
    contents = deck_contents()
    for c in contents:
        errs = validate(c, set(images))
        if errs:
            print("validate:", c["layout"], errs)
    sec = section_indices(contents)
    pages = []
    for i, c in enumerate(contents):
        fb = layout_slide(c, tpl, theme, images, sec[i], slide_id=f"s{i + 1:02d}", page_index=i + 1)
        fr = fl.free_frame(c, tpl, theme, images, sec[i], i + 1)
        name = f"{i + 1:02d}-{c['layout']}" + ("-dense" if c.get("notes", "").startswith("内容多") else "")
        want = only is None or name.split("-", 1)[1] in only or c["layout"] in only
        pages.append({"n": i + 1, "name": name, "layout": c["layout"], "content": c, "fallback": fb, "frame": fr,
                      "design": None, "skip": fr is None or not want})
    todo = [p for p in pages if not p["skip"]]
    cover = next((p for p in todo if p["layout"] == "cover"), None)
    t0 = time.time()

    def run(p, cover_html=None):
        p["started"] = round(time.time() - t0, 1)
        r = fl.design_page(p["frame"], p["content"], style["brief"], images, tpl, theme, effort=effort, cover_html=cover_html)
        p["design"], p["done"] = r, round(time.time() - t0, 1)
        a = r["attempts"]
        print(f"{p['name']:22s} use={r['use']} " + " | ".join(f"{x.get('seconds')}s hard={len(x['hard'])} soft={len(x['soft'])}" for x in a), flush=True)
        return p

    with cf.ThreadPoolExecutor(4) as ex:
        first = [p for p in todo if p["layout"] not in fl.FULL_LAYOUTS or p is cover]
        futs = {ex.submit(run, p): p for p in first}
        later = [p for p in todo if p not in first]
        if cover is not None:
            cf.wait([f for f, p in futs.items() if p is cover])
            ch = None
            if use_cover and cover["design"]["use"] is not None:
                ch = fl.to_html(cover["design"]["attempts"][cover["design"]["use"]]["elements"], {"x": 0, "y": 0, "w": 1280, "h": 720})
            futs.update({ex.submit(run, p, ch): p for p in later})
        else:
            futs.update({ex.submit(run, p): p for p in later})
        cf.wait(futs)
        for f in futs:
            f.result()
    wall = round(time.time() - t0, 1)
    print("wall", wall, "s")
    jsave(f"v2-{tag}.json", {"tag": tag, "style_key": skey, "style": style, "effort": effort, "cover_ref": use_cover,
                             "wall": wall, "template": tpl, "theme": theme, "images": images, "pages": pages})


def final_slide(p: dict) -> tuple[dict, bool]:
    d = p.get("design")
    if not d or d["use"] is None:
        return p["fallback"], False
    els = d["attempts"][d["use"]]["elements"]
    fr = p["frame"]
    s = copy.deepcopy(p["fallback"])
    s["elements"] = fl.compose(fr, els)
    s["background"] = {"image": None, "color": fr["background"]["color"]}
    s["free"] = {"body": fr["body"]}
    s["overflow"] = False
    return s, True


# ------------------------------------------------------------------------------------------------ V3: screenshots
def esc(s: str) -> str:
    return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def text_html(el: dict, box: str) -> str:
    """Rich text as task doc 5.1 (per-paragraph size / colour / weight / font / line height / space before; runs)."""
    t = el["text"]
    jc = {"top": "flex-start", "middle": "center", "bottom": "flex-end"}[t.get("valign", "top")]
    st = (f"{box}font-family:'{t['font']}';font-size:{t['size']}px;line-height:{t['line_height']};color:{t['color']};"
          f"font-weight:{700 if t.get('bold') else 400};text-align:{t['align']};justify-content:{jc}")
    ps = []
    for i, p in enumerate(t["paragraphs"]):
        size = p.get("size", t["size"])
        s = (f"font-size:{size}px;line-height:{p.get('line_height', t['line_height'])};color:{p.get('color', t['color'])};"
             f"font-weight:{700 if p.get('bold', t.get('bold')) else 400};font-family:'{p.get('font', t['font'])}';")
        gap = f"{p['space_before']}px" if "space_before" in p and i else ("0.5em" if i and p.get("bullet") else "")
        s += f"margin-top:{gap}" if gap else ""
        if p.get("runs"):
            inner = ""
            for r in p["runs"]:
                rs = ("font-weight:" + ("700" if r["bold"] else "400") + ";" if "bold" in r else "") + (f"color:{r['color']}" if r.get("color") else "")
                inner += f"<span style=\"{rs}\">{esc(r['text'])}</span>"
        else:
            inner = esc(p["text"])
        ps.append(f"<p class=\"{'b' if p.get('bullet') else ''}\" style=\"{s}\">{inner}</p>")
    return f"<div class='el txt' style=\"{st}\"><div>{''.join(ps)}</div></div>"


def page_html(slide: dict) -> str:
    import probe
    probe.text_html = text_html
    return probe.page_html(slide["background"], [(slide["elements"], 0, 0)])


class Handler(http.server.SimpleHTTPRequestHandler):
    def translate_path(self, path):
        p = path.split("?")[0]
        if p == "/assets/sample.png":
            return str(OUT / "data" / "assets" / "sample.png")
        return super().translate_path(path)

    def log_message(self, *a):
        pass


def screenshots(jobs: list[tuple[dict, Path]]) -> None:
    from playwright.sync_api import sync_playwright
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(Handler, directory=str(ROOT)))
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    tmp = OUT / "_html"
    tmp.mkdir(parents=True, exist_ok=True)
    base = f"http://127.0.0.1:{srv.server_address[1]}/experiments/07-free-layout/out/_html/"
    with sync_playwright() as pw:
        br = pw.chromium.launch()
        pg = br.new_page(viewport={"width": 1280, "height": 720})
        for slide, png in jobs:
            f = tmp / (png.stem + ".html")
            f.write_text(page_html(slide), encoding="utf-8")
            pg.goto(base + f.name)
            pg.evaluate("document.fonts.ready")
            pg.wait_for_timeout(150)
            png.parent.mkdir(parents=True, exist_ok=True)
            pg.screenshot(path=str(png))
        br.close()
    srv.shutdown()
    shutil.rmtree(tmp, ignore_errors=True)


def overview(pngs: list[Path], out: Path, cols: int = 4, w: int = 480) -> None:
    from PIL import Image, ImageDraw
    h = w * 9 // 16
    rows = (len(pngs) + cols - 1) // cols
    sheet = Image.new("RGB", (cols * (w + 8) + 8, rows * (h + 30) + 8), "#808080")
    d = ImageDraw.Draw(sheet)
    for i, p in enumerate(pngs):
        im = Image.open(p).convert("RGB").resize((w, h))
        x, y = 8 + (i % cols) * (w + 8), 8 + (i // cols) * (h + 30)
        sheet.paste(im, (x, y))
        d.text((x, y + h + 4), p.stem, fill="#FFFFFF")
    sheet.save(out)


def cmd_shot(args):
    tag = args[0]
    run = jload(f"v2-{tag}.json")
    d = OUT / tag
    jobs, final = [], []
    for p in run["pages"]:
        jobs.append((p["fallback"], d / f"{p['name']}-engine.png"))
        s, free = final_slide(p)
        if free:
            jobs.append((s, d / f"{p['name']}-free.png"))
        final.append(d / f"{p['name']}-{'free' if free else 'engine'}.png")
    screenshots(jobs)
    overview(final, OUT / f"{tag}-overview.png")
    print("screenshots in", d)


# ------------------------------------------------------------------------------------------------ V3: export + checks
def deck_of(run: dict) -> dict:
    return {"id": run["tag"], "title": f"Phase 0 {run['tag']}", "template_id": "plain", "theme": run["theme"],
            "gen_mode": "html", "slides": [final_slide(p)[0] for p in run["pages"]]}


def check_editable(deck: dict, path: Path) -> list[str]:
    """Experimental version of scripts/check_pptx_editable.py (task doc 6.5)."""
    from pptx import Presentation
    from pptx.enum.shapes import MSO_SHAPE_TYPE
    prs = Presentation(str(path))
    probs = []
    for n, (s, sl) in enumerate(zip(deck["slides"], prs.slides), 1):
        shapes = list(sl.shapes)
        texts = [e for e in s["elements"] if e["type"] == "text"]
        boxes = [x for x in shapes if x.shape_type == MSO_SHAPE_TYPE.TEXT_BOX]
        if len(texts) != len(boxes):
            probs.append(f"p{n}: {len(texts)} text elements, {len(boxes)} text boxes")
        for e, b in zip(texts, boxes):
            if [p["text"] for p in e["text"]["paragraphs"]] != [p.text for p in b.text_frame.paragraphs]:
                probs.append(f"p{n}: text differs in {b.name}")
        rects = sum(1 for e in s["elements"] if e["type"] == "shape" and e["shape"]["kind"] != "line")
        lines = sum(1 for e in s["elements"] if e["type"] == "shape" and e["shape"]["kind"] == "line")
        auto = sum(1 for x in shapes if x.shape_type == MSO_SHAPE_TYPE.AUTO_SHAPE)
        conn = sum(1 for x in shapes if x.__class__.__name__ == "Connector")
        if rects != auto or lines != conn:
            probs.append(f"p{n}: shapes {rects}/{auto} lines {lines}/{conn}")
        pics = [x for x in shapes if x.shape_type == MSO_SHAPE_TYPE.PICTURE]
        want = sum(1 for e in s["elements"] if e["type"] in ("image", "icon"))
        if len(pics) != want:
            probs.append(f"p{n}: {len(pics)} pictures, {want} image+icon elements")
        for x in pics:
            if x.width * x.height >= 0.9 * prs.slide_width * prs.slide_height:
                probs.append(f"p{n}: full-page picture {x.name}")
        for x in shapes:
            if x.shape_type in (MSO_SHAPE_TYPE.GROUP, MSO_SHAPE_TYPE.EMBEDDED_OLE_OBJECT, MSO_SHAPE_TYPE.LINKED_OLE_OBJECT):
                probs.append(f"p{n}: {x.shape_type} {x.name}")
    return probs


def wps_edit(path: Path) -> dict:
    """Open the PPTX in the app behind PowerPoint.Application (WPS here), change a text, move a card, recolour it, save, reopen."""
    import pythoncom
    import win32com.client
    from pptx import Presentation
    src = path.with_name(path.stem + "-wps.pptx")
    shutil.copy(path, src)
    pythoncom.CoInitialize()
    app = win32com.client.DispatchEx("PowerPoint.Application")
    log = {"app": None, "edits": []}
    try:
        log["app"] = str(app.Name)
        pres = app.Presentations.Open(str(src.resolve()), False, False, False)
        for i in range(1, pres.Slides.Count + 1):
            sl = pres.Slides(i)
            txt = card = None
            for j in range(1, sl.Shapes.Count + 1):
                sh = sl.Shapes(j)
                if sh.Name.startswith("free:") and sh.HasTextFrame and sh.TextFrame.HasText and txt is None and sh.Type == 17:
                    txt = sh
                if sh.Name.startswith("free:") and sh.Type == 1 and sh.Width > 90 and card is None:
                    card = sh
            if txt is not None:
                old = txt.TextFrame.TextRange.Paragraphs(1).Text.strip()
                txt.TextFrame.TextRange.Paragraphs(1).Text = "【WPS改】" + old
                log["edits"].append({"slide": i, "kind": "text", "name": txt.Name, "new": "【WPS改】" + old})
            if card is not None:
                card.Left = card.Left + 30
                card.Fill.ForeColor.RGB = 0x3355FF  # BGR
                log["edits"].append({"slide": i, "kind": "move+fill", "name": card.Name, "left": card.Left})
        pres.Save()
        pres.Close()
    finally:
        try:
            app.Quit()
        except Exception:  # noqa: BLE001
            pass
        pythoncom.CoUninitialize()
    prs = Presentation(str(src))
    ok = 0
    for e in log["edits"]:
        sl = prs.slides[e["slide"] - 1]
        sh = next((x for x in sl.shapes if x.name == e["name"]), None)
        if sh is None:
            e["after"] = "missing"
            continue
        if e["kind"] == "text":
            e["after"] = sh.text_frame.paragraphs[0].text
            ok += e["after"].strip() == e["new"]
        else:
            e["after"] = {"left_pt": round(sh.left / 12700, 1), "fill": str(sh.fill.fore_color.rgb)}
            ok += abs(sh.left / 12700 - e["left"]) < 1 and str(sh.fill.fore_color.rgb) == "FF5533"
    log["verified"], log["total"] = ok, len(log["edits"])
    return log


def cmd_export(args):
    from app.services.assets import resolve_src
    from app.services.pptx_export import export_deck
    tag = args[0]
    run = jload(f"v2-{tag}.json")
    deck = deck_of(run)
    out = OUT / f"{tag}.pptx"
    export_deck(deck, out, resolve_src)
    probs = check_editable(deck, out)
    res = {"pptx": out.name, "slides": len(deck["slides"]), "problems": probs}
    print("object check:", "ok" if not probs else probs)
    if "--wps" in args:
        res["wps"] = wps_edit(out)
        print("wps:", res["wps"]["app"], res["wps"]["verified"], "/", res["wps"]["total"])
    jsave(f"export-{tag}.json", res)


# ------------------------------------------------------------------------------------------------ summary
def page_stats(p: dict) -> dict:
    d = p["design"]
    a = d["attempts"]
    fr = p["frame"]
    use = d["use"]
    final = a[use]["elements"] if use is not None else []
    cards = [e for e in final if fl.is_card(e, ellipse=False) and e["shape"].get("fill")]
    areas = [e["w"] * e["h"] for e in cards]
    uneven = len(areas) >= 2 and max(areas) > 1.15 * min(areas)
    rich = any(pp.get("runs") for e in final if e["type"] == "text" for pp in e["text"]["paragraphs"])
    return {"name": p["name"], "kind": fr["kind"], "a": a, "use": use, "uneven": uneven, "rich": rich, "n_el": len(final)}


def cmd_summary(args):
    for tag in args:
        run = jload(f"v2-{tag}.json")
        rows = [page_stats(p) for p in run["pages"] if p.get("design")]
        print(f"\n### {tag}（风格 {run['style_key']}，{run['effort']}，封面参考 {'有' if run['cover_ref'] else '无'}，并发 4，总用时 {run['wall']} 秒）\n")
        print("| 页 | 种类 | 第 1 版 用时 / 输入 / 输出 token | 第 1 版 硬 / 轻 | 第 2 版 用时 / 硬 / 轻 | 采用 | 修正（加高 / 缩放 / 对比度） | 记录的改写 | 元素 | 不等卡片 / 局部样式 |")
        print("|---|---|---|---|---|---|---|---|---|---|")
        for r in rows:
            a1 = r["a"][0]
            a2 = r["a"][1] if len(r["a"]) > 1 else None
            u = r["a"][r["use"]] if r["use"] is not None else a1
            st = u.get("stats", {})
            use = {0: "第 1 版", 1: "第 2 版", None: "兜底页"}[r["use"]]
            print(f"| {r['name']} | {r['kind']} | {a1.get('seconds')} / {a1.get('input_tokens')} / {a1.get('output_tokens')} | "
                  f"{len(a1['hard'])} / {len(a1['soft'])} | "
                  + (f"{a2.get('seconds')} / {len(a2['hard'])} / {len(a2['soft'])}" if a2 else "—")
                  + f" | {use} | {st.get('grown', '-')} / {st.get('scale', '-')} / {st.get('contrast', '-')} | {len(u.get('notes', []))} | {r['n_el']} | "
                  f"{'是' if r['uneven'] else '否'} / {'是' if r['rich'] else '否'} |")
        n = len(rows)
        v1ok = sum(1 for r in rows if not r["a"][0]["hard"])
        bad = sum(1 for r in rows if r["use"] is None)
        full = [r for r in rows if r["kind"] == "full"]
        content = [r for r in rows if r["kind"] == "content" and r["use"] is not None]
        tin = sum(x.get("input_tokens") or 0 for r in rows for x in r["a"])
        tout = sum(x.get("output_tokens") or 0 for r in rows for x in r["a"])
        calls = sum(len(r["a"]) for r in rows)
        print(f"\n- 设计的页面 {n}；第 1 版没有硬性问题 {v1ok}（{100 * v1ok / n:.0f}%）；重做后仍有硬性问题（兜底）{bad}（{100 * bad / n:.0f}%）")
        print(f"- 整页设计 {len(full)} 页，没有硬性问题（采用模型版）{sum(1 for r in full if r['use'] is not None)}")
        print(f"- 内容页模型版 {len(content)} 页，用到不等卡片或局部样式 {sum(1 for r in content if r['uneven'] or r['rich'])}")
        print(f"- 调用 {calls} 次，输入 {tin} token，输出 {tout} token")
        print("\n问题明细（第 1 版 → 第 2 版）：")
        for r in rows:
            for k, x in enumerate(r["a"], 1):
                for s in x["hard"]:
                    print(f"  - {r['name']} 第{k}版 硬：{s[:110]}")
                for s in x["soft"]:
                    print(f"  - {r['name']} 第{k}版 轻：{s[:110]}")
        notes = {}
        for r in rows:
            for x in r["a"]:
                for s in x.get("notes", []):
                    key = s.split("：")[0][:30]
                    notes[key] = notes.get(key, 0) + 1
        print("\n改写记录（notes）出现次数：", dict(sorted(notes.items(), key=lambda kv: -kv[1])[:15]))


if __name__ == "__main__":
    {"style": cmd_style, "design": cmd_design, "shot": cmd_shot, "export": cmd_export, "summary": cmd_summary}[sys.argv[1]](sys.argv[2:])
