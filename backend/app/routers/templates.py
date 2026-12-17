import shutil

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel
from sqlalchemy.orm import Session

from ..db import get_db
from ..models import Template
from ..services import templates as tpl

router = APIRouter(prefix="/api/templates", tags=["templates"])


@router.get("")
def list_templates(db: Session = Depends(get_db)):
    return tpl.list_all(db)


@router.get("/{tid}")
def get_template(tid: str, db: Session = Depends(get_db)):
    if tid != tpl.PLAIN_ID and tpl.template_dir(tid) is None:
        raise HTTPException(404, "模板不存在")
    return tpl.info(tpl.load_template(tid), db.get(Template, tid))


@router.delete("/{tid}")
def delete_template(tid: str, db: Session = Depends(get_db)):
    row = db.get(Template, tid)
    if tid == tpl.PLAIN_ID or (row and row.source == "builtin"):
        raise HTTPException(403, "内置模板不能删除")
    if row is None:
        raise HTTPException(404, "模板不存在")
    d = tpl.template_dir(tid)
    db.delete(row)
    db.commit()
    if d and d.is_relative_to(tpl.get_settings().data_path):
        shutil.rmtree(d, ignore_errors=True)
    return {"ok": True}


@router.get("/{tid}/samples")
def samples(tid: str):
    from ..services.template_gen import sample_slides
    if tid != tpl.PLAIN_ID and tpl.template_dir(tid) is None:
        raise HTTPException(404, "模板不存在")
    return sample_slides(tpl.load_template(tid))


@router.post("/{tid}/check")
def recheck(tid: str):
    """Run the template check again (v0.3.2 5.4). Imported / generated templates are updated; built-in ones only get the
    rule check result back, nothing is written."""
    from ..services.template_check import run_check
    if tid != tpl.PLAIN_ID and tpl.template_dir(tid) is None:
        raise HTTPException(404, "模板不存在")
    return run_check(tid)


class Rename(BaseModel):
    name: str


@router.patch("/{tid}")
def rename(tid: str, body: Rename, db: Session = Depends(get_db)):
    import json
    row = db.get(Template, tid)
    if row is None or row.source == "builtin":
        raise HTTPException(403, "内置模板不能修改")
    row.name = body.name.strip()[:20] or row.name
    d = tpl.template_dir(tid)
    t = json.loads((d / "template.json").read_text(encoding="utf-8"))
    t["name"] = row.name
    (d / "template.json").write_text(json.dumps(t, ensure_ascii=False, indent=2), encoding="utf-8")
    db.commit()
    return tpl.info(tpl.load_template(tid), row)


class GenerateIn(BaseModel):
    style_text: str = ""
    reference_file_id: str | None = None
    name: str | None = None


@router.post("/generate")
def generate(body: GenerateIn):
    """Runs template generation in a background thread; streams progress as SSE."""
    import queue
    import threading

    from fastapi.responses import StreamingResponse

    from ..agent.loop import sse
    from ..db import SessionLocal
    from ..errors import describe_exception
    from ..models import File
    from ..services.template_gen import generate_template

    if not body.style_text.strip() and not body.reference_file_id:
        raise HTTPException(400, "请填写风格描述或上传参考图")
    q: queue.Queue = queue.Queue()

    def work():
        db = SessionLocal()
        try:
            ref = None
            if body.reference_file_id:
                f = db.get(File, body.reference_file_id)
                if f is None or f.kind != "image":
                    raise HTTPException(400, "参考图不存在")
                ref = open(f.path, "rb").read()
            t = generate_template(db, body.style_text, ref, body.name,
                                  progress=lambda step, label, state: q.put(sse("progress", {"step": step, "label": label, "state": state})))
            from ..services.template_gen import sample_slides
            q.put(sse("done", {"template": t, "samples": sample_slides(tpl.load_template(t["id"]))}))
        except Exception as e:  # noqa: BLE001
            err = describe_exception(e)
            q.put(sse("error", {"message": err.message}))
        finally:
            db.close()
            q.put(None)

    threading.Thread(target=work, daemon=True).start()

    def relay():
        while (chunk := q.get()) is not None:
            yield chunk
    return StreamingResponse(relay(), media_type="text/event-stream", headers={"Cache-Control": "no-cache"})


@router.post("/import")
async def import_template(request: Request):
    """Import a .pptx as a template. multipart (file, name?) or JSON {file_id, name?} for a file uploaded in a conversation.
    Streams SSE: progress (读取文件 / 识别页面类型 / 提取部件 / 生成预览), then done {template, samples, report} or error."""
    import queue
    import tempfile
    import threading
    from pathlib import Path

    from fastapi.responses import StreamingResponse

    from ..agent.loop import sse
    from ..db import SessionLocal
    from ..errors import describe_exception
    from ..models import File
    from ..services.template_build import import_pptx
    from ..services.template_import import MAX_FILE, ImportProblem

    tmpdir = None
    if request.headers.get("content-type", "").startswith("multipart/"):
        form = await request.form()
        up = form.get("file")
        if up is None or not getattr(up, "filename", None):
            raise HTTPException(400, "请选择一个 .pptx 文件")
        filename, name = up.filename, (form.get("name") or None)
        force = form.get("force") in ("1", "true")
        data = await up.read(MAX_FILE + 1)
        tmpdir = Path(tempfile.mkdtemp())
        path = tmpdir / "upload.pptx"
        path.write_bytes(data)
        conv_id = None
    else:
        body = await request.json()
        db = SessionLocal()
        try:
            f = db.get(File, body.get("file_id") or "")
            if f is None:
                raise HTTPException(404, "文件不存在")
            path, filename, conv_id = Path(f.path), f.name, f.conversation_id
        finally:
            db.close()
        name, force = body.get("name"), bool(body.get("force"))
    q: queue.Queue = queue.Queue()

    def work():
        db = SessionLocal()
        try:
            r = import_pptx(db, path, filename, name, conversation_id=conv_id, force=force,
                            progress=lambda step, label, state: q.put(sse("progress", {"step": step, "label": label, "state": state})))
            from ..services.template_gen import sample_slides
            q.put(sse("done", {**r, "samples": sample_slides(tpl.load_template(r["template"]["id"]))}))
        except ImportProblem as e:
            q.put(sse("error", {"message": str(e)}))
        except Exception as e:  # noqa: BLE001
            q.put(sse("error", {"message": describe_exception(e).message}))
        finally:
            db.close()
            if tmpdir:
                shutil.rmtree(tmpdir, ignore_errors=True)
            q.put(None)

    threading.Thread(target=work, daemon=True).start()

    def relay():
        while (chunk := q.get()) is not None:
            yield chunk
    return StreamingResponse(relay(), media_type="text/event-stream", headers={"Cache-Control": "no-cache"})
