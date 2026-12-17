"""HTML free design, the parts that call the model (v0.3.1 task doc section 9): the style call, page design calls with one
retry (7.4), several pages at once (9.5), and the call log data/design_calls.jsonl (9.7). Conversion, fixes and checks are
pure functions in layout/free.py; nothing here touches the database, so it can run in worker threads.
"""
import concurrent.futures as cf
import functools
import json
import threading
import time
from dataclasses import dataclass, field
from typing import Callable

from ..config import get_settings
from ..layout import free
from ..layout.engine import make_ctx
from ..layout.layouts.base import image_caption
from .templates import PLAIN

_log_lock = threading.Lock()


def log_call(rec: dict) -> None:
    path = get_settings().data_path / "design_calls.jsonl"
    path.parent.mkdir(parents=True, exist_ok=True)
    rec = {"t": time.strftime("%Y-%m-%d %H:%M:%S"), **rec}
    with _log_lock, path.open("a", encoding="utf-8") as f:
        f.write(json.dumps(rec, ensure_ascii=False) + "\n")


def _client():
    from .openai_client import get_client
    # 3 retries, not 1 (task doc 9.4, changed after G8): connection errors through the proxy come in bursts of a few seconds
    return get_client().with_options(timeout=get_settings().free_design_timeout, max_retries=3)


# ================================================================================================== style call (9.1)
def with_rules(prompt: str, rules: list[str]) -> str:
    """A prompt with skill rules appended at the end (v0.3.2 6.4 / 6.6); no rules: the prompt unchanged."""
    return "\n".join([prompt, *rules]) if rules else prompt


def default_style() -> dict:
    return {"brief": "默认风格", "palette": dict(PLAIN["palette"]), "fonts": dict(PLAIN["fonts"]), "card": None, "cover_bg": ""}


def style_input(outline: dict, style_brief: str | None = None, notes: str = "") -> dict:
    out = {"title": outline.get("title", ""), "audience": outline.get("audience", ""), "goal": outline.get("goal", ""),
           "storyline": outline.get("storyline", ""),
           "style_brief": (outline.get("style_brief", "") if style_brief is None else style_brief) or "",
           "fonts": [{"family": f["family"], "name": f["name"], "category": f["category"], "bold": f["bold"]} for f in free.style_fonts()]}
    if notes:  # v0.3.2 6.4: the skill's visual rules; without a skill the input stays as it was
        out["skill_notes"] = notes
    return out


def call_style_model(payload: dict) -> dict:
    from ..agent.prompts import SKILL_NOTES_RULE, STYLE_PROMPT, STYLE_SCHEMA
    from .openai_client import text_model
    t0 = time.time()
    instructions = with_rules(STYLE_PROMPT, [SKILL_NOTES_RULE] if payload.get("skill_notes") else [])
    r = _client().responses.create(
        model=text_model(), instructions=instructions, store=False, reasoning={"effort": get_settings().openai_reasoning_effort_design},
        input=[{"role": "user", "content": [{"type": "input_text", "text": json.dumps(payload, ensure_ascii=False)}]}],
        text={"format": {"type": "json_schema", "name": "deck_style", "schema": STYLE_SCHEMA, "strict": True}})
    return {"raw": json.loads(r.output_text), "seconds": round(time.time() - t0, 1),
            "input_tokens": r.usage.input_tokens if r.usage else 0, "output_tokens": r.usage.output_tokens if r.usage else 0}


def call_style(outline: dict, style_brief: str | None = None, conv_id: str | None = None,
               caller: Callable[[dict], dict] | None = None, notes: str = "") -> tuple[dict, dict]:
    """(style, info). On failure the default style is used and info["error"] says why (9.1). notes: the skill's visual rules."""
    caller = caller or call_style_model
    payload = style_input(outline, style_brief, notes)
    try:
        r = caller(payload)
        style, notes = free.sanitize_style(r["raw"], PLAIN["palette"])
        if style["cover_bg"] and "封面" not in payload["style_brief"]:  # only when the brief asks for a different cover (round 9)
            notes.append(f"style_brief 没有要求单独的封面底色，cover_bg {style['cover_bg']} 不用")
            style["cover_bg"] = ""
        info = {"seconds": r.get("seconds"), "input_tokens": r.get("input_tokens"), "output_tokens": r.get("output_tokens"), "notes": notes}
    except Exception as e:  # noqa: BLE001
        style, info = default_style(), {"error": f"{type(e).__name__}: {e}"[:300]}
    log_call({"conv": conv_id, "call": "style", "style_brief": payload["style_brief"], "result": "default" if "error" in info else "ok",
              "style": style, **info})
    return style, info


