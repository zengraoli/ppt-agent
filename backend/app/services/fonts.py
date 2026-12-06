"""Open-source font library (assets/fonts, manifest fonts.json produced by scripts/fetch_fonts.py)."""
import json
from functools import lru_cache
from pathlib import Path

from sqlalchemy.orm import Session

from ..config import get_settings
from ..models import Font

# Style -> (title family, title bold, body family). Task doc 11.1.
CATEGORY_FAMILY = {"sans": "Noto Sans SC", "serif": "Noto Serif SC", "kai": "LXGW WenKai",
                   "display": "Smiley Sans Oblique", "brush": "Ma Shan Zheng"}
DEFAULT_FAMILY = "Noto Sans SC"


@lru_cache
def manifest() -> list[dict]:
    p = get_settings().fonts_path / "fonts.json"
    if not p.exists():
        return []
    return [f for f in json.loads(p.read_text(encoding="utf-8")) if (get_settings().fonts_path / f["ttf"]).exists()]


def sync_fonts(db: Session) -> None:
    for f in manifest():
        row = db.get(Font, f["id"]) or Font(id=f["id"])
        row.family, row.display_name, row.category, row.weight = f["family"], f["display_name"], f["category"], f["weight"]
        row.ttf_path, row.woff2_path, row.license, row.source_url = f["ttf"], f["woff2"], f["license"], f["source_url"]
        db.merge(row)
    db.commit()


def families() -> set[str]:
    return {f["family"] for f in manifest()}


def font_files(family: str) -> dict:
    out: dict[str, Path] = {}
    for f in manifest():
        if f["family"] == family:
            out["bold" if f["weight"] >= 700 else "regular"] = get_settings().fonts_path / f["ttf"]
    return out


def ttf_for(family: str, bold: bool) -> Path | None:
    files = font_files(family) or font_files(DEFAULT_FAMILY)
    return files.get("bold" if bold else "regular") or files.get("regular") or files.get("bold")


def family_for_category(cat: str) -> str:
    fam = CATEGORY_FAMILY.get(cat, DEFAULT_FAMILY)
    return fam if fam in families() or not families() else DEFAULT_FAMILY


def public_list() -> list[dict]:
    return [{"id": f["id"], "family": f["family"], "display_name": f["display_name"], "category": f["category"],
             "weight": f["weight"], "woff2_url": f"/fonts/{f['woff2']}"} for f in manifest()]
