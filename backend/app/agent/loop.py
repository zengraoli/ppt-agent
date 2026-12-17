"""Agent loop: Responses API (stateless, streaming) + function tools. Yields SSE events."""
import json
import logging
import queue
import threading
import time
from collections.abc import Iterator
from dataclasses import dataclass, field

from ..config import get_settings
from ..db import SessionLocal
from ..errors import describe_exception
from ..models import Conversation, File
from ..services.openai_client import get_client, image_url, text_model
from ..store import add_message
from . import tools as tools_mod
from .context import build_input
from .prompts import SYSTEM

log = logging.getLogger(__name__)
MAX_STEPS = 24
FILE_WAIT_S = 120
PLAN_STAGES = ("intake", "clarify", "outline", "generating")


@dataclass
class Run:
    cancel: threading.Event = field(default_factory=threading.Event)


RUNS: dict[str, Run] = {}


def sse(event: str, data: dict) -> str:
    return f"event: {event}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"


def cancel_run(conv_id: str) -> bool:
    r = RUNS.get(conv_id)
    if r:
        r.cancel.set()
    return r is not None


def _mount_skill(db, conv: Conversation, skill_id: str) -> None:
    """v0.3.2 6.2: mount (frozen snapshot), switch or remove the conversation's skill. Ignored once there is a deck or while
    generating. A changed skill drops an outline that hasn't been approved yet, so the agent plans again."""
    if conv.deck_id or conv.stage == "generating":
        return
    from ..services import skills
    old = Conversation.loads(conv.skill_json)
    if skill_id:
        row = skills.get(db, skill_id)
        if row is None:
            return
        snap = skills.snapshot(row)
    else:
        snap = None
    if (old or {}).get("id") == (snap or {}).get("id") and (old or {}).get("version") == (snap or {}).get("version"):
        return
    conv.skill_json = Conversation.dumps(snap)
    if conv.outline_json or conv.stage == "outline":  # an outline was proposed but not approved (asked stays as it is)
        conv.outline_json = None
        conv.stage = "intake"


def _save_user(db, conv: Conversation, body: dict) -> tuple[int, list[dict]]:
    """Persist the user's input. Returns (first seq of this turn, images to attach this turn)."""
    images: list[dict] = []
    first = None
    if body.get("gen_mode") in ("template", "html"):  # chosen on the home page (v0.3.1 task doc 10.1)
        conv.gen_mode = body["gen_mode"]
    if body.get("template_id") and conv.gen_mode != "html":
        conv.template_id = body["template_id"]
    if body.get("skill_id") is not None:
        _mount_skill(db, conv, body["skill_id"])
    if body.get("style_hint"):
        reqs = Conversation.loads(conv.requirements_json) or {}
        reqs["style_hint"] = body["style_hint"].strip()[:200]
        conv.requirements_json = json.dumps(reqs, ensure_ascii=False)
    if body.get("retry"):
        from sqlalchemy import func, select
        from ..models import Message
        first = db.scalar(select(func.max(Message.seq)).where(Message.conversation_id == conv.id, Message.role == "user")) or 0
        return first, images
    if body.get("answers"):
        m = add_message(db, conv.id, "user", "answers", {"answers": body["answers"], "text": body.get("text") or ""})
        reqs = Conversation.loads(conv.requirements_json) or {}
        reqs.update({a["question"]: a["answer"] for a in body["answers"]})
        conv.requirements_json = json.dumps(reqs, ensure_ascii=False)
        first = m.seq
    elif body.get("outline_approval"):
        outline = body["outline_approval"]
        m = add_message(db, conv.id, "user", "outline_approval", {"outline": outline, "text": body.get("text") or ""})
        conv.outline_json = json.dumps(outline, ensure_ascii=False)
        conv.template_id = outline.get("template_id") or conv.template_id
        if outline.get("gen_mode") in ("template", "html"):  # the user may have switched it on the outline card
            conv.gen_mode = outline["gen_mode"]
        if conv.gen_mode == "html":
            conv.template_id = None
        from .tools_flow import outline_sources
        src = outline_sources(outline)  # the sources picked on the card (old outlines: image_mode)
        if src is not None:
            conv.image_mode = ",".join(src)
        conv.stage = "generating"
        if outline.get("title") and _auto_title(db, conv):
            conv.title = outline["title"].strip()[:40]
        first = m.seq
    elif body.get("annotations"):
        m = add_message(db, conv.id, "user", "annotations", {"items": body["annotations"], "text": body.get("text") or ""})
        first = m.seq
        for snap in body.get("snapshots") or []:
            images.append({"seq": m.seq, "url": snap["data_url"]})
    else:
        files = []
        for fid in body.get("file_ids") or []:
            f = db.get(File, fid)
            if f and f.conversation_id == conv.id:
                files.append({"id": f.id, "name": f.name, "kind": f.kind, "size": f.size})
        m = add_message(db, conv.id, "user", "text", {"text": body.get("text") or "", "files": files})
        first = m.seq
        if conv.title == "新对话" and body.get("text"):
            conv.title = body["text"].strip().splitlines()[0][:24]
        db.commit()  # _wait_files() expires the session; unsaved changes (the title) would be lost
        _wait_files(db, [f["id"] for f in files])
        for f in files:
            rec = db.get(File, f["id"])
            meta = File.loads(rec.meta_json) or {}
            if rec.kind == "image" and rec.status == "ready":
                from ..services.assets import resolve_src
                p = resolve_src(meta.get("url", ""))
                if p:
                    images.append({"seq": m.seq, "url": image_url(_shrink(p.read_bytes()), "image/jpeg")})
    db.commit()
    return first, images


