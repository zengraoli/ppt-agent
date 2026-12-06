import json

import httpx
import openai
import pytest

from tests.test_agent import FakeClient, run


def status_error(code):
    req = httpx.Request("POST", "https://api.openai.com/v1/responses")
    return openai.APIStatusError("boom", response=httpx.Response(code, request=req), body=None)


class Failing(FakeClient):
    def __init__(self, exc):
        super().__init__([])
        self.exc = exc

    def create(self, **kw):
        raise self.exc


@pytest.mark.parametrize("exc,code,text", [
    (status_error(402), "balance", "余额不足"),
    (status_error(429), "rate_limit", "429"),
    (status_error(401), "auth", "密钥"),
    (openai.APIConnectionError(request=httpx.Request("POST", "https://x")), "network", "网络"),
    (status_error(503), "server", "503"),
])
def test_readable_errors_and_retry(client, monkeypatch, exc, code, text):
    from app.agent import loop
    cid = client.post("/api/conversations", json={}).json()["id"]
    monkeypatch.setattr(loop, "get_client", lambda: Failing(exc))
    events = [(c.split("\n")[0][7:], json.loads(c.split("\n")[1][6:])) for c in loop.run_turn(cid, {"text": "你好"})]
    err = [d for e, d in events if e == "error"]
    assert err and err[0]["code"] == code and text in err[0]["message"]
    msgs = client.get(f"/api/conversations/{cid}").json()["messages"]
    assert msgs[-1]["kind"] == "error" and msgs[-1]["content"]["code"] == code
    # retry re-runs the last user message without adding a new one
    ev, fake = run(client, monkeypatch, ["好的，你好！"], cid, {"retry": True})
    users = [i for i in fake.requests[0]["input"] if i.get("role") == "user"]
    assert len(users) == 1 and "你好" in users[0]["content"][0]["text"]
    assert ev[-1][0] == "done"


def test_deepseek_errors(monkeypatch):
    from app.errors import UserFacingError
    from app.services import deepseek

    class C:
        def post(self, *a, **k):
            return httpx.Response(402, request=httpx.Request("POST", "https://x"))
    monkeypatch.setattr(deepseek, "_client", lambda: C())
    with pytest.raises(UserFacingError) as e:
        deepseek.search("x")
    assert "余额不足" in e.value.message and e.value.retryable is False
