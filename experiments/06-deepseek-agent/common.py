"""Shared helpers for the DeepSeek-as-main-model experiment. Keys are read from .env and never printed."""
import json
import re
import time
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parents[2]
EXP = Path(__file__).resolve().parent
OUT = EXP / "out"
DS_BASE = "https://api.deepseek.com"
PORTS = {"deepseek-flash": 8001, "deepseek-v4-pro": 8002, "gpt": 8003}
# USD per 1M tokens (low-peak / peak), from the DeepSeek Responses API docs (task doc 2.2). Peak price is used for estimates.
PRICE = {"deepseek-flash": {"in": (0.15, 0.3), "out": (0.6, 1.2)}, "deepseek-v4-pro": {"in": (0.66, 1.32), "out": (1.98, 3.96)}}


def env_value(name: str) -> str:
    for line in (ROOT / ".env").read_text(encoding="utf-8").splitlines():
        m = re.match(r"\s*([A-Za-z0-9_]+)\s*=\s*(.*?)\s*$", line)
        if m and m.group(1) == name:
            return m.group(2).strip().strip('"').strip("'")
    return ""


def balance() -> dict:
    """DeepSeek account balance (GET /user/balance)."""
    r = httpx.get(f"{DS_BASE}/user/balance", headers={"Authorization": f"Bearer {env_value('DEEPSEEK_API_KEY')}"}, timeout=20, trust_env=False)
    r.raise_for_status()
    return r.json()


def cost_usd(model: str, usage: dict | None, peak: bool = True) -> float:
    if not usage or model not in PRICE:
        return 0.0
    p = PRICE[model]
    k = 1 if peak else 0
    return (usage.get("input_tokens", 0) * p["in"][k] + usage.get("output_tokens", 0) * p["out"][k]) / 1e6


def log_jsonl(name: str, rec: dict) -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    rec = {"t": time.strftime("%Y-%m-%d %H:%M:%S"), **rec}
    with (OUT / name).open("a", encoding="utf-8") as f:
        f.write(json.dumps(rec, ensure_ascii=False) + "\n")
