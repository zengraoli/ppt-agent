"""Quality (Q2) and stability (Q3) metrics for one conversation, from the API (conversation + deck JSON) and the PPTX.

The PPTX statistics follow e2e/compare_kimi.py (content page = not first / last, not a table of contents, >= 60 chars);
source tracing follows e2e/deck_stats.py.
"""
import json
import re
from pathlib import Path

from pptx import Presentation

CONTENT = {"bullets", "cards", "image_text", "flow", "timeline", "table", "compare", "phases", "icon_cards", "stats"}
EMPTY_TITLE = re.compile(r"^(概述|背景|简介|总结|介绍|引言)$|[？?]$")
PLACEHOLDER = re.compile(r"□□□|XXX|xxx|待补充|如下图")
SKIP_ROLES = {"title", "page_number"}


def chars(s: str) -> int:
    return len("".join(s.split()))


def slide_text(s: dict) -> str:
    return "\n".join(p["text"] for e in s["elements"] if e["type"] == "text" for p in e["text"]["paragraphs"])


def slide_title(s: dict) -> str:
    t = next((e for e in s["elements"] if e.get("role") == "title"), None)
    return t["text"]["paragraphs"][0]["text"].strip() if t and t["text"]["paragraphs"] else ""


def pptx_stats(path: Path) -> dict:
    """Same rules as e2e/compare_kimi.py stats()."""
    def walk(shapes):
        for sh in shapes:
            if sh.shape_type == 6:
                yield from walk(sh.shapes)
            else:
                yield sh
    prs = Presentation(str(path))
    pages = []
    for i, slide in enumerate(prs.slides, 1):
        shapes = list(walk(slide.shapes))
        n = sum(chars(sh.text_frame.text) for sh in shapes if sh.has_text_frame and sh.text_frame.text.strip())
        text = " ".join(sh.text_frame.text for sh in shapes if sh.has_text_frame)
        notes = slide.has_notes_slide and bool(slide.notes_slide.notes_text_frame.text.strip())
        pages.append({"page": i, "chars": n, "notes": notes, "toc": bool(re.search(r"目\s*录|CONTENTS", text, re.I))})
    content = [p for p in pages if 1 < p["page"] < len(pages) and not p["toc"] and p["chars"] >= 60]
    return {"pages": len(pages), "content_pages": len(content),
            "avg_content_chars": round(sum(p["chars"] for p in content) / max(1, len(content)), 1),
            "pages_with_notes": sum(p["notes"] for p in pages)}


def quality(conv: dict, deck: dict) -> dict:
    outline = conv.get("outline") or {}
    corpus = json.dumps(outline.get("sources") or [], ensure_ascii=False)
    for m in conv["messages"]:
        if m["kind"] == "tool_result" and m["content"].get("name") in ("web_search", "web_fetch", "read_file"):
            corpus += m["content"].get("output", "")
    slides = deck["slides"]
    content = [s for s in slides if s["layout"] in CONTENT]
    per_page = []
    for s in content:
        body = [e for e in s["elements"] if e["type"] == "text" and e.get("role") not in SKIP_ROLES]
        per_page.append(sum(chars(p["text"]) for e in body for p in e["text"]["paragraphs"]))
    srcs = [(i, (s.get("content") or {}).get("source")) for i, s in enumerate(slides, 1) if (s.get("content") or {}).get("source")]
    untraced = []
    for i, src in srcs:
        keys = [k for k in re.findall(r"[A-Za-z]+[ -]?[A-Za-z]*\s?\d{2,5}(?:[ /]\d{2,5})*|[\u4e00-\u9fa5A-Za-z]{2,}", src.replace("来源：", "").replace("来源", ""))
                if len(k) >= 2]
        if not any(k.lower() in corpus.lower() for k in keys):
            untraced.append({"page": i, "source": src})
    titles = [slide_title(s) for s in slides]
    bad_titles = [t for t in titles if EMPTY_TITLE.search(t.split("：")[-1].strip())]
    placeholders = [{"page": i, "hit": m.group(0)} for i, s in enumerate(slides, 1) for m in [PLACEHOLDER.search(slide_text(s))] if m]
    return {
        "pages": len(slides), "content_pages": len(content),
        "avg_content_chars_json": round(sum(per_page) / max(1, len(per_page)), 1),
        "content_layouts": sorted({s["layout"] for s in content}), "content_layout_kinds": len({s["layout"] for s in content}),
        "layouts": [s["layout"] for s in slides],
        "overflow_pages": [i for i, s in enumerate(slides, 1) if s.get("overflow")],
        "bad_titles": bad_titles, "source_pages": len(srcs), "untraced_sources": untraced,
        "placeholders": placeholders, "notes_pages": sum(1 for s in slides if (s.get("notes") or "").strip()),
        "titles": titles,
    }