def _auto_title(db, conv: Conversation) -> bool:
    """True while the title is still the automatic one (never renamed by the user)."""
    if conv.title == "新对话":
        return True
    from sqlalchemy import select
    from ..models import Message
    m = db.scalar(select(Message).where(Message.conversation_id == conv.id, Message.role == "user", Message.kind == "text").order_by(Message.seq))
    text = ((Message.loads(m.content_json) or {}).get("text") or "").strip() if m else ""
    return bool(text) and conv.title == text.splitlines()[0][:24]


def reasoning_effort(conv: Conversation) -> str:
    s = get_settings()
    return s.openai_reasoning_effort_plan if conv.stage in PLAN_STAGES else s.openai_reasoning_effort


def _shrink(data: bytes, side: int = 1024) -> bytes:
    import io
    from PIL import Image
    im = Image.open(io.BytesIO(data)).convert("RGB")
    im.thumbnail((side, side))
    buf = io.BytesIO()
    im.save(buf, "JPEG", quality=85)
    return buf.getvalue()


def _wait_files(db, ids: list[str]) -> None:
    deadline = time.time() + FILE_WAIT_S
    while ids and time.time() < deadline:
        db.expire_all()
        if all(db.get(File, i).status != "parsing" for i in ids):
            return
        time.sleep(0.5)


def is_running(conv_id: str) -> bool:
    return conv_id in RUNS


def run_turn(conv_id: str, body: dict) -> Iterator[str]:
    """Runs the agent in a background thread so a dropped HTTP connection doesn't interrupt it;
    this generator just relays the SSE events while the client is listening."""
    out: queue.Queue = queue.Queue()
    done = object()

    def worker():
        try:
            for chunk in _run_turn(conv_id, body):
                out.put(chunk)
        finally:
            out.put(done)

    threading.Thread(target=worker, daemon=True).start()
    while True:
        chunk = out.get()
        if chunk is done:
            return
        yield chunk


def _run_turn(conv_id: str, body: dict) -> Iterator[str]:
    run = Run()
    prev = RUNS.get(conv_id)
    if prev:
        prev.cancel.set()
    RUNS[conv_id] = run
    db = SessionLocal()
    events: queue.Queue = queue.Queue()
    try:
        conv = db.get(Conversation, conv_id)
        first_seq, images = _save_user(db, conv, body)
        ctx = tools_mod.ToolContext(db=db, conv=conv, emit=lambda e, d: events.put((e, d)),
                                    cancelled=run.cancel.is_set, current_images=images)
        client, settings = get_client(), get_settings()
        extra: list[dict] = []  # items produced during this turn (with reasoning, for the next step)
        stop = False
        usage = {"input_tokens": 0, "output_tokens": 0, "reasoning_tokens": 0, "requests": 0, "effort": reasoning_effort(conv)}
        for step in range(MAX_STEPS):
            if run.cancel.is_set():
                break
            inp = build_input(db, conv, first_seq, images)
            # replace this turn's stored tool items by the richer raw items (keeps encrypted reasoning)
            if extra:
                inp = _merge_turn_items(inp, extra)
            stream = client.responses.create(
                model=text_model(), instructions=SYSTEM, input=inp, tools=tools_mod.specs(ctx), store=False,
                stream=True, include=["reasoning.encrypted_content"],
                reasoning={"effort": reasoning_effort(conv)}, parallel_tool_calls=True)
            resp, text_parts = None, []
            for ev in stream:
                if run.cancel.is_set():
                    stream.close()
                    break
                if ev.type == "response.output_text.delta":
                    text_parts.append(ev.delta)
                    yield sse("message_delta", {"text": ev.delta})
                elif ev.type == "response.output_text.done":
                    text_parts.append("\n\n")
                    yield sse("message_delta", {"text": "\n\n"})
                elif ev.type in ("response.completed", "response.incomplete"):
                    resp = ev.response
                elif ev.type in ("response.failed", "error"):
                    raise RuntimeError(getattr(getattr(ev, "response", None), "error", None) or getattr(ev, "message", "模型出错"))
            if resp is None:
                break
            conv.last_input_tokens = resp.usage.input_tokens if resp.usage else 0
            _add_usage(usage, resp.usage)
            text = "".join(text_parts).strip()
            if text:
                add_message(db, conv.id, "assistant", "text", {"text": text})
            calls = [o for o in resp.output if o.type == "function_call"]
            if not calls:
                break
            extra.extend(o.model_dump(exclude_none=True, exclude={"status"}) for o in resp.output if o.type in ("reasoning", "function_call"))
            # store the whole step's calls before their results, so this turn is sent back as reasoning, calls, outputs
            # (DeepSeek's thinking mode rejects call, output, call, output); a cancelled call without output is dropped later
            for call in calls:
                add_message(db, conv.id, "assistant", "tool_call", {"call_id": call.call_id, "name": call.name, "arguments": call.arguments})
            for call in calls:
                if run.cancel.is_set():
                    break
                yield from _run_tool(ctx, call, events, extra)
                if tools_mod.REGISTRY.get(call.name) and tools_mod.REGISTRY[call.name].terminal:
                    stop = True
            if stop:
                break
        db.commit()
        if run.cancel.is_set():
            add_message(db, conv.id, "assistant", "text", {"text": "（已停止）"})
        from .compact import maybe_compact
        maybe_compact(db, conv)
        log.info("turn usage %s", usage)
        yield sse("done", {"stage": conv.stage, "usage": usage})
    except Exception as e:  # noqa: BLE001
        log.exception("agent run failed")
        err = describe_exception(e)
        try:
            add_message(db, conv_id, "assistant", "error", {"message": err.message, "code": err.code, "retryable": err.retryable})
        except Exception:  # noqa: BLE001
            pass
        yield sse("error", {"message": err.message, "code": err.code, "retryable": err.retryable})
    finally:
        if RUNS.get(conv_id) is run:
            RUNS.pop(conv_id, None)
        db.close()


