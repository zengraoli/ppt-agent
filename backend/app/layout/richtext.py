"""Mixed-style text boxes (v0.3.1 task doc 4.1, 5.4, 5.5): pure rules shared by patch_elements and the HTML converter.

A text box is a TextStyle dict: box-level font / size / color / bold / line_height plus paragraphs. A paragraph may
override size / color / bold / font / line_height, set space_before, and carry runs (local bold / colour). The web
editor's toolbar applies the same rules in web/src/lib/richtext.ts; keep the two in sync.
"""
import copy

PARA_STYLE = ("size", "color", "bold", "font", "line_height", "space_before")
RUN_STYLE = ("bold", "color")
MIN_SIZE = 8


def has_rich(t: dict) -> bool:
    """True when any paragraph carries mixed-style fields (bullet alone does not count)."""
    return any(p.get("runs") or any(k in p for k in PARA_STYLE) for p in t.get("paragraphs") or [])


def clean_runs(p: dict) -> dict:
    """Merge adjacent runs with the same style, drop empty runs; no runs left when a single unstyled run remains."""
    runs = p.get("runs")
    if runs is None:
        return p
    out: list[dict] = []
    for r in runs:
        if not r.get("text"):
            continue
        style = {k: r[k] for k in RUN_STYLE if k in r}
        if out and {k: out[-1][k] for k in RUN_STYLE if k in out[-1]} == style:
            out[-1]["text"] += r["text"]
        else:
            out.append({"text": r["text"], **style})
    if len(out) <= 1 and not (out and any(k in out[0] for k in RUN_STYLE)):
        p.pop("runs", None)
    else:
        p["runs"] = out
    p["text"] = "".join(r["text"] for r in out) if out else p.get("text", "")
    return p


def set_text(t: dict, texts: list[str]) -> list[dict]:
    """New paragraphs for patch_elements set_text (task doc 5.5)."""
    old = t.get("paragraphs") or []
    texts = texts or [""]
    if not has_rich(t):  # unchanged v0.2 behaviour: one bullet flag for the whole box
        bullet = any(p.get("bullet") for p in old)
        return [{"text": s, "bullet": bullet} for s in texts]
    out = []
    for i, s in enumerate(texts):
        src = old[min(i, len(old) - 1)] if old else {"text": ""}
        if src.get("text") == s:
            out.append(copy.deepcopy(src))
            continue
        p = {k: copy.deepcopy(v) for k, v in src.items() if k != "runs"}
        p["text"] = s
        out.append(p)
    if out:
        out[0].pop("space_before", None)  # the first paragraph never has one (4.1)
    return out


def apply_style(t: dict, size: float | None = None, color: str | None = None, bold: bool | None = None,
                font: str | None = None) -> dict:
    """Whole-box style change (task doc 5.4): size shifts every paragraph by the same delta; colour / bold / font
    replace the local values."""
    if size is not None:
        delta = size - t["size"]
        t["size"] = size  # not clamped, so plain boxes behave exactly as before

        for p in t["paragraphs"]:
            if "size" in p:
                p["size"] = max(MIN_SIZE, p["size"] + delta)
    if color is not None:
        t["color"] = color
        for p in t["paragraphs"]:
            p.pop("color", None)
            for r in p.get("runs") or []:
                r.pop("color", None)
    if bold is not None:
        t["bold"] = bold
        for p in t["paragraphs"]:
            p.pop("bold", None)
            for r in p.get("runs") or []:
                r.pop("bold", None)
    if font is not None:
        t["font"] = font
        for p in t["paragraphs"]:
            p.pop("font", None)
    for p in t["paragraphs"]:
        clean_runs(p)
    return t


def sync_content(content, changes: dict[str, str]):
    """Replace strings in a SlideContent that equal an old paragraph text exactly (task doc 5.5, model-designed pages)."""
    if isinstance(content, str):
        return changes.get(content, content)
    if isinstance(content, list):
        return [sync_content(x, changes) for x in content]
    if isinstance(content, dict):
        return {k: sync_content(v, changes) for k, v in content.items()}
    return content
