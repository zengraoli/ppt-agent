"""DeepSeek search / fetch tools. Direct connection (no proxy, trust_env=False).

Every call is recorded in data/search_calls.jsonl (one JSON object per line, for usage / credit accounting) and logged.
The conversation and tool are taken from CALL_CONTEXT, which the agent loop sets in each tool's worker thread."""
import contextvars
import json
import logging
import threading
import time
from functools import lru_cache

import httpx

from ..config import get_settings
from ..errors import UserFacingError

log = logging.getLogger(__name__)
CALL_CONTEXT: contextvars.ContextVar[dict] = contextvars.ContextVar("deepseek_call_context", default={})
_log_lock = threading.Lock()

ERRORS = {401: ("搜索服务密钥无效。", "auth"), 402: ("搜索服务余额不足。", "balance"),
          429: ("搜索请求太频繁，请稍后再试。", "rate_limit"), 404: ("这个网页抓取不到。", "not_found")}


@lru_cache
def _client() -> httpx.Client:
    s = get_settings()
    return httpx.Client(base_url=s.deepseek_base_url, timeout=httpx.Timeout(30, connect=10), trust_env=False,
                        headers={"Authorization": f"Bearer {s.deepseek_api_key}"})


def _record(endpoint: str, body: dict, t0: float, status: int | None, data: dict | None, error: str | None,
            trace_id: str | None) -> None:
    ctx = CALL_CONTEXT.get()
    rec = {"t": time.strftime("%Y-%m-%d %H:%M:%S"), "endpoint": endpoint, "conversation_id": ctx.get("conversation_id"),
           "tool": ctx.get("tool"), "ok": error is None, "status": status, "seconds": round(time.time() - t0, 2)}
    if endpoint == "search":
        rec.update(query=body.get("query"), count=body.get("count"), results=len((data or {}).get("results") or []))
    else:
        rec.update(url=body.get("url"), content_chars=len((data or {}).get("content") or ""))
    if error:
        rec["error"] = error
    if trace_id:
        rec["trace_id"] = trace_id
    try:
        path = get_settings().data_path / "search_calls.jsonl"
        path.parent.mkdir(parents=True, exist_ok=True)
        with _log_lock, path.open("a", encoding="utf-8") as f:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")
    except OSError:
        log.exception("could not write search_calls.jsonl")
    what = f"query={rec.get('query')!r} results={rec.get('results')}" if endpoint == "search" else f"url={rec.get('url')} chars={rec.get('content_chars')}"
    log.info("deepseek %s %s conv=%s tool=%s status=%s %.2fs%s", endpoint, what, rec["conversation_id"], rec["tool"], status,
             rec["seconds"], f" error={error}" if error else "")


def _post(path: str, body: dict) -> dict:
    endpoint = path.rsplit("/", 1)[-1]
    t0 = time.time()
    try:
        r = _client().post(path, json=body)
    except httpx.HTTPError as e:
        _record(endpoint, body, t0, None, None, type(e).__name__, None)
        raise UserFacingError(f"搜索服务连接失败：{type(e).__name__}", "network") from e
    trace = r.headers.get("x-ds-trace-id")
    if r.status_code != 200:
        _record(endpoint, body, t0, r.status_code, None, f"http_{r.status_code}", trace)
        msg, code = ERRORS.get(r.status_code, (f"搜索服务出错（{r.status_code}）。", "server"))
        raise UserFacingError(msg, code, retryable=r.status_code not in (401, 402))
    data = r.json()
    _record(endpoint, body, t0, 200, data, None, trace)
    return data


def search(query: str, count: int = 5, need_content: bool = False) -> list[dict]:
    data = _post("/v1/tools/search", {"query": query[:128], "count": max(1, min(50, count)), "need_content": need_content})
    return data.get("results", [])


def fetch(url: str) -> dict:
    return _post("/v1/tools/fetch", {"url": url})
