"""Shared helpers for Phase 0 experiments. Reads secrets from .env only."""
import json
import os
import time
from pathlib import Path

import httpx
from dotenv import load_dotenv
from openai import OpenAI

ROOT = Path(__file__).resolve().parents[1]
load_dotenv(ROOT / ".env")

IMAGE_LOG = ROOT / "experiments" / "image_calls.jsonl"


def openai_client(timeout: float = 300) -> OpenAI:
    proxy = os.environ.get("OPENAI_PROXY_URL") or None
    return OpenAI(api_key=os.environ["OPENAI_API_KEY"], http_client=httpx.Client(proxy=proxy, timeout=timeout))


def deepseek_client(timeout: float = 30) -> httpx.Client:
    return httpx.Client(
        base_url=os.environ.get("DEEPSEEK_BASE_URL", "https://api.deepseek.com"),
        headers={"Authorization": f"Bearer {os.environ['DEEPSEEK_API_KEY']}"},
        timeout=timeout,
        trust_env=False,
    )


def log_image_call(purpose: str, model: str, quality: str, seconds: float, ok: bool, usage=None) -> None:
    rec = {"t": time.strftime("%Y-%m-%d %H:%M:%S"), "purpose": purpose, "model": model, "quality": quality,
           "seconds": round(seconds, 1), "ok": ok, "usage": usage}
    with IMAGE_LOG.open("a", encoding="utf-8") as f:
        f.write(json.dumps(rec, ensure_ascii=False) + "\n")


def image_call_count() -> int:
    return sum(1 for _ in IMAGE_LOG.open(encoding="utf-8")) if IMAGE_LOG.exists() else 0
