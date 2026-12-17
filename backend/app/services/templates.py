"""Template storage. Built-in templates live in assets/templates/<id>/, generated ones in data/templates/<id>/."""
import json
from pathlib import Path

from ..config import get_settings

PLAIN_ID = "plain"

PLAIN = {
    "version": 2, "id": PLAIN_ID, "name": "纯色简约", "source": "builtin",
    "style_brief": "白底深灰文字，蓝色点缀，干净克制，适合任何场合。",
    "palette": {"bg": "#FFFFFF", "primary": "#2F5BEA", "secondary": "#6B7A99", "accent": "#F2A33A",
                "text": "#1F2430", "text_muted": "#5B6475"},
    "fonts": {"title": "Noto Sans SC", "body": "Noto Sans SC"},
    "backgrounds": {**{k: {"src": None, "color": "#FFFFFF", "is_dark": False,
                           "safe_area": {"x": 0.08, "y": 0.08, "w": 0.84, "h": 0.84}} for k in ("cover", "section")},
                    "content": {"src": None, "color": "#FFFFFF", "is_dark": False, "safe_area": {"x": 0.04, "y": 0.04, "w": 0.92, "h": 0.92}}},
    # template v2: a 6 px bar left of the content title, page number slot, component colours
    "decor": {"content": [{"type": "shape", "x": 52, "y": 56, "w": 6, "h": 36, "shape": {"kind": "rect", "fill": "#2F5BEA", "radius": 3},
                           "with_title": True}]},
    "slots": {"content": {"page_number": {"x": 1138, "y": 48, "w": 70, "h": 52, "align": "right"}}},
    "components": {"card": {"fill": "#F5F7FC", "stroke": "#DDE3F0", "stroke_width": 1.5, "radius": 14}, "band": {"fill": "#2F5BEA", "text": "#FFFFFF"},
                   "callout": {"fill": "#EAF0FD", "radius": 12}, "accents": ["#2F5BEA", "#C46A12", "#4A5874"]},
}


def template_dir(tid: str) -> Path | None:
    s = get_settings()
    for base in (s.builtin_templates_path, s.data_path / "templates"):
        d = base / tid
        if (d / "template.json").exists():
            return d
    return None


def load_template(tid: str | None) -> dict:
    if not tid or tid == PLAIN_ID:
        return PLAIN
    d = template_dir(tid)
    if d is None:
        return PLAIN
    t = json.loads((d / "template.json").read_text(encoding="utf-8"))
    t["id"] = tid
    return t


def bg_url(t: dict, kind: str) -> str | None:
    src = t["backgrounds"][kind].get("src")
    return f"/assets/templates/{t['id']}/{src}" if src else None


def sync_builtin(db) -> None:
    """Register built-in templates (assets/templates/*) in the templates table."""
    from ..models import Template
    base = get_settings().builtin_templates_path
    if not base.exists():
        return
    for d in sorted(base.iterdir()):
        f = d / "template.json"
        if not f.exists():
            continue
        t = json.loads(f.read_text(encoding="utf-8"))
        row = db.get(Template, d.name) or Template(id=d.name)
        row.name, row.source, row.style_brief, row.dir_path = t["name"], "builtin", t.get("style_brief", ""), str(d)
        db.merge(row)
    db.commit()


def info(t: dict, row=None) -> dict:
    return {"id": t["id"], "name": t["name"], "source": "builtin" if t["id"] == PLAIN_ID else (row.source if row else t.get("source", "builtin")),
            "style_brief": t.get("style_brief", ""), "palette": t["palette"], "fonts": t["fonts"],
            "backgrounds": t["backgrounds"], "previews": {k: bg_url(t, k) for k in ("cover", "toc", "section", "content", "end") if k in t["backgrounds"]},
            "version": t.get("version", 1), **{k: t[k] for k in ("decor", "slots", "components", "font_map", "origin_file", "import_report", "check") if t.get(k)},
            "created_at": row.created_at.isoformat() if row and row.created_at else None}


def list_all(db) -> list[dict]:
    from sqlalchemy import select
    from ..models import Template
    out = [info(PLAIN)]
    for row in db.scalars(select(Template).order_by(Template.created_at)):
        if template_dir(row.id):
            out.append(info(load_template(row.id), row))
    return out


def deck_template(deck: dict) -> dict:
    """The template object the layout engine uses for a deck (v0.3.1 task doc 8.1).
    Template mode: the deck's template. HTML mode: a copy of PLAIN dressed in the deck's style (palette, background colour,
    title bar colour; components dropped so make_ctx() derives them, except the card style when the deck has one).
    PLAIN itself is never changed."""
    if deck.get("gen_mode") != "html":
        return load_template(deck.get("template_id"))
    import copy
    from ..layout.color import luminance
    t = copy.deepcopy(PLAIN)
    pal = dict((deck.get("theme") or {}).get("palette") or PLAIN["palette"])
    t["palette"] = pal
    if (deck.get("theme") or {}).get("fonts"):
        t["fonts"] = dict(deck["theme"]["fonts"])
    for bg in t["backgrounds"].values():
        bg["color"] = pal["bg"]
        bg["is_dark"] = luminance(pal["bg"]) < 0.18
    cover = (deck.get("style") or {}).get("cover_bg")  # round 9: only when the user asked for a different cover; end follows the cover
    if cover:
        t["backgrounds"]["cover"].update(color=cover, is_dark=luminance(cover) < 0.18)
    for d in t["decor"]["content"]:
        d["shape"]["fill"] = pal["primary"]
    t.pop("components", None)
    card = (deck.get("style") or {}).get("card")
    if card and card.get("fill"):
        t["components"] = {"card": {"fill": card["fill"], "radius": card.get("radius", 14),
                                    **({"stroke": card["stroke"], "stroke_width": 1.5} if card.get("stroke") else {})}}
    return t
