"""Run one scenario against an experiment backend through the same HTTP API the web page uses.

usage: python experiments/06-deepseek-agent/run_scenario.py MODEL S1|S2|S3 RUN [--data NAME --port N --tag T]
       python experiments/06-deepseek-agent/run_scenario.py MODEL S4 RUN --from CONV_ID
--data / --port point at a differently configured instance (Q6); --tag goes into the output folder name.
MODEL: deepseek-flash | deepseek-v4-pro | gpt (ports in common.PORTS). Writes out/<MODEL>/<S>_r<RUN>/result.json,
deck.pptx and overview.png, and appends one line to out/runs.jsonl.

Flow (S1-S3): create conversation -> upload files -> send prompt -> answer questions with their defaults (max 2 extra
turns; a plain-text reply gets "按默认继续，直接给出大纲") -> outline: image_mode "none" -> approve -> export PPTX.
S4 edits an existing S2 deck: two chat edits, then two annotations sent together (browser, so the page snapshots are real).
Input files are only read (uploaded through the API); nothing is copied into the repository.
"""
import json
import sys
import time
import traceback
from pathlib import Path

import sqlite3

import httpx

import metrics
from common import OUT, PORTS, ROOT, balance, cost_usd, log_jsonl

DL = Path(r"C:\Users\Administrator\Downloads\ppt-11-23")
SCENARIOS = {
    "S1": ("用我给的ppt模板做一份10页左右的ppt，主题为：如果rsa被ai攻破以后有什么影响", [ROOT / "kimi" / "绿色小清新通用PPT模板.pptx"]),
    "S2": ("做一份 10 页左右介绍 C919 大飞机的科普PPT，给中学生看", []),
    "S3": ("根据大纲和代码，做一份《浮游花园》生成艺术课程汇报，12 页左右", [DL / "大纲.docx", DL / "代码.txt"]),
}


class Runner:
    def __init__(self, model: str, data: str | None = None, port: int | None = None):
        self.model = model
        self.data = data or model
        self.base = f"http://127.0.0.1:{port or PORTS[model]}"
        self.c = httpx.Client(base_url=self.base, timeout=httpx.Timeout(1500, connect=10), trust_env=False)
        self.turns: list[dict] = []

    def turn(self, cid: str, body: dict, label: str) -> list:
        events, t0 = [], time.time()
        with self.c.stream("POST", f"/api/conversations/{cid}/messages", json=body) as r:
            ev = None
            for line in r.iter_lines():
                if line.startswith("event:"):
                    ev = line[6:].strip()
                elif line.startswith("data:"):
                    d = json.loads(line[5:])
                    events.append((ev, d))
                    if ev in ("tool_start", "error", "done"):
                        print(f"  [{label} {time.time() - t0:6.1f}s] {ev} {d.get('label') or d.get('message') or d.get('usage')}", flush=True)
        usage = next((d.get("usage") for e, d in events if e == "done"), None)
        self.turns.append({"label": label, "seconds": round(time.time() - t0, 1), "usage": usage,
                           "cost_usd": round(cost_usd(self.model, usage), 4),
                           "errors": [d.get("message") for e, d in events if e == "error"],
                           "tools": [d.get("label") for e, d in events if e == "tool_start"],
                           "failed_tools": [d.get("label") for e, d in events if e == "tool_end" and not d.get("ok")]})
        return events

    def conv(self, cid: str) -> dict:
        """Conversation from the API, with the full message list (tool calls / results included) read from the instance's
        SQLite file in read-only mode; the API hides tool messages."""
        conv = self.c.get(f"/api/conversations/{cid}").json()
        db = sqlite3.connect(f"file:{ROOT / 'data' / 'exp' / self.data / 'app.db'}?mode=ro", uri=True)
        try:
            rows = db.execute("select seq, role, kind, content_json from messages where conversation_id = ? order by seq", (cid,)).fetchall()
        finally:
            db.close()
        conv["messages"] = [{"seq": q, "role": r, "kind": k, "content": json.loads(c)} for q, r, k, c in rows]
        return conv

    def deck(self, deck_id: str) -> dict:
        return self.c.get(f"/api/decks/{deck_id}").json()

    def export(self, deck_id: str, out: Path) -> float:
        t0 = time.time()
        r = self.c.get(f"/api/decks/{deck_id}/export.pptx")
        r.raise_for_status()
        out.write_bytes(r.content)
        return round(time.time() - t0, 1)


def overview(pptx: Path, out: Path) -> str:
    sys.path.insert(0, str(ROOT / "experiments" / "01-template-gen"))
    from render_pptx import contact_sheet, render  # noqa: PLC0415  (Office COM, i.e. WPS on this machine)
    try:
        paths = render(pptx, out.parent / "slides")
        contact_sheet(paths, out)
        return "ok"
    except Exception as e:  # noqa: BLE001
        return f"failed: {e}"


