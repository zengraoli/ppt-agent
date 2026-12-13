import pytest

from tests.samples import make_samples

EXPECT = {"pdf": "Floating Garden", "docx": "# 浮游花园课程汇报", "pptx": "第一页标题", "xlsx": "只保留前 200 行",
          "csv": "北京", "md": "正文内容", "txt": "GBK 编码"}


@pytest.fixture()
def no_model(monkeypatch):
    from app.services import files
    monkeypatch.setattr(files, "describe_image", lambda data: {"description": "一张纯色图片", "role": "illustration"})
    monkeypatch.setattr(files, "summarize", lambda text, name: text[:800])


def upload(client, cid, path):
    with open(path, "rb") as fh:
        return client.post(f"/api/conversations/{cid}/files", files={"file": (path.name, fh)})


def test_parse_all_types(client, tmp_path, no_model):
    cid = client.post("/api/conversations", json={}).json()["id"]
    samples = make_samples(tmp_path / "s")
    for key, path in samples.items():
        r = upload(client, cid, path)
        assert r.status_code == 200, r.text
        f = client.get(f"/api/files/{r.json()['id']}").json()
        assert f["status"] == "ready", (key, f)
        assert f["summary"], key
        if key in EXPECT:
            from app import db
            from app.models import File
            from app.services.files import read_text
            s = db.SessionLocal()
            text = read_text(s.get(File, f["id"]), limit=100000)["text"]
            s.close()
            assert EXPECT[key] in text, (key, text[:300])
        else:
            assert f["kind"] == "image" and f["width"] > 0 and f["url"].startswith("/assets/")
            assert client.get(f["url"]).status_code == 200
    assert len(client.get(f"/api/conversations/{cid}/files").json()) == len(samples)


@pytest.mark.parametrize("name", ["old.doc", "old.ppt", "x.exe"])
def test_unsupported(client, tmp_path, name):
    cid = client.post("/api/conversations", json={}).json()["id"]
    p = tmp_path / name
    p.write_bytes(b"data")
    r = upload(client, cid, p)
    assert r.status_code == 400
    if name.endswith((".doc", ".ppt")):
        assert "另存为新格式" in r.json()["detail"]


def test_pdf_without_text_layer_is_viewable(client, tmp_path, no_model):
    """Scans / picture-only design PDFs: no text, but ready, so the agent can look at the pages (read_file as=pages)."""
    from PIL import Image
    cid = client.post("/api/conversations", json={}).json()["id"]
    p = tmp_path / "scan.pdf"
    Image.new("RGB", (300, 300), "white").save(p, "PDF")
    f = client.get(f"/api/files/{upload(client, cid, p).json()['id']}").json()
    assert f["status"] == "ready" and "没有文字层" in f["summary"] and "as=pages" in f["summary"]
