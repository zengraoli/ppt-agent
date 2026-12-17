"""Binary assets (uploaded / generated / news images, snapshots) live in data/assets and are served at /assets/."""
import io
import json
import mimetypes
from pathlib import Path

from PIL import Image
from sqlalchemy.orm import Session

from ..config import get_settings
from ..models import Asset, new_id

EXT = {"image/png": "png", "image/jpeg": "jpg", "image/webp": "webp", "image/gif": "gif"}


def assets_dir() -> Path:
    d = get_settings().data_path / "assets"
    d.mkdir(parents=True, exist_ok=True)
    return d


def save_asset(db: Session, data: bytes, kind: str, source: dict | None = None, prompt: str | None = None,
               normalize: bool = True) -> Asset:
    """Store image bytes. Non-PNG/JPEG formats are converted to PNG so python-pptx can embed them."""
    im = Image.open(io.BytesIO(data))
    w, h = im.size
    fmt = (im.format or "PNG").upper()
    if normalize and fmt not in ("PNG", "JPEG"):
        buf = io.BytesIO()
        im.convert("RGBA" if im.mode in ("RGBA", "LA", "P") else "RGB").save(buf, "PNG")
        data, fmt = buf.getvalue(), "PNG"
    mime = "image/jpeg" if fmt == "JPEG" else "image/png"
    aid = new_id()
    path = assets_dir() / f"{aid}.{EXT[mime]}"
    path.write_bytes(data)
    a = Asset(id=aid, kind=kind, path=str(path), mime=mime, width=w, height=h,
              source_json=json.dumps(source, ensure_ascii=False) if source else None, prompt=prompt)
    db.add(a)
    db.commit()
    return a


def asset_url(a: Asset) -> str:
    return f"/assets/{Path(a.path).name}"


def resolve_src(src: str) -> Path | None:
    """Map a deck image URL to a local file (used by export and the static route)."""
    from .templates import template_dir
    if not src:
        return None
    if src.startswith("/icons/"):
        from urllib.parse import parse_qs, urlsplit
        from .icons import tinted_icon
        u = urlsplit(src)
        return tinted_icon(u.path[len("/icons/"):].removesuffix(".png"), (parse_qs(u.query).get("color") or ["000000"])[0])
    src = src.split("?")[0]
    if src.startswith("/assets/templates/"):
        parts = src[len("/assets/templates/"):].split("/", 1)
        if len(parts) != 2:
            return None
        d = template_dir(parts[0])
        p = (d / parts[1]).resolve() if d else None
        return p if p and d and p.is_relative_to(d.resolve()) else None
    for prefix, base in (("/assets/demos/", get_settings().builtin_demos_path), ("/assets/showcase/", get_settings().data_path / "showcase")):
        if src.startswith(prefix):  # showcase entries (v0.3.2 9): shipped in assets/demos, collected in data/showcase
            p = (base / src[len(prefix):]).resolve()
            return p if p.is_relative_to(base.resolve()) and p != base.resolve() else None
    if src.startswith("/assets/"):
        p = (assets_dir() / src[len("/assets/"):]).resolve()
        return p if p.is_relative_to(assets_dir().resolve()) else None
    return None


def guess_mime(name: str) -> str:
    return mimetypes.guess_type(name)[0] or "application/octet-stream"