def generate(run: Runner, scen: str, res: dict, out: Path) -> str | None:
    prompt, files = SCENARIOS[scen]
    cid = run.c.post("/api/conversations", json={}).json()["id"]
    res["conv"] = cid
    print("conversation", cid, flush=True)
    ids = []
    for f in files:
        with f.open("rb") as fh:
            r = run.c.post(f"/api/conversations/{cid}/files", files={"file": (f.name, fh.read())})
        r.raise_for_status()
        ids.append(r.json()["id"])
    t0 = time.time()
    ev = run.turn(cid, {"text": prompt, "file_ids": ids}, "intake")
    res["files"] = [run.c.get(f"/api/files/{i}").json() for i in ids]
    nudges = 0
    for _ in range(3):
        if any(e == "outline" for e, _ in ev) or any(e == "error" for e, _ in ev):
            break
        qs = [d for e, d in ev if e == "questions"]
        if qs:
            answers = [{"id": q["id"], "question": q["question"],
                        "answer": next((o["label"] for o in q["options"] if o["value"] == q.get("default")), q["options"][0]["label"])}
                       for q in qs[0]["questions"]]
            ev = run.turn(cid, {"answers": answers}, "answers")
        else:
            nudges += 1
            ev = run.turn(cid, {"text": "按默认继续，直接给出大纲"}, "nudge")
    res["nudges"] = nudges
    outline = next((d["outline"] for e, d in ev if e == "outline"), None)
    if not outline:
        res["stuck_at"] = "outline"
        return None
    res["outline_s"] = round(time.time() - t0, 1)
    (out / "outline.json").write_text(json.dumps(outline, ensure_ascii=False, indent=1), encoding="utf-8")
    outline["image_mode"] = "none"
    t1 = time.time()
    ev = run.turn(cid, {"outline_approval": outline}, "generate")
    res["generate_s"] = round(time.time() - t1, 1)
    conv = run.conv(cid)
    if not conv.get("deck_id"):
        res["stuck_at"] = "generate"
        return None
    return cid


def s4(run: Runner, src: str, res: dict, out: Path) -> str | None:
    """Two chat edits and one annotation round on an existing deck (the S2 conversation is edited in place)."""
    from playwright.sync_api import sync_playwright  # noqa: PLC0415
    res["conv"] = src
    conv = run.conv(src)
    deck_id = conv["deck_id"]
    steps = []
    for text, expect in (("把第 4 页改成表格", [4]), ("第 6 页的字大一点", [6])):
        before = run.deck(deck_id)
        ev = run.turn(src, {"text": text}, text)
        after = run.deck(deck_id)
        ch = metrics.changed_pages(before, after)
        st = {"text": text, "expect": expect, **ch, "seconds": run.turns[-1]["seconds"]}
        if expect == [4] and len(after["slides"]) >= 4:
            st["page4_layout"] = [before["slides"][3]["layout"], after["slides"][3]["layout"]]
        if expect == [6] and len(after["slides"]) >= 6:
            size = lambda s: sorted({e["text"]["size"] for e in s["elements"] if e["type"] == "text" and e.get("role") not in ("title", "page_number")})  # noqa: E731
            st["page6_body_px"] = [size(before["slides"][5]), size(after["slides"][5])]
        steps.append(st)
    # annotations: pages 3 and 7 (1-based), one pin each on the title, sent together
    before = run.deck(deck_id)
    targets = [(2, "这一页标题改短一点，不超过 12 个字"), (6, "这一页再补一个具体的数字或例子")]
    with sync_playwright() as p:
        b = p.chromium.launch()
        page = b.new_page(viewport={"width": 1440, "height": 900})
        page.goto(f"{run.base}/c/{src}")
        page.wait_for_selector(".slide-canvas", timeout=60000)
        page.wait_for_timeout(1500)
        page.click("button:has-text('标注')")
        for idx, text in targets:
            page.locator("[data-testid=thumbnails] button:has(.slide-canvas)").nth(idx).click()
            page.wait_for_timeout(500)
            title = next(e for e in before["slides"][idx]["elements"] if e.get("role") == "title")
            r = page.evaluate("""(id) => { const cs = [...document.querySelectorAll('.slide-canvas')].sort((a,b)=>b.getBoundingClientRect().width-a.getBoundingClientRect().width);
              const r = cs[0].querySelector(`[data-el="${id}"]`).getBoundingClientRect(); return {x: r.x, y: r.y, w: r.width, h: r.height} }""", title["id"])
            page.mouse.click(r["x"] + min(40, r["w"] / 2), r["y"] + r["h"] / 2)
            page.wait_for_selector("textarea[placeholder='这里怎么改？']")
            page.fill("textarea[placeholder='这里怎么改？']", text)
            page.click("button:has-text('添加')")
            page.wait_for_timeout(300)
        page.screenshot(path=str(out / "annotate.png"))
        t0 = time.time()
        page.click("button:has-text('发送 2 条标注')")
        try:
            page.wait_for_selector("button[title='停止']", timeout=30000)
        except Exception:  # noqa: BLE001
            pass
        while time.time() - t0 < 900 and page.locator("button[title='停止']").count():
            page.wait_for_timeout(500)
        page.wait_for_timeout(1500)
        page.screenshot(path=str(out / "annotate_done.png"))
        b.close()
    after = run.deck(deck_id)
    msgs = run.conv(src)["messages"]
    ann = [m for m in msgs if m["kind"] == "annotations"]
    steps.append({"text": "标注 2 处（第 3、7 页）", "expect": [3, 7], **metrics.changed_pages(before, after), "seconds": round(time.time() - t0, 1),
                  "annotation_saved": bool(ann), "errors_after": [m["content"].get("message") for m in msgs[msgs.index(ann[-1]):] if m["kind"] == "error"] if ann else None,
                  "titles": [[metrics.slide_title(before["slides"][i]), metrics.slide_title(after["slides"][i])] for i, _ in targets if i < len(after["slides"])]})
    res["s4_steps"] = steps
    for st in steps:
        st["unexpected_changes"] = [p for p in st["changed"] if p not in st["expect"]] + st["added"] + st["removed"]
        st["expected_changed"] = all(p in st["changed"] for p in st["expect"])
    return src


