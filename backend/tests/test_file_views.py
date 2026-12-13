"""read_file shows images / PDF pages to the model; create_template accepts a PDF reference (pages rendered)."""
import io
import json
import time

import pytest
from PIL import Image

from tests.test_agent import call, run

COLORS = ["#0D2B21", "#F2E6C9", "#3366AA", "#AA3344"]


def make_pdf(path, n=4):
    pages = [Image.new("RGB", (800, 450), COLORS[i % len(COLORS)]) for i in range(n)]
    pages[0].save(path, "PDF", save_all=True, append_images=pages[1:], resolution=72)
    return path


def upload(client, cid, path):
    with open(path, "rb") as fh:
        fid = client.post(f"/api/conversations/{cid}/files", files={"file": (path.name, fh)}).json()["id"]
    for _ in range(60):
        if client.get(f"/api/files/{fid}").json()["status"] != "parsing":
            return fid
        time.sleep(0.2)
    return fid


@pytest.fixture()
def no_model(monkeypatch):
    from app.services import files
    monkeypatch.setattr(files, "describe_image", lambda data: {"description": "一张数学复习资料截图", "role": "content"})
    monkeypatch.setattr(files, "summarize", lambda text, name: text[:200])


def outputs(req):
    return [i for i in req["input"] if i.get("type") == "function_call_output"]


def test_read_file_image_is_shown_to_the_model(client, monkeypatch, tmp_path, no_model):
    cid = client.post("/api/conversations", json={}).json()["id"]
    p = tmp_path / "公式.png"
    Image.new("RGB", (600, 400), "#FFFFFF").save(p)
    fid = upload(client, cid, p)
    ev, fake = run(client, monkeypatch, [[call("read_file", {"file_id": fid}, "c1")], "看到了"], cid, {"text": "看看这张图"})
    out = outputs(fake.requests[1])[-1]["output"]
    assert isinstance(out, list) and out[0]["type"] == "input_text" and out[1]["type"] == "input_image"
    assert out[1]["image_url"].startswith("data:image/jpeg;base64,")
    assert [d["ok"] for e, d in ev if e == "tool_end"] == [True]  # no more red cross for images


def test_read_file_pdf_pages_current_turn_only(client, monkeypatch, tmp_path, no_model):
    from pypdf import PdfReader
    cid = client.post("/api/conversations", json={}).json()["id"]
    fid = upload(client, cid, make_pdf(tmp_path / "brief.pdf"))
    ev, fake = run(client, monkeypatch, [[call("read_file", {"file_id": fid, "as": "pages", "pages": "2-3"}, "c1")], "看完了"], cid,
                   {"text": "看看第 2、3 页"})
    out = outputs(fake.requests[1])[-1]["output"]
    head = json.loads(out[0]["text"])
    assert head["total_pages"] == 4 and head["pages"] == [2, 3] and out[1]["type"] == "input_file"
    import base64
    data = base64.b64decode(out[1]["file_data"].split(",", 1)[1])
    assert len(PdfReader(io.BytesIO(data)).pages) == 2
    # next turn: only a note, the pages are not re-sent
    _, fake2 = run(client, monkeypatch, ["好的"], cid, {"text": "继续"})
    old = outputs(fake2.requests[0])[-1]["output"]
    assert isinstance(old, str) and "之前看过：PDF" in old and "第 2–3 页" in old
    # whole document when pages is empty; text mode still works and hints at pages
    _, fake3 = run(client, monkeypatch, [[call("read_file", {"file_id": fid, "as": "pages"}, "c2"),
                                          call("read_file", {"file_id": fid}, "c3")], "好"], cid, {"text": "整份看"})
    o = outputs(fake3.requests[1])
    assert json.loads(o[-2]["output"][0]["text"])["pages"] == [1, 2, 3, 4]
    assert "as=pages" in json.loads(o[-1]["output"])["error"]  # no text layer -> pointed to the pages view


def test_pdf_page_limits():
    from app.services import file_parts as fp
    assert fp.parse_pages("1-3,7，9", 8) == [1, 2, 3, 7]
    assert fp.parse_pages("", 3) == [1, 2, 3]
    with pytest.raises(fp.PartError):
        fp.parse_pages("abc", 3)
    with pytest.raises(fp.PartError):
        fp.parse_pages("9", 3)
    with pytest.raises(fp.PartError, match="分几次"):
        fp.check_pdf_pages(list(range(1, 102)), b"x")


def test_create_template_with_pdf_reference(client, monkeypatch, tmp_path, no_model):
    from app.agent import tools_template
    got = {}

    def fake_generate(db, style_text, ref, name, conv_id, progress, extra_refs=None):
        got.update(ref=ref, extra=extra_refs)
        return {"id": "tplX", "name": "参考", "style_brief": "", "fonts": {}}
    monkeypatch.setattr(tools_template, "generate_template", fake_generate)
    cid = client.post("/api/conversations", json={}).json()["id"]
    fid = upload(client, cid, make_pdf(tmp_path / "brief.pdf"))
    ev, fake = run(client, monkeypatch, [[call("create_template", {"reference_file_id": fid, "pages": "1,3", "style_text": "照 PDF"}, "c1")],
                                         "好了"], cid, {"text": "模板用这个 PDF"})
    assert json.loads(outputs(fake.requests[1])[-1]["output"])["template_id"] == "tplX"
    cover = Image.open(io.BytesIO(got["ref"])).convert("RGB")
    near = lambda a, b: all(abs(x - y) <= 3 for x, y in zip(a, b))  # noqa: E731  (JPEG inside the PDF)
    assert cover.width == 1600 and near(cover.getpixel((800, 450)), (0x0D, 0x2B, 0x21))  # page 1 rendered
    assert len(got["extra"]) == 1 and near(Image.open(io.BytesIO(got["extra"][0])).convert("RGB").getpixel((10, 10)), (0x33, 0x66, 0xAA))
    # a .docx is not a usable reference
    d = tmp_path / "资料.txt"
    d.write_text("文字", encoding="utf-8")
    did = upload(client, cid, d)
    _, fake = run(client, monkeypatch, [[call("create_template", {"reference_file_id": did}, "c2")], "好"], cid, {"text": "再来"})
    assert "error" in json.loads(outputs(fake.requests[1])[-1]["output"])
