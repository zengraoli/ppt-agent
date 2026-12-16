"""Q5: which features work with DeepSeek as the main model. One probe per feature, through the same HTTP API as the page.

usage: python experiments/06-deepseek-agent/q5_probes.py MODEL PROBE[,PROBE...] [--port N --data NAME] [--deck-conv CONV]
PROBE: describe_image | summarize | annotate_snapshot | template_import | read_image | read_pdf_pages | news_images |
       compact | ai_image | template_workshop | state_block
Test inputs are generated from this experiment's own output (slide renders of out/deepseek-flash/S2_r1); no private file
is copied into the repository. Results are appended to out/q5.jsonl and printed.
"""
import base64
import io
import json
import sqlite3
import sys
import time
from pathlib import Path

from PIL import Image

from common import OUT, ROOT, log_jsonl
from run_scenario import Runner

SLIDES = OUT / "deepseek-flash" / "S2_r1" / "slides"


def arg(name, default=None):
    return sys.argv[sys.argv.index(name) + 1] if name in sys.argv else default


def png_bytes(i: int) -> bytes:
    return (SLIDES / f"slide{i:02d}.png").read_bytes()


def pdf_bytes() -> bytes:
    ims = [Image.open(SLIDES / f"slide{i:02d}.png").convert("RGB") for i in (1, 4, 5)]
    buf = io.BytesIO()
    ims[0].save(buf, "PDF", save_all=True, append_images=ims[1:], resolution=96)
    return buf.getvalue()


def db_rows(run: Runner, sql: str, params=()):
    db = sqlite3.connect(f"file:{ROOT / 'data' / 'exp' / run.data / 'app.db'}?mode=ro", uri=True)
    try:
        return db.execute(sql, params).fetchall()
    finally:
        db.close()


def upload(run: Runner, cid: str, name: str, data: bytes) -> dict:
    r = run.c.post(f"/api/conversations/{cid}/files", files={"file": (name, data)})
    r.raise_for_status()
    fid = r.json()["id"]
    for _ in range(240):
        f = run.c.get(f"/api/files/{fid}").json()
        if f["status"] != "parsing":
            return f
        time.sleep(0.5)
    return f


def turn_summary(run: Runner, cid: str, events: list) -> dict:
    msgs = run.conv(cid)["messages"]
    texts = [m["content"].get("text") for m in msgs if m["kind"] == "text" and m["role"] == "assistant"]
    results = [{"tool": m["content"].get("name"), "output": (m["content"].get("output") or "")[:300], "attach": m["content"].get("attach")}
               for m in msgs if m["kind"] == "tool_result"]
    return {"tools": [d.get("label") for e, d in events if e == "tool_start"],
            "failed": [d.get("label") for e, d in events if e == "tool_end" and not d.get("ok")],
            "errors": [d.get("message") for e, d in events if e == "error"], "tool_results": results[-4:],
            "reply": (texts[-1] or "")[:400] if texts else None}


def p_describe_image(run):
    cid = run.c.post("/api/conversations", json={}).json()["id"]
    f = upload(run, cid, "slide04.png", png_bytes(4))
    row = db_rows(run, "select role, summary, status, meta_json from files where id = ?", (f["id"],))[0]
    return {"status": row[2], "role": row[0], "summary": row[1], "error": json.loads(row[3] or "{}").get("error")}


def p_summarize(run):
    rows = db_rows(run, "select f.name, f.status, length(f.summary), substr(f.summary, 1, 160) from files f where f.kind = 'document' and f.summary is not null order by f.created_at desc limit 4")
    return {"documents": [{"name": n, "status": s, "summary_chars": l, "summary_head": h} for n, s, l, h in rows]}


def p_read_image(run):
    cid = run.c.post("/api/conversations", json={}).json()["id"]
    f = upload(run, cid, "slide04.png", png_bytes(4))
    ev = run.turn(cid, {"text": "先用 read_file 看一下这张图，然后告诉我：页面标题是什么？里面出现了哪几个数字？只回答，不要做 PPT。", "file_ids": [f["id"]]}, "read_image")
    return {"file_role": f.get("role"), **turn_summary(run, cid, ev)}


def p_read_pdf_pages(run):
    cid = run.c.post("/api/conversations", json={}).json()["id"]
    f = upload(run, cid, "three_slides.pdf", pdf_bytes())
    ev = run.turn(cid, {"text": "用 read_file 看这个 PDF 第 1 页的原样页面（指定 pages=[1]，看图像不是文字），告诉我它的背景颜色和标题位置。只回答，不要做 PPT。",
                        "file_ids": [f["id"]]}, "read_pdf")
    return {"file_status": f.get("status"), **turn_summary(run, cid, ev)}


def p_annotate_snapshot(run):
    """Annotation with a page snapshot, through the API (the page sends the same body)."""
    src = arg("--deck-conv")
    conv = run.conv(src)
    deck = run.deck(conv["deck_id"])
    s = deck["slides"][2]
    snap = "data:image/png;base64," + base64.b64encode(png_bytes(3)).decode()
    before = json.dumps(s, ensure_ascii=False)
    ev = run.turn(src, {"annotations": [{"id": "q5a1", "slide_id": s["id"], "slide_index": 3, "x": 0.2, "y": 0.15, "text": "这一页标题改短一点，不超过 10 个字",
                                         "element": None}], "snapshots": [{"slide_id": s["id"], "data_url": snap}]}, "annotate")
    after = run.deck(conv["deck_id"])
    s2 = next((x for x in after["slides"] if x["id"] == s["id"]), None)
    import metrics
    return {"changed": before != json.dumps(s2, ensure_ascii=False), "title": [metrics.slide_title(s), metrics.slide_title(s2) if s2 else None],
            **turn_summary(run, src, ev)}


