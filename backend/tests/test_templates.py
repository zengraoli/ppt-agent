import io
import json

import pytest
from PIL import Image

from app.services.fonts import manifest

pytestmark = pytest.mark.skipif(not manifest(), reason="fonts not downloaded")


def png(color, draw_corners=True) -> bytes:
    im = Image.new("RGB", (1536, 864), color)
    if draw_corners:
        for x, y in ((0, 0), (1336, 0), (0, 664), (1336, 664)):
            im.paste((40, 90, 160), (x, y, x + 200, y + 200))
    buf = io.BytesIO()
    im.save(buf, "PNG")
    return buf.getvalue()


def test_library_and_builtin_protection(client):
    items = client.get("/api/templates").json()
    ids = [t["id"] for t in items]
    assert ids[0] == "plain" and "morandi-watercolor" in ids and "mist-paper" in ids
    m = next(t for t in items if t["id"] == "morandi-watercolor")
    assert m["source"] == "builtin" and m["previews"]["cover"].startswith("/assets/templates/morandi-watercolor/")
    assert client.get(m["previews"]["cover"]).status_code == 200
    assert len(client.get("/api/templates/morandi-watercolor/samples").json()) == 3
    assert client.delete("/api/templates/morandi-watercolor").status_code == 403
    assert client.delete("/api/templates/plain").status_code == 403


def test_generate_save_delete(client, monkeypatch):
    from app.services import template_gen
    calls = []
    monkeypatch.setattr(template_gen, "generate_image", lambda prompt, **kw: calls.append(kw.get("reference") is not None) or png("#F4F1EA"))

    def fake_structured(instr, content, name, schema, effort=None):
        if name == "style_spec":
            return {"name": "测试模板", "style_brief": "一句话", "palette": {k: "#334455" for k in ["bg", "primary", "secondary", "accent", "text", "text_muted"]},
                    "font_pair": {"title_category": "serif", "body_category": "sans"}, "bg_prompts": {"cover": "a", "section": "b", "content": "c"}}
        return {"is_dark": False, "has_text": False}
    monkeypatch.setattr(template_gen, "structured", fake_structured)
    body = b""
    with client.stream("POST", "/api/templates/generate", json={"style_text": "清新"}) as r:
        for chunk in r.iter_text():
            body += chunk.encode()
    events = [line[7:] for line in body.decode().split("\n") if line.startswith("event: ")]
    assert events[-1] == "done" and "progress" in events
    done = json.loads(body.decode().split("event: done\ndata: ")[1].split("\n")[0])
    t = done["template"]
    assert calls == [False, True, True]  # cover from text, section/content from the cover
    assert t["fonts"] == {"title": "Noto Serif SC", "body": "Noto Sans SC"}
    sa = t["backgrounds"]["content"]["safe_area"]
    assert sa["w"] * sa["h"] > 0.5  # pixel safe area found the clean middle
    assert len(done["samples"]) == 3
    assert t["id"] in [x["id"] for x in client.get("/api/templates").json()]
    assert client.patch(f"/api/templates/{t['id']}", json={"name": "改名"}).json()["name"] == "改名"
    assert client.delete(f"/api/templates/{t['id']}").json()["ok"]
    assert t["id"] not in [x["id"] for x in client.get("/api/templates").json()]
