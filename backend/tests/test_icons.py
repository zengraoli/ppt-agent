import io

from PIL import Image

from app.services import icons


def test_catalog_and_license():
    names = [i["name"] for i in icons.catalog()]
    assert len(names) >= 60 and len(set(names)) == len(names)
    for n in ("key", "lock", "shield-alert", "alert-triangle", "bar-chart", "check-circle", "x-circle", "layers"):
        assert n in names and (icons.ICON_DIR / f"{n}.png").exists()
    assert "ISC" in (icons.ICON_DIR / "LICENSE").read_text(encoding="utf-8")
    assert all(i["zh"] for i in icons.catalog())


def test_tinted_icon_and_route(client):
    p = icons.tinted_icon("key", "#5E7A02")
    im = Image.open(p)
    assert im.mode == "RGBA" and im.size == (256, 256)
    px = [c for c in im.getdata() if c[3] > 250]
    assert px and all(c[:3] == (0x5E, 0x7A, 0x02) for c in px)
    assert icons.tinted_icon("no-such-icon", "#000000") is None and icons.tinted_icon("key", "red") is None
    r = client.get("/icons/key.png?color=5E7A02")
    assert r.status_code == 200 and Image.open(io.BytesIO(r.content)).size == (256, 256)
    assert client.get("/icons/no-such-icon.png?color=000000").status_code == 404
    from app.services.assets import resolve_src
    assert resolve_src("/icons/key.png?color=5E7A02") == p
