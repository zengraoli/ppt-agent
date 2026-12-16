"""Reading a web page ourselves when DeepSeek's fetch fails (v0.3.1, after acceptance, item 3). No network: httpx.MockTransport."""
import json

import httpx
import pytest

from app.errors import UserFacingError
from app.services import webfetch

PUBLIC = lambda host, port: [(2, 1, 6, "", ("93.184.216.34", 0))]  # noqa: E731
ARTICLE = ("<html><head><title>DeepSeek-V4.1-Flash 模型卡</title><style>.x{}</style><script>var a=1</script></head><body>"
           "<nav>首页 模型 数据集</nav><header>登录</header><main><h1>DeepSeek-V4.1-Flash</h1>"
           "<p>" + "这是一个用于长程任务的轻量模型，支持百万字上下文。" * 6 + "</p>"
           "<h2>评测</h2><table><tr><th>基准</th><th>得分</th></tr><tr><td>MMLU</td><td>88.1</td></tr></table>"
           "<ul><li>开源权重</li><li>MIT 协议</li></ul><pre>pip install deepseek</pre></main><footer>版权所有</footer></body></html>")


_real = webfetch.fetch_page


def calls():
    from app.config import get_settings
    p = get_settings().data_path / "search_calls.jsonl"
    return [json.loads(x) for x in p.read_text(encoding="utf-8").splitlines()] if p.exists() else []


def ok_transport(html=ARTICLE, ctype="text/html; charset=utf-8"):
    return httpx.MockTransport(lambda req: httpx.Response(200, headers={"content-type": ctype}, content=html.encode("utf-8")))


def failing(exc):
    def handler(req):
        raise exc("down", request=req)
    return httpx.MockTransport(handler)


def test_extract_main_text():
    title, text = webfetch.extract(ARTICLE)
    assert title == "DeepSeek-V4.1-Flash 模型卡"
    assert "# DeepSeek-V4.1-Flash" in text and "## 评测" in text and "基准 | 得分" in text and "MMLU | 88.1" in text
    assert "- 开源权重" in text and "```\npip install deepseek\n```" in text
    assert "var a" not in text and "首页 模型" not in text and "版权所有" not in text and "登录" not in text


def test_deepseek_fails_then_direct_works(monkeypatch):
    from app.agent import tools_search
    from app.services import deepseek

    def boom(url):
        raise UserFacingError("这个网页抓取不到。", "not_found")
    monkeypatch.setattr(deepseek, "fetch", boom)
    monkeypatch.setattr(webfetch, "fetch_page", lambda url: _real(url, resolve=PUBLIC, transport=ok_transport()))
    out = tools_search.web_fetch(None, {"url": "https://huggingface.co/x"})
    assert out["via"] == "direct" and "长程任务" in out["content"] and out["title"].startswith("DeepSeek")
    assert [c["endpoint"] for c in calls()] == ["fetch_direct"] and calls()[0]["ok"]



def test_direct_timeout_then_proxy(monkeypatch):
    out = webfetch.fetch_page("https://artificialanalysis.ai/m", resolve=PUBLIC, transport=failing(httpx.ConnectTimeout),
                              proxy_transport=ok_transport())
    assert out["via"] == "proxy"
    rec = calls()
    assert [c["endpoint"] for c in rec] == ["fetch_direct", "fetch_proxy"] and not rec[0]["ok"] and rec[1]["ok"]
    assert rec[0]["error"] == "ConnectTimeout"


def test_both_fail_readable_error():
    with pytest.raises(UserFacingError) as e:
        webfetch.fetch_page("https://example.org/", resolve=PUBLIC, transport=failing(httpx.ConnectError),
                            proxy_transport=failing(httpx.ReadTimeout))
    assert "直连和代理都连不上" in e.value.message