def theme_of(style: dict) -> dict:
    return {"palette": dict(style["palette"]), "fonts": dict(style["fonts"])}


# ================================================================================================== design call (9.2-9.4)
def page_images(content: dict, images: dict, template: dict, theme: dict) -> list[dict]:
    """Images the page may use, with the caption the page must show (news images: 图源)."""
    aid = (content.get("image") or {}).get("asset_id")
    if not aid or aid not in images:
        return []
    info = images[aid]
    out = {"asset_id": aid, "width": info["width"], "height": info["height"]}
    cap = image_caption(make_ctx(template, theme, "content", images, 1, None), content)
    if cap:
        out["caption"] = cap
    return [out]


def payload_of(frame: dict, content: dict, style_brief: str, imgs: list[dict], section_index: int = 1, notes: str = "") -> dict:
    s, b = frame["spec"], frame["body"]
    out = {
        "kind": frame["kind"], "canvas": {"width": b["w"], "height": b["h"]}, "dark": s["dark"], "style": style_brief,
        "colors": {"background": s["bg"], "text": s["text"], "muted": s["muted"], "accents": s["accents"],
                   "card_fill": s["card_fill"], "card_stroke": s["card_stroke"], "band_fill": s["band_fill"], "band_text": s["band_text"],
                   "callout_fill": s["callout_fill"], "rule": s["rule"]},
        "card_radius": s["card_radius"],
        "fonts": {"title": s["title_font"], "body": s["body_font"], "can_bold": s["can_bold"]},
        "icons": free.icon_names(), "images": imgs, "content": free.design_content(content, frame["kind"]),
    }
    if content.get("layout") == "section":
        out["section_index"] = section_index
    if content.get("design"):
        out["design"] = content["design"][:80]
    if notes:  # v0.3.2 6.4
        out["skill_notes"] = notes
    return out


def call_design_model(prompt: str, text: str) -> dict:
    from .openai_client import text_model
    t0 = time.time()
    r = _client().responses.create(model=text_model(), instructions=prompt, store=False,
                                   reasoning={"effort": get_settings().openai_reasoning_effort_design}, input=text)
    u = r.usage
    return {"html": r.output_text, "seconds": round(time.time() - t0, 1), "input_tokens": u.input_tokens if u else 0,
            "output_tokens": u.output_tokens if u else 0}


@dataclass
class Job:
    """One page to design. image_info: asset_id -> {url, width, height, source?} for the whole deck."""
    index: int
    content: dict
    frame: dict
    imgs: list[dict]
    image_info: dict
    section_index: int = 1
    current_html: str | None = None  # edit in place: the page's current HTML (9.4)
    extra: dict = field(default_factory=dict)


def design_page(job: Job, style_brief: str, cover_html: str | None = None, conv_id: str | None = None,
                caller: Callable[[str, str], dict] | None = None, skill: dict | None = None) -> dict:
    """At most two design calls (7.4). Returns {"elements": [...] | None, "use": 0 | 1 | None, "attempts": [...], "reason"}.
    skill (v0.3.2): {"notes": visual rules, "sparse": bool}; None or empty keeps the input exactly as before."""
    caller = caller or call_design_model
    from ..agent.prompts import COVER_NOTE, DESIGN_CONTENT, DESIGN_FULL, EDIT_NOTE, RETRY_HEAD, RETRY_KEEP, SKILL_NOTES_RULE, SPARSE_RULE
    notes, sparse = (skill or {}).get("notes") or "", bool((skill or {}).get("sparse"))
    prompt = with_rules(DESIGN_CONTENT if job.frame["kind"] == "content" else DESIGN_FULL,
                        ([SKILL_NOTES_RULE] if notes else []) + ([SPARSE_RULE] if sparse else []))
    text = json.dumps(payload_of(job.frame, job.content, style_brief, job.imgs, job.section_index, notes), ensure_ascii=False)
    if cover_html:
        text += "\n\n" + COVER_NOTE + "\n" + cover_html
    if job.current_html:
        text += "\n\n" + EDIT_NOTE + "\n" + job.current_html
    attempts: list[dict] = []

    def attempt(n: int, inp: str) -> dict:
        try:
            r = caller(prompt, inp)
        except Exception as e:  # noqa: BLE001  (timeout or API error counts as a hard problem, 7.4)
            r = {"error": f"{type(e).__name__}: {e}"[:300], "hard": [f"调用失败：{type(e).__name__}"], "soft": [], "elements": [],
                 "notes": [], "stats": {}}
        else:
            r.update(free.process(r["html"], job.frame, job.content, job.imgs, job.image_info))
        attempts.append(r)
        return r

    def log(n: int, r: dict, result: str) -> None:
        log_call({"conv": conv_id, "call": "design", "page": job.index + 1, "layout": job.content.get("layout"), "attempt": n,
                  "seconds": r.get("seconds"), "input_tokens": r.get("input_tokens"), "output_tokens": r.get("output_tokens"),
                  "result": result, "hard": r.get("hard"), "soft": r.get("soft"), "stats": r.get("stats"), "notes": r.get("notes"),
                  **({"error": r["error"]} if r.get("error") else {}),
                  **({"html": r.get("html")} if result != "used" else {})})

    a1 = attempt(1, text)
    if not a1["hard"] and not a1["soft"]:
        log(1, a1, "used")
        return {"elements": a1["elements"], "use": 0, "attempts": attempts, "reason": None}
    if a1.get("error"):  # the call itself failed (timeout, connection): send the same input again, no problem list
        retry = text
    else:
        issues = a1["hard"] + a1["soft"]
        retry = text + "\n\n" + RETRY_HEAD + "\n" + "\n".join(f"{i}. {s}" for i, s in enumerate(issues, 1)) + "\n" + RETRY_KEEP
        if a1.get("html"):
            retry += "\n\n上一版的 HTML：\n" + a1["html"]
    a2 = attempt(2, retry)
    if not a2["hard"]:
        log(1, a1, "retried")
        log(2, a2, "used")
        return {"elements": a2["elements"], "use": 1, "attempts": attempts, "reason": None}
    if not a1["hard"]:
        log(1, a1, "used")
        log(2, a2, "rejected")
        return {"elements": a1["elements"], "use": 0, "attempts": attempts, "reason": None}
    log(1, a1, "retried")
    log(2, a2, "fallback")
    return {"elements": None, "use": None, "attempts": attempts, "reason": (a2["hard"] or a1["hard"] or ["设计失败"])[0]}


