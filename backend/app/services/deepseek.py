"""DeepSeek search / fetch tools. Direct connection (no proxy, trust_env=False)."""
from functools import lru_cache

import httpx

from ..config import get_settings
from ..errors import UserFacingError

ERRORS = {401: ("搜索服务密钥无效。", "auth"), 402: ("搜索服务余额不足。", "balance"),
          429: ("搜索请求太频繁，请稍后再试。", "rate_limit"), 404: ("这个网页抓取不到。", "not_found")}


@lru_cache
def _client() -> httpx.Client:
    s = get_settings()
    return httpx.Client(base_url=s.deepseek_base_url, timeout=httpx.Timeout(30, connect=10), trust_env=False,
                        headers={"Authorization": f"Bearer {s.deepseek_api_key}"})


def _post(path: str, body: dict) -> dict:
    try:
        r = _client().post(path, json=body)
    except httpx.HTTPError as e:
        raise UserFacingError(f"搜索服务连接失败：{type(e).__name__}", "network") from e
    if r.status_code != 200:
        msg, code = ERRORS.get(r.status_code, (f"搜索服务出错（{r.status_code}）。", "server"))
        raise UserFacingError(msg, code, retryable=r.status_code not in (401, 402))
    return r.json()


def search(query: str, count: int = 5, need_content: bool = False) -> list[dict]:
    data = _post("/v1/tools/search", {"query": query[:128], "count": max(1, min(50, count)), "need_content": need_content})
    return data.get("results", [])


def fetch(url: str) -> dict:
    return _post("/v1/tools/fetch", {"url": url})