@pytest.mark.parametrize("url", ["http://127.0.0.1/admin", "http://10.0.0.5/", "http://192.168.1.1/", "http://169.254.169.254/latest",
                                 "http://[::1]/", "http://localhost:8000/", "file:///etc/passwd", "ftp://example.org/x"])
def test_private_and_odd_addresses_refused(url):
    with pytest.raises(UserFacingError) as e:
        webfetch.fetch_page(url, resolve=PUBLIC, transport=ok_transport())
    assert e.value.code == "blocked"


def test_host_resolving_to_private_refused():
    inner = lambda host, port: [(2, 1, 6, "", ("10.1.2.3", 0))]  # noqa: E731
    with pytest.raises(UserFacingError) as e:
        webfetch.fetch_page("https://intranet.example.com/", resolve=inner, transport=ok_transport())
    assert e.value.code == "blocked"


def test_redirect_to_private_refused():
    def handler(req):
        if req.url.host == "public.example.com":
            return httpx.Response(302, headers={"location": "http://127.0.0.1:8000/api/conversations"})
        return httpx.Response(200, headers={"content-type": "text/html"}, content=ARTICLE.encode())
    res = lambda host, port: [(2, 1, 6, "", ("127.0.0.1" if host == "127.0.0.1" else "93.184.216.34", 0))]  # noqa: E731
    with pytest.raises(UserFacingError) as e:
        webfetch.fetch_page("https://public.example.com/a", resolve=res, transport=httpx.MockTransport(handler))
    assert e.value.code == "blocked"


def test_too_short_page():
    html = "<html><head><title>App</title></head><body><div id='root'></div><script>render()</script></body></html>"
    with pytest.raises(UserFacingError) as e:
        webfetch.fetch_page("https://spa.example.com/", resolve=PUBLIC, transport=ok_transport(html))
    assert e.value.code == "too_short" and "脚本" in e.value.message


def test_non_html_and_too_large():
    with pytest.raises(UserFacingError) as e:
        webfetch.fetch_page("https://example.com/a.pdf", resolve=PUBLIC, transport=ok_transport("%PDF", "application/pdf"))
    assert e.value.code == "unsupported"
    big = "<html><body><p>" + "字" * (webfetch.MAX_BYTES // 3 + 10) + "</p></body></html>"
    with pytest.raises(UserFacingError) as e:
        webfetch.fetch_page("https://example.com/big", resolve=PUBLIC, transport=ok_transport(big))
    assert e.value.code == "too_large"


def test_proxy_setting(monkeypatch):
    from app.config import get_settings
    monkeypatch.setenv("OPENAI_PROXY_URL", "http://p.example:1")
    get_settings.cache_clear()
    assert webfetch.proxy_url() == "http://p.example:1"
    monkeypatch.setenv("WEB_FETCH_PROXY", "http://q.example:2")
    get_settings.cache_clear()
    assert webfetch.proxy_url() == "http://q.example:2"
    monkeypatch.setenv("WEB_FETCH_PROXY", "off")
    get_settings.cache_clear()
    assert webfetch.proxy_url() is None


def test_usage_script_does_not_bill_own_fetches():
    import importlib.util
    from pathlib import Path
    spec = importlib.util.spec_from_file_location("search_usage", Path(__file__).resolve().parents[2] / "scripts" / "search_usage.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    recs = [{"t": "2026-12-16 10:00:00", "endpoint": "fetch", "conversation_id": "c", "ok": False},
            {"t": "2026-12-16 10:00:01", "endpoint": "fetch_direct", "conversation_id": "c", "ok": False},
            {"t": "2026-12-16 10:00:05", "endpoint": "fetch_proxy", "conversation_id": "c", "ok": True},
            {"t": "2026-12-16 10:00:09", "endpoint": "search", "conversation_id": "c", "ok": True}]
    row = mod.summarize(recs, "conversation")[0]
    assert row == {"key": "c", "search": 1, "fetch": 1, "failed": 1, "billable": 1, "own_fetch": 2}