def main():
    model, scen, rnum = sys.argv[1], sys.argv[2], sys.argv[3]
    out = OUT / model / f"{scen}_r{rnum}"
    out.mkdir(parents=True, exist_ok=True)
    arg = lambda n: sys.argv[sys.argv.index(n) + 1] if n in sys.argv else None  # noqa: E731
    run = Runner(model, arg("--data"), int(arg("--port")) if arg("--port") else None)
    if arg("--tag"):
        out = OUT / model / f"{scen}_{arg('--tag')}_r{rnum}"
        out.mkdir(parents=True, exist_ok=True)
    res = {"model": model, "scenario": scen, "run": int(rnum), "started": time.strftime("%Y-%m-%d %H:%M:%S")}
    if model != "gpt":
        try:
            res["balance_before"] = balance()["balance_infos"][0]["total_balance"]
        except Exception as e:  # noqa: BLE001
            res["balance_before"] = f"failed: {e}"
    cid = None
    try:
        cid = s4(run, sys.argv[sys.argv.index("--from") + 1], res, out) if scen == "S4" else generate(run, scen, res, out)
    except Exception as e:  # noqa: BLE001
        res["exception"] = "".join(traceback.format_exception_only(type(e), e)).strip()
        traceback.print_exc()
    res["turns"] = run.turns
    res["completed"] = bool(cid)
    cid = cid or res.get("conv")
    if cid:
        conv = run.conv(cid)
        res["template_id"] = conv.get("template_id")
        res["stage"] = conv.get("stage")
        res["stability"] = metrics.stability(conv)
        res["outline"] = metrics.outline_metrics(conv, json.loads((out / "outline.json").read_text(encoding="utf-8")) if (out / "outline.json").exists() else conv.get("outline"))
        if conv.get("deck_id"):
            deck = run.deck(conv["deck_id"])
            (out / "deck.json").write_text(json.dumps(deck, ensure_ascii=False), encoding="utf-8")
            res["quality"] = metrics.quality(conv, deck)
            try:
                res["export_s"] = run.export(conv["deck_id"], out / "deck.pptx")
                res["pptx"] = metrics.pptx_stats(out / "deck.pptx")
                res["overview"] = overview(out / "deck.pptx", out / "overview.png")
            except Exception as e:  # noqa: BLE001
                res["export_error"] = str(e)
                res["completed"] = False
        (out / "messages.json").write_text(json.dumps(conv["messages"], ensure_ascii=False, indent=1), encoding="utf-8")
    res["tokens"] = {k: sum((t["usage"] or {}).get(k, 0) for t in run.turns) for k in ("input_tokens", "output_tokens", "reasoning_tokens", "requests")}
    res["max_requests_in_turn"] = max(((t["usage"] or {}).get("requests", 0) for t in run.turns), default=0)
    res["cost_usd_est"] = round(sum(t["cost_usd"] for t in run.turns), 4)
    if model != "gpt":
        try:
            res["balance_after"] = balance()["balance_infos"][0]["total_balance"]
        except Exception as e:  # noqa: BLE001
            res["balance_after"] = f"failed: {e}"
    (out / "result.json").write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
    log_jsonl("runs.jsonl", {k: res.get(k) for k in ("model", "scenario", "run", "conv", "completed", "stuck_at", "outline_s", "generate_s",
                                                      "cost_usd_est", "balance_before", "balance_after", "exception")})
    summary = {k: res.get(k) for k in ("model", "scenario", "run", "conv", "completed", "stuck_at", "exception", "outline_s", "generate_s",
                                       "template_id", "tokens", "cost_usd_est", "balance_before", "balance_after")}
    q = res.get("quality") or {}
    summary["quality"] = {k: q.get(k) for k in ("pages", "content_pages", "avg_content_chars_json", "content_layout_kinds", "overflow_pages",
                                                "bad_titles", "source_pages", "untraced_sources", "placeholders", "notes_pages")}
    summary["pptx"] = res.get("pptx")
    summary["outline"] = res.get("outline")
    st = res.get("stability") or {}
    summary["stability"] = {k: (len(v) if isinstance(v, list) else v) for k, v in st.items()}
    print("RESULT", json.dumps(summary, ensure_ascii=False))


if __name__ == "__main__":
    main()