def p_template_import(run):
    """Page types chosen when importing the S1 template on this instance (import_report.pages)."""
    out = []
    for t in sorted((ROOT / "data" / "exp" / run.data / "templates").glob("*/template.json")):
        j = json.loads(t.read_text(encoding="utf-8"))
        r = j.get("import_report") or {}
        out.append({"id": t.parent.name, "name": j.get("name"), "pages": r.get("pages"), "seconds": r.get("seconds"), "notes": r.get("notes")})
    return {"imported": out}


def p_news_images(run):
    cid = run.c.post("/api/conversations", json={}).json()["id"]
    ev = run.turn(cid, {"text": "做一份 6 页左右介绍 C919 大飞机的PPT，给中学生看，不要提问，直接出大纲"}, "intake")
    outline = next((d["outline"] for e, d in ev if e == "outline"), None)
    if not outline:
        return {"stuck": "outline", **turn_summary(run, cid, ev)}
    outline["image_mode"] = "news"
    t0 = time.time()
    ev = run.turn(cid, {"outline_approval": outline}, "generate_news")
    msgs = run.conv(cid)["messages"]
    news = [m["content"].get("output", "")[:600] for m in msgs if m["kind"] == "tool_result" and m["content"].get("name") == "find_news_images"]
    deck_id = run.conv(cid).get("deck_id")
    imgs = 0
    if deck_id:
        imgs = sum(1 for s in run.deck(deck_id)["slides"] for e in s["elements"] if e["type"] == "image" and not e.get("locked"))
    return {"conv": cid, "seconds": round(time.time() - t0, 1), "news_results": news, "images_in_deck": imgs, **turn_summary(run, cid, ev)}


def p_compact(run):
    cid = run.c.post("/api/conversations", json={}).json()["id"]
    qs = ["我叫小林，在一所中学教物理。先记住这一点，简单回复就行。", "一句话：什么是 RSA？", "一句话：什么是对称加密？", "一句话：什么是哈希？",
          "一句话：什么是数字签名？", "一句话：HTTPS 用到了哪些密码学？", "一句话：什么是后量子密码？", "一句话：量子计算机现在能破解 RSA 吗？",
          "我叫什么？教什么科目？只回答这两点。"]
    turns = []
    for q in qs:
        ev = run.turn(cid, {"text": q}, "chat")
        turns.append({"q": q[:20], "errors": [d.get("message") for e, d in ev if e == "error"], "usage": next((d.get("usage") for e, d in ev if e == "done"), None)})
    rows = db_rows(run, "select summary from conversations where id = ?", (cid,))
    compacted = db_rows(run, "select count(*) from messages where conversation_id = ? and compacted = 1", (cid,))[0][0]
    msgs = run.conv(cid)["messages"]
    last = [m["content"].get("text") for m in msgs if m["kind"] == "text" and m["role"] == "assistant"][-1]
    return {"conv": cid, "compacted_messages": compacted, "summary": (rows[0][0] or "")[:400], "last_answer": last[:200],
            "turn_input_tokens": [t["usage"]["input_tokens"] if t["usage"] else None for t in turns], "errors": [t["errors"] for t in turns if t["errors"]]}


def p_ai_image(run):
    src = arg("--deck-conv")
    ev = run.turn(src, {"text": "给第 3 页配一张 AI 生成的插图（用 generate_image），放在页面上。"}, "ai_image")
    return turn_summary(run, src, ev)


def p_template_workshop(run):
    events = []
    with run.c.stream("POST", "/api/templates/generate", json={"style_text": "清新的蓝白色科技风", "name": "实验"}) as r:
        status = r.status_code
        ev = None
        for line in r.iter_lines():
            if line.startswith("event:"):
                ev = line[6:].strip()
            elif line.startswith("data:"):
                events.append((ev, json.loads(line[5:])))
    return {"http": status, "events": [(e, d.get("label") or d.get("message")) for e, d in events][-6:]}


def p_state_block(run):
    """After the outline is approved, ask the agent what stage it is in and which outline is confirmed (v4-pro treats the
    developer state block as a user message)."""
    src = arg("--deck-conv")
    conv = run.conv(src)
    ev = run.turn(src, {"text": "不用修改。请只回答：现在处在哪个阶段（提问 / 大纲 / 已生成 PPT）？已确认的大纲标题是什么？一共几页？"}, "state")
    return {"outline_title": (conv.get("outline") or {}).get("title"), "pages": len(run.deck(conv["deck_id"])["slides"]), **turn_summary(run, src, ev)}


def main():
    model = sys.argv[1]
    run = Runner(model, arg("--data"), int(arg("--port")) if arg("--port") else None)
    for name in sys.argv[2].split(","):
        t0 = time.time()
        try:
            res = globals()[f"p_{name}"](run)
        except Exception as e:  # noqa: BLE001
            res = {"exception": f"{type(e).__name__}: {e}"}
        rec = {"model": model, "probe": name, "seconds": round(time.time() - t0, 1), **res}
        log_jsonl("q5.jsonl", rec)
        print("Q5", json.dumps(rec, ensure_ascii=False)[:3000], flush=True)


if __name__ == "__main__":
    main()
