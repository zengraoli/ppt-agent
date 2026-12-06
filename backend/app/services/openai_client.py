"""OpenAI client. Only this client uses the proxy (OPENAI_PROXY_URL); nothing sets a global proxy."""
import base64
import json
import threading
import time
from functools import lru_cache

import httpx
from openai import OpenAI

from ..config import get_settings

_log_lock = threading.Lock()


@lru_cache
def get_client() -> OpenAI:
    s = get_settings()
    http = httpx.Client(proxy=s.openai_proxy_url or None, timeout=httpx.Timeout(300, connect=10), trust_env=False)
    return OpenAI(api_key=s.openai_api_key, http_client=http, max_retries=5)


def text_model() -> str:
    return get_settings().openai_text_model


def structured(instructions: str, content: list | str, name: str, schema: dict, effort: str | None = None) -> dict:
    """One-shot structured output call (Responses API, stateless)."""
    if isinstance(content, str):
        content = [{"type": "input_text", "text": content}]
    r = get_client().responses.create(
        model=text_model(), instructions=instructions, store=False,
        reasoning={"effort": effort or get_settings().openai_reasoning_effort},
        input=[{"role": "user", "content": content}],
        text={"format": {"type": "json_schema", "name": name, "schema": schema, "strict": True}})
    return json.loads(r.output_text)


def plain(instructions: str, text: str, effort: str = "low") -> str:
    r = get_client().responses.create(model=text_model(), instructions=instructions, store=False,
                                      reasoning={"effort": effort}, input=text)
    return r.output_text.strip()


def image_url(data: bytes, mime: str = "image/png") -> str:
    return f"data:{mime};base64," + base64.b64encode(data).decode()


def log_image_call(purpose: str, model: str, quality: str, seconds: float, ok: bool, usage=None) -> None:
    path = get_settings().data_path / "image_calls.jsonl"
    path.parent.mkdir(parents=True, exist_ok=True)
    rec = {"t": time.strftime("%Y-%m-%d %H:%M:%S"), "purpose": purpose, "model": model, "quality": quality,
           "seconds": round(seconds, 1), "ok": ok, "usage": usage}
    with _log_lock, path.open("a", encoding="utf-8") as f:
        f.write(json.dumps(rec, ensure_ascii=False) + "\n")


def generate_image(prompt: str, *, fast: bool = False, size: str = "1536x864", quality: str | None = None,
                   reference: bytes | None = None, purpose: str = "image") -> bytes:
    """Text-to-image (generations) or reference-guided (edits). Returns PNG bytes. Every call is logged."""
    s = get_settings()
    model = s.openai_image_model_fast if fast else s.openai_image_model
    quality = quality or (s.image_quality_fast if fast else s.image_quality)
    t, ok, usage = time.time(), False, None
    try:
        kw = dict(model=model, prompt=prompt, size=size, quality=quality, n=1, output_format="png")
        if reference:
            r = get_client().images.edit(image=("ref.png", reference, "image/png"), **kw)
        else:
            r = get_client().images.generate(**kw)
        ok = True
        usage = r.usage.model_dump() if getattr(r, "usage", None) else None
        return base64.b64decode(r.data[0].b64_json)
    finally:
        log_image_call(purpose, model, quality, time.time() - t, ok, usage)
