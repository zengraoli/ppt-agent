"""Manual connectivity tests: python -m pytest -m live tests/test_live.py"""
import pytest

pytestmark = pytest.mark.live


def test_openai_via_proxy():
    from app.services.openai_client import plain
    assert "pong" in plain("Reply with exactly one word.", "Say pong").lower()


def test_deepseek_search_and_fetch():
    from app.services import deepseek
    results = deepseek.search("大熊猫 保护", count=3)
    assert results and results[0]["url"].startswith("http")
    page = deepseek.fetch(results[0]["url"])
    assert page.get("content")


def test_openai_structured():
    from app.services.openai_client import structured
    out = structured("Extract.", "张三今年 18 岁", "p", {"type": "object", "additionalProperties": False,
                     "required": ["name", "age"], "properties": {"name": {"type": "string"}, "age": {"type": "integer"}}})
    assert out["age"] == 18
