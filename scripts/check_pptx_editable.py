"""Check that an exported PPTX is editable (v0.3.1 task doc 6.5): every text element is a native text box with the same
paragraphs (and the same runs, bold and colours for mixed paragraphs), every rect / ellipse an AutoShape, every line a
connector, the pictures are exactly the image and icon elements, and there are no groups, OLE objects or full-page pictures.
Works for template decks too (background images are slide backgrounds, not pictures).

usage: python scripts/check_pptx_editable.py DECK.json EXPORTED.pptx      (exit code 1 when there are problems)
As a library: problems(deck: dict, pptx_path) -> list[str]
"""
import json
import sys
from pathlib import Path

from pptx import Presentation
from pptx.enum.shapes import MSO_SHAPE_TYPE

FORBIDDEN = (MSO_SHAPE_TYPE.GROUP, MSO_SHAPE_TYPE.EMBEDDED_OLE_OBJECT, MSO_SHAPE_TYPE.LINKED_OLE_OBJECT)


def _hex(c) -> str | None:
    return ("#" + c.lstrip("#")[:6]).upper() if c else None


def _run_style(run) -> tuple[bool, str | None]:
    f = run.font
    col = str(f.color.rgb) if f.color is not None and f.color.type is not None else None
    return bool(f.bold), _hex(col)


def problems(deck: dict, pptx_path) -> list[str]:
    prs = Presentation(str(pptx_path))
    out: list[str] = []
    if len(prs.slides) != len(deck["slides"]):
        out.append(f"页数不同：Deck {len(deck['slides'])} 页，PPTX {len(prs.slides)} 页")
    full = prs.slide_width * prs.slide_height
    for n, (s, sl) in enumerate(zip(deck["slides"], prs.slides), 1):
        shapes = list(sl.shapes)
        by_id = {}
        for x in shapes:
            if x.shape_type in FORBIDDEN:
                out.append(f"第 {n} 页：有 {x.shape_type} 对象 {x.name}")
            by_id[x.name.rsplit(":", 1)[-1]] = x
        pics = [x for x in shapes if x.shape_type == MSO_SHAPE_TYPE.PICTURE]
        for x in pics:
            if x.width * x.height >= 0.9 * full:
                out.append(f"第 {n} 页：有占满整页的图片 {x.name}")
        want_pics = sum(1 for e in s["elements"] if e["type"] in ("image", "icon"))
        if len(pics) != want_pics:
            out.append(f"第 {n} 页：图片对象 {len(pics)} 个，图片和图标元素 {want_pics} 个")
        for e in s["elements"]:
            x = by_id.get(e["id"])
            label = f"第 {n} 页 {e['type']} {e['id']}"
            if x is None:
                if e["type"] in ("text", "shape"):
                    out.append(f"{label}：PPTX 里找不到对应的对象")
                continue
            if e["type"] == "text":
                if x.shape_type != MSO_SHAPE_TYPE.TEXT_BOX:
                    out.append(f"{label}：不是文本框（{x.shape_type}）")
                    continue
                t = e["text"]
                ps = x.text_frame.paragraphs
                if [p["text"] for p in t["paragraphs"]] != [p.text for p in ps]:
                    out.append(f"{label}：各段文字不同")
                    continue
                for i, (p, q) in enumerate(zip(t["paragraphs"], ps)):
                    pbold = p.get("bold", t.get("bold", False))
                    pcol = p.get("color", t.get("color"))
                    want = [(bool(r.get("bold", pbold)), _hex(r.get("color", pcol))) for r in (p.get("runs") or [{"text": p["text"]}])]
                    got = [_run_style(r) for r in q.runs]
                    if len(want) != len(got):
                        out.append(f"{label} 第 {i + 1} 段：片段 {len(want)} 个，run {len(got)} 个")
                    elif want != got:
                        out.append(f"{label} 第 {i + 1} 段：粗细或颜色不同 {want} / {got}")
            elif e["type"] == "shape":
                if e["shape"]["kind"] == "line":
                    if x.__class__.__name__ != "Connector":
                        out.append(f"{label}：直线不是连接线")
                elif x.shape_type != MSO_SHAPE_TYPE.AUTO_SHAPE:
                    out.append(f"{label}：{e['shape']['kind']} 不是自选图形（{x.shape_type}）")
            elif x.shape_type != MSO_SHAPE_TYPE.PICTURE:
                out.append(f"{label}：不是图片对象（{x.shape_type}）")
    return out


def main():
    deck = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
    probs = problems(deck, sys.argv[2])
    for p in probs:
        print(p)
    print("没有问题" if not probs else f"{len(probs)} 个问题")
    sys.exit(1 if probs else 0)


if __name__ == "__main__":
    main()
