"""Lucide icons (assets/icons, ISC): white-on-transparent PNGs tinted on demand, cached in data/cache/icons/."""
import json
import re
from functools import lru_cache
from pathlib import Path

from PIL import Image

from ..config import ROOT, get_settings

ICON_DIR = ROOT / "assets" / "icons"
COLOR = re.compile(r"^#?([0-9A-Fa-f]{6})$")


@lru_cache
def catalog() -> list[dict]:
    f = ICON_DIR / "icons.json"
    return json.loads(f.read_text(encoding="utf-8")) if f.exists() else []


def exists(name: str | None) -> bool:
    return bool(name) and any(i["name"] == name for i in catalog())


def icon_url(name: str, color: str) -> str:
    return f"/icons/{name}.png?color={color.lstrip('#').upper()}"


def tinted_icon(name: str, color: str) -> Path | None:
    """PNG of the icon in the given colour (alpha kept). None for unknown names or bad colours."""
    m = COLOR.match(color or "")
    if not exists(name) or not m:
        return None
    hexc = m.group(1).upper()
    out = get_settings().data_path / "cache" / "icons" / f"{name}-{hexc}.png"
    if out.exists():
        return out
    out.parent.mkdir(parents=True, exist_ok=True)
    src = Image.open(ICON_DIR / f"{name}.png").convert("RGBA")
    rgb = tuple(int(hexc[i:i + 2], 16) for i in (0, 2, 4))
    im = Image.new("RGBA", src.size, rgb + (0,))
    im.putalpha(src.getchannel("A"))
    tmp = out.with_suffix(".tmp")
    im.save(tmp, "PNG")
    tmp.replace(out)
    return out


def prompt_list() -> str:
    """Icon names with keywords, one line, for the system prompt."""
    return "；".join(f"{i['name']}（{i['zh'].replace(' ', '/')}）" for i in catalog())