def outline_metrics(conv: dict, outline: dict | None) -> dict:
    if not outline:
        return {}
    msgs = conv["messages"]
    calls = [m["content"]["name"] for m in msgs if m["kind"] == "tool_call"]
    first_outline = calls.index("propose_outline") if "propose_outline" in calls else len(calls)
    slides = [sl for s in outline.get("sections") or [] for sl in s.get("slides") or []]
    content = [sl for sl in slides if sl.get("layout") in CONTENT]
    return {
        "searched_before_outline": "web_search" in calls[:first_outline],
        "searches_before_outline": calls[:first_outline].count("web_search"),
        "sources": len(outline.get("sources") or []), "outline_pages": len(slides),
        "content_points": [len(sl.get("points") or []) for sl in content],
        "meta_filled": {k: bool(outline.get(k)) for k in ("audience", "goal", "storyline")},
        "outline_layout_kinds": len({sl.get("layout") for sl in content}),
    }


def stability(conv: dict) -> dict:
    msgs = conv["messages"]
    approval_idx = next((i for i, m in enumerate(msgs) if m["kind"] == "outline_approval"), len(msgs))
    r = {"write_slides_rejected": [], "bad_json_args": 0, "unknown_tool": 0, "unavailable_tool": 0,
         "write_slides_before_approval": 0, "ask_user_calls_before_approval": 0, "after_propose_outline_same_turn": 0,
         "tool_errors": [], "overflow_reports": 0, "too_little_reports": 0}
    calls = {}
    after_outline = False
    for i, m in enumerate(msgs):
        c = m["content"]
        if m["role"] == "user":
            after_outline = False
        if m["kind"] == "tool_call":
            calls[c["call_id"]] = c
            try:
                json.loads(c.get("arguments") or "{}")
            except json.JSONDecodeError:
                r["bad_json_args"] += 1
            if c["name"] == "write_slides" and i < approval_idx:
                r["write_slides_before_approval"] += 1
            if c["name"] == "ask_user" and i < approval_idx:
                r["ask_user_calls_before_approval"] += 1
            if after_outline:
                r["after_propose_outline_same_turn"] += 1
            if c["name"] == "propose_outline":
                after_outline = True
        elif m["kind"] == "text" and m["role"] == "assistant" and after_outline:
            r["after_propose_outline_same_turn"] += 1
        elif m["kind"] == "tool_result":
            out = c.get("output") or ""
            if "未知工具" in out:
                r["unknown_tool"] += 1
            if "当前阶段不能使用这个工具" in out:
                r["unavailable_tool"] += 1
            try:
                o = json.loads(out)
            except (json.JSONDecodeError, TypeError):
                o = None
            if isinstance(o, dict) and o.get("overflow"):
                r["overflow_reports"] += 1
            if isinstance(o, dict) and o.get("too_little"):
                r["too_little_reports"] += 1
            if isinstance(o, dict) and o.get("error"):
                if c.get("name") == "write_slides":
                    r["write_slides_rejected"].append({"error": o["error"][:80], "problems": json.dumps(o.get("problems"), ensure_ascii=False)[:400]})
                else:
                    r["tool_errors"].append({"tool": c.get("name"), "error": str(o["error"])[:160]})
    r["ask_user_turns_over_one"] = max(0, r["ask_user_calls_before_approval"] - 1)
    r["errors"] = [m["content"].get("message") for m in msgs if m["kind"] == "error"]
    r["tool_calls"] = sum(1 for m in msgs if m["kind"] == "tool_call")
    return r


def changed_pages(before: dict, after: dict) -> dict:
    """Pages whose content or elements changed (by slide id); added / removed pages too."""
    b = {s["id"]: (i, s) for i, s in enumerate(before["slides"], 1)}
    a = {s["id"]: (i, s) for i, s in enumerate(after["slides"], 1)}
    strip = lambda s: {k: v for k, v in s.items() if k not in ("overflow",)}  # noqa: E731
    changed = [b[k][0] for k in b if k in a and strip(b[k][1]) != strip(a[k][1])]
    return {"changed": sorted(changed), "removed": sorted(b[k][0] for k in b if k not in a),
            "added": sorted(a[k][0] for k in a if k not in b), "pages_before": len(before["slides"]), "pages_after": len(after["slides"])}