# ================================================================================================== several pages (9.5)
def design_pages(jobs: list[Job], style_brief: str, *, conv_id: str | None = None, cancelled: Callable[[], bool] = lambda: False,
                 on_done: Callable[[int, dict], None] = lambda i, r: None, caller: Callable[[str, str], dict] | None = None,
                 cover_html: str | None = None, workers: int | None = None, budget: float | None = None,
                 skill: dict | None = None) -> dict[int, dict]:
    """Design pages concurrently. The cover and all content pages start first; the other full-page designs start when the
    cover is finished (they get its HTML as a reference). Pages not finished within the budget, or when the user stops,
    get {"elements": None, "reason": ...}. on_done(index, result) is called in the caller's thread as pages finish."""
    s = get_settings()
    workers = workers or s.free_design_workers
    deadline = time.time() + (budget if budget is not None else s.free_design_budget)
    results: dict[int, dict] = {}
    cover = next((j for j in jobs if j.content.get("layout") == "cover"), None)
    later = [j for j in jobs if j.frame["kind"] == "full" and j is not cover]
    first = [j for j in jobs if j not in later]
    ex = cf.ThreadPoolExecutor(max_workers=max(1, workers))
    page_fn = functools.partial(design_page, skill=skill) if skill else design_page
    try:
        futs = {ex.submit(page_fn, j, style_brief, cover_html if j in later else None, conv_id, caller): j for j in first}
        if cover is None and later:
            futs.update({ex.submit(page_fn, j, style_brief, cover_html, conv_id, caller): j for j in later})
            later = []
        while futs:
            if cancelled():
                break
            left = deadline - time.time()
            if left <= 0:
                break
            done, _ = cf.wait(list(futs), timeout=min(left, 0.5), return_when=cf.FIRST_COMPLETED)
            for f in done:
                j = futs.pop(f)
                try:
                    r = f.result()
                except Exception as e:  # noqa: BLE001
                    r = {"elements": None, "use": None, "attempts": [], "reason": f"设计出错：{type(e).__name__}"}
                results[j.index] = r
                on_done(j.index, r)
                if j is cover and later:  # the other full pages refer to the cover
                    ref = free.to_html(r["elements"], j.frame["body"]) if r["elements"] else None
                    futs.update({ex.submit(page_fn, k, style_brief, ref, conv_id, caller): k for k in later})
                    later = []
        reason = "用户已停止" if cancelled() else "超过总时限"
        for j in jobs:
            if j.index not in results:
                results[j.index] = {"elements": None, "use": None, "attempts": [], "reason": reason}
                if not cancelled():
                    on_done(j.index, results[j.index])
    finally:
        ex.shutdown(wait=False, cancel_futures=True)
    return results
