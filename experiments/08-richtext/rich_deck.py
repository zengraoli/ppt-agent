"""A small deck with mixed-style text boxes (v0.3.1 task doc 4.1 / 5.1) for R2 (rendering), R4 (editor) and R6 (browser vs WPS).

    python rich_deck.py json            # -> out/rich.json (Deck JSON)
    python rich_deck.py seed            # also store it as a conversation in DATA_DIR (default out/data); prints the conversation id
Box heights come from measure.text_height(), so the boxes fit the text by construction.
"""
import json
import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
OUT = HERE / "out"
ROOT = HERE.parents[1]
os.environ.setdefault("DATA_DIR", str(OUT / "data"))
sys.path.insert(0, str(ROOT / "backend"))

from app.layout.measure import text_height  # noqa: E402

SANS, SERIF, KAI = "Noto Sans SC", "Noto Serif SC", "LXGW WenKai"
INK, MUTED, ACCENT, PRIMARY = "#25303B", "#5B6673", "#C2410C", "#1D4ED8"


def tbox(eid, x, y, w, paras, size=18, color=INK, font=SANS, bold=False, lh=1.5, align="left", valign="top", pad=4):
    base = {"size": size, "color": color, "bold": bold, "font": font, "line_height": lh}
    paras = [{**base, **p} for p in paras]  # every paragraph carries its full style, like the HTML converter's output (6.4)
    t = {"font": font, "size": size, "color": color, "bold": bold, "line_height": lh, "align": align, "valign": valign, "paragraphs": paras}
    first = paras[0]
    t.update({k: first[k] for k in ("size", "color", "bold", "font", "line_height") if k in first})  # TextStyle = first paragraph (4.1)
    h = text_height(t, w)[0]
    return {"id": eid, "type": "text", "role": "free", "x": x, "y": y, "w": w, "h": int(h) + pad, "text": t}


def card(eid, x, y, w, h, fill="#F3F4F6", stroke="#D1D5DB", radius=16):
    return {"id": eid, "type": "shape", "role": "free", "x": x, "y": y, "w": w, "h": h,
            "shape": {"kind": "rect", "fill": fill, "stroke": stroke, "stroke_width": 1, "radius": radius}}


def slide1():
    els = [card("c1", 64, 64, 560, 592), card("c2", 656, 64, 560, 592, fill="#FFF7ED", stroke="#FDBA74")]
    els.append(tbox("t1", 88, 88, 512, [
        {"text": "情景前提", "size": 30, "bold": True, "font": SERIF, "color": PRIMARY, "line_height": 1.2},
        {"text": "以常见的 RSA-2048 为例：假设 AI 能以现实可承担的成本完成分解。", "space_before": 14,
         "runs": [{"text": "以常见的 "}, {"text": "RSA-2048", "bold": True, "color": ACCENT}, {"text": " 为例：假设 AI 能以现实可承担的成本完成分解。"}]},
        {"text": "历史流量可以事后批量解密", "bullet": True, "space_before": 12,
         "runs": [{"text": "历史流量", "color": ACCENT}, {"text": "可以事后批量解密"}]},
        {"text": "证书和签名可以被伪造", "bullet": True},
        {"text": "注：本页只讨论 RSA 单独失效的情况。", "size": 14, "color": MUTED, "space_before": 18, "line_height": 1.4},
    ]))
    els.append(tbox("t2", 680, 96, 512, [
        {"text": "2048", "size": 96, "bold": True, "color": ACCENT, "line_height": 1.15},
        {"text": "位模数是今天的主流密钥长度", "size": 22, "color": INK, "space_before": 8},
    ], align="center"))
    els.append(tbox("t3", 680, 330, 512, [
        {"text": "楷体段落和行距", "font": KAI, "size": 26, "line_height": 1.3},
        {"text": "这一段用较大的行距和默认字体，检查每段自己的行距是否在网页和 PPT 里一致。", "line_height": 1.9, "space_before": 6,
         "runs": [{"text": "这一段用"}, {"text": "较大的行距", "bold": True}, {"text": "和默认字体，检查每段自己的行距是否在网页和 PPT 里一致。"}]},
    ]))
    return {"id": "rich1", "layout": "cards", "content": {"layout": "cards", "title": "混排样例一"}, "background": {"color": "#FFFFFF"},
            "elements": els, "notes": "混排样例。", "free": {"body": {"x": 0, "y": 0, "w": 1280, "h": 720}}, "overflow": False}


def slide2():
    els = [card("d1", 64, 120, 1152, 520, fill="#F8FAFC", stroke="#CBD5E1", radius=8)]
    els.append(tbox("u1", 96, 40, 1088, [{"text": "第二页：右对齐、居中和片段颜色", "size": 34, "bold": True, "line_height": 1.2}]))
    els.append(tbox("u2", 96, 150, 520, [
        {"text": "要点 A：前向保密让历史会话安全", "bullet": True, "runs": [{"text": "要点 A：", "bold": True}, {"text": "前向保密让历史会话"}, {"text": "安全", "color": "#15803D"}]},
        {"text": "要点 B：静态 RSA 密钥交换要立即停用", "bullet": True, "size": 20, "runs": [{"text": "要点 B：", "bold": True}, {"text": "静态 RSA 密钥交换要"}, {"text": "立即停用", "color": ACCENT, "bold": True}]},
        {"text": "要点 C：签名迁移最慢，按十年计", "bullet": True, "color": MUTED},
    ], size=19))
    els.append(tbox("u3", 664, 150, 520, [
        {"text": "右对齐的说明文字", "size": 24, "bold": True, "font": SERIF},
        {"text": "每段字号不同，段前距不同。", "size": 16, "space_before": 10},
        {"text": "最后一段带一个加粗的词。", "size": 18, "space_before": 20, "runs": [{"text": "最后一段带一个"}, {"text": "加粗的词", "bold": True}, {"text": "。"}]},
    ], align="right"))
    els.append(tbox("u4", 96, 470, 1088, [
        {"text": "居中、垂直居中的结论", "size": 28, "bold": True, "color": PRIMARY, "line_height": 1.2},
        {"text": "越是需要长期可信的东西，受到的冲击越大。", "size": 18, "space_before": 6},
    ], align="center", valign="middle", pad=40))
    return {"id": "rich2", "layout": "bullets", "content": {"layout": "bullets", "title": "混排样例二"}, "background": {"color": "#FFFFFF"},
            "elements": els, "notes": "混排样例二。", "free": {"body": {"x": 0, "y": 0, "w": 1280, "h": 720}}, "overflow": False}


def deck() -> dict:
    return {"id": "rich-deck", "title": "混排样例", "template_id": "plain", "gen_mode": "html",
            "theme": {"palette": {"bg": "#FFFFFF", "primary": PRIMARY, "secondary": MUTED, "accent": ACCENT, "text": INK, "text_muted": MUTED},
                      "fonts": {"title": SANS, "body": SANS}},
            "slides": [slide1(), slide2()]}


def main():
    d = deck()
    OUT.mkdir(exist_ok=True)
    (OUT / "rich.json").write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")
    if sys.argv[1:] == ["seed"]:
        from app.db import SessionLocal, init_db
        from app.models import Conversation, new_id
        from app.services.deck_ops import create_deck
        init_db()
        db = SessionLocal()
        d["id"] = new_id()
        conv = Conversation(title="混排样例", stage="ready", template_id="plain")
        db.add(conv)
        db.commit()
        create_deck(db, conv, d, label="混排样例")
        db.commit()
        print(conv.id)


if __name__ == "__main__":
    main()