def _add_usage(total: dict, u) -> None:
    if not u:
        return
    total["requests"] += 1
    total["input_tokens"] += getattr(u, "input_tokens", 0) or 0
    total["output_tokens"] += getattr(u, "output_tokens", 0) or 0
    det = getattr(u, "output_tokens_details", None)
    total["reasoning_tokens"] += (getattr(det, "reasoning_tokens", 0) or 0) if det else 0


def _merge_turn_items(inp: list[dict], extra: list[dict]) -> list[dict]:
    """Insert this turn's reasoning items before the first output of the step they belong to: the step's text if it has
    one (stored right before its calls; a text-only step ends the turn), otherwise its first function_call.
    DeepSeek's thinking mode rejects text, reasoning, calls."""
    before: dict[str, list[dict]] = {}
    pending: list[dict] = []
    for it in extra:
        if it.get("type") == "reasoning":
            pending.append(it)
        elif it.get("type") == "function_call":
            before[it["call_id"]] = pending
            pending = []
    out = []
    for it in inp:
        if it.get("type") == "function_call" and it.get("call_id") in before:
            rs = before.pop(it["call_id"])
            if out and out[-1].get("role") == "assistant":
                out[-1:-1] = rs
            else:
                out.extend(rs)
        out.append(it)
    return out


def _run_tool(ctx, call, events: queue.Queue, extra: list[dict]) -> Iterator[str]:
    t = tools_mod.REGISTRY.get(call.name)
    try:
        args = json.loads(call.arguments or "{}")
    except json.JSONDecodeError:
        args = {}
    label = t.label(args, ctx) if t else call.name
    yield sse("tool_start", {"name": call.name, "label": label})
    result: dict = {}

    def work():
        from ..services.deepseek import CALL_CONTEXT
        CALL_CONTEXT.set({"conversation_id": ctx.conv.id, "tool": call.name})  # tags search / fetch usage records
        try:
            if t is None:
                result["out"] = {"error": f"未知工具 {call.name}"}
            elif not t.available(ctx):
                result["out"] = {"error": "当前阶段不能使用这个工具"}
            else:
                result["out"] = t.fn(ctx, args)
        except Exception as e:  # noqa: BLE001
            log.exception("tool %s failed", call.name)
            result["out"] = {"error": describe_exception(e).message}
            result["failed"] = True

    th = threading.Thread(target=work, daemon=True)
    th.start()
    while th.is_alive() or not events.empty():
        try:
            ev, data = events.get(timeout=0.2)
            yield sse(ev, data)
        except queue.Empty:
            pass
    out = result.get("out")
    attach = out.pop("_attach", None) if isinstance(out, dict) else None  # images / PDF pages for the model to look at
    ok = not result.get("failed") and not (isinstance(out, dict) and out.get("error"))
    output = tools_mod.to_output(out)
    add_message(ctx.db, ctx.conv.id, "tool", "tool_result", {"call_id": call.call_id, "name": call.name, "output": output,
                                                             **({"attach": attach} if attach else {})})
    if not (t and t.terminal):
        add_message(ctx.db, ctx.conv.id, "assistant", "tool_step", {"name": call.name, "label": label, "ok": ok})
    yield sse("tool_end", {"name": call.name, "label": label, "ok": ok})
