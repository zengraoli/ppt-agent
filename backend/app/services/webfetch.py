"""Fetch a web page ourselves when DeepSeek's fetch fails (v0.3.1, after acceptance, item 3).

Direct connection first (trust_env=False, 4 s to connect); if it cannot connect or times out, through the proxy
(WEB_FETCH_PROXY; empty = OPENAI_PROXY_URL, "off" = never). Only http / https to public addresses (every redirect hop is
checked), at most 5 MB, only HTML and plain text. The text is taken from the HTML with lxml. Each attempt is recorded
in data/search_calls.jsonl with endpoint fetch_direct / fetch_proxy (not DeepSeek calls: not billable)."""
import ipaddress
import re
import socket
import time
from urllib.parse import urljoin, urlparse

import httpx

from ..config import get_settings
from ..errors import UserFacingError

UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36"
MAX_BYTES = 5 * 1024 * 1024
MAX_REDIRECTS = 5
MIN_TEXT = 200        # fewer characters of text than this: the page is probably rendered by scripts
DIRECT_TIMEOUT = httpx.Timeout(15, connect=4)
PROXY_TIMEOUT = httpx.Timeout(20, connect=8)
SKIP = {"script", "style", "noscript", "nav", "footer", "header", "aside", "form", "svg", "iframe", "button", "template", "select"}
BLOCK = {"p", "h1", "h2", "h3", "h4", "h5", "h6", "li", "pre", "table", "blockquote", "dt", "dd", "figcaption"}


class Blocked(Exception):
    """The address is not allowed (scheme, private address, ...)."""


def proxy_url() -> str | None:
    s = get_settings()
    v = (s.web_fetch_proxy or "").strip()
    if v.lower() == "off":
        return None
    return v or s.openai_proxy_url or None


def _public(ip: str) -> bool:
    """Globally reachable unicast addresses only (is_global also rejects 100.64.0.0/10 carrier-grade NAT, documentation
    ranges and the like, which the is_private family lets through)."""
    a = ipaddress.ip_address(ip)
    return a.is_global and not a.is_multicast


def check_url(url: str, resolve=socket.getaddrinfo) -> None:
    """Raise Blocked unless url is http(s) to a host that resolves only to public addresses."""
    u = urlparse(url)
    if u.scheme not in ("http", "https") or not u.hostname:
        raise Blocked("只能读取 http / https 网页")
    host = u.hostname
    try:
        ips = [host] if ipaddress.ip_address(host) else []
    except ValueError:
        if host == "localhost" or host.endswith(".localhost") or host.endswith(".local"):
            raise Blocked("不能读取本机或内网地址") from None
        try:
            ips = sorted({i[4][0] for i in resolve(host, None)})
        except OSError:
            ips = []  # not resolvable here: the direct attempt fails; the proxy resolves it on its side
    if any(not _public(ip.split("%")[0]) for ip in ips):
        raise Blocked("不能读取本机或内网地址")


def _get(client: httpx.Client, url: str, resolve=socket.getaddrinfo) -> tuple[str, str, bytes]:
    """GET following redirects by hand (each hop checked). Returns (final url, Content-Type header, body)."""
    for _ in range(MAX_REDIRECTS + 1):
        check_url(url, resolve)
        with client.stream("GET", url) as r:
            if r.status_code in (301, 302, 303, 307, 308) and r.headers.get("location"):
                url = urljoin(url, r.headers["location"])
                continue
            if r.status_code != 200:
                raise UserFacingError(f"网页返回 {r.status_code}", "not_found" if r.status_code == 404 else "server")
            raw = r.headers.get("content-type", "")
            ctype = raw.split(";")[0].strip().lower()
            if ctype and not (ctype in ("text/html", "application/xhtml+xml") or ctype.startswith("text/plain")):
                raise UserFacingError(f"这个网址不是网页（{ctype}），只能读取 HTML 和纯文本", "unsupported")
            body = b""
            for chunk in r.iter_bytes():
                body += chunk
                if len(body) > MAX_BYTES:
                    raise UserFacingError("网页超过 5 MB，没有读取", "too_large")
            return str(url), raw, body
    raise UserFacingError("重定向次数太多", "server")


def _text(node) -> str:
    return re.sub(r"\s+", " ", node.text_content()).strip()


def extract(html: str) -> tuple[str, str]:
    """(title, text): headings, paragraphs, lists, tables and code blocks as plain text; scripts, navigation, footers dropped."""
    import lxml.html
    doc = lxml.html.document_fromstring(html)
    title = _text(doc.find(".//title")) if doc.find(".//title") is not None else ""
    for bad in list(doc.iter(*SKIP)):
        if bad.getparent() is not None:
            bad.drop_tree()
    from lxml import etree
    for c in list(doc.iter(etree.Comment)):
        if c.getparent() is not None:
            c.drop_tree()
    out: list[str] = []

    def walk(el):
        tag = el.tag if isinstance(el.tag, str) else ""
        if tag in BLOCK:
            if tag == "table":
                for tr in el.iter("tr"):
                    cells = [_text(td) for td in tr if isinstance(td.tag, str) and td.tag in ("td", "th")]
                    if any(cells):
                        out.append(" | ".join(cells))
            elif tag == "pre":
                code = el.text_content().strip("\n")
                if code.strip():
                    out.append("```\n" + code + "\n```")
            else:
                t = _text(el)
                if t:
                    out.append(("#" * int(tag[1]) + " " if tag[0] == "h" and len(tag) == 2 else "- " if tag == "li" else "") + t)
            return
        if el.text and el.text.strip() and not any(isinstance(ch.tag, str) and ch.tag in BLOCK for ch in el.iter()):
            if tag not in ("html", "head"):
                t = _text(el)
                if t:
                    out.append(t)
                return
        for ch in el:
            walk(ch)
            if ch.tail and ch.tail.strip() and tag in ("div", "section", "article", "main", "body", "td"):
                out.append(ch.tail.strip())

    body = doc.find(".//body")
    walk(body if body is not None else doc)
    if not title:
        h1 = doc.find(".//h1")
        title = _text(h1) if h1 is not None else ""
    return title, "\n\n".join(out)


def fetch_page(url: str, resolve=socket.getaddrinfo, transport: httpx.BaseTransport | None = None,
               proxy_transport: httpx.BaseTransport | None = None) -> dict:
    """{"title", "url", "content", "via": "direct" | "proxy"}; raises UserFacingError with a readable reason."""
    from .deepseek import _record
    try:
        check_url(url, resolve)
    except Blocked as e:
        raise UserFacingError(str(e), "blocked", retryable=False) from None
    attempts = [("direct", None)]
    px = proxy_url()
    if px or proxy_transport is not None:
        attempts.append(("proxy", px))
    last: Exception | None = None
    for via, proxy in attempts:
        t0 = time.time()
        kw = {"transport": transport if via == "direct" else proxy_transport} if (transport or proxy_transport) else {"proxy": proxy}
        try:
            with httpx.Client(headers={"User-Agent": UA}, timeout=DIRECT_TIMEOUT if via == "direct" else PROXY_TIMEOUT,
                              trust_env=False, follow_redirects=False, **kw) as client:
                final, raw, body = _get(client, url, resolve)
                ctype = raw.split(";")[0].strip().lower()
        except Blocked as e:
            _record(f"fetch_{via}", {"url": url}, t0, None, None, "blocked", None)
            raise UserFacingError(str(e), "blocked", retryable=False) from None
        except httpx.TransportError as e:  # cannot connect / timed out: next way
            _record(f"fetch_{via}", {"url": url}, t0, None, None, type(e).__name__, None)
            last = e
            continue
        except UserFacingError as e:
            _record(f"fetch_{via}", {"url": url}, t0, None, None, e.code, None)
            raise
        text = body.decode(_charset(body, raw), errors="replace")
        if ctype.startswith("text/plain"):
            title, content = "", text.strip()
        else:
            title, content = extract(text)
        if len(content) < MIN_TEXT:
            _record(f"fetch_{via}", {"url": url}, t0, 200, {"content": content}, "too_short", None)
            raise UserFacingError(f"网页正文太短（{len(content)} 字），这个页面可能要靠脚本才能显示内容，读不到正文", "too_short")
        _record(f"fetch_{via}", {"url": url}, t0, 200, {"content": content}, None, None)
        return {"title": title, "url": final, "content": content, "via": via}
    reason = "直连和代理都连不上" if len(attempts) > 1 else "直连连不上，也没有配置代理"
    raise UserFacingError(f"读取网页失败：{reason}（{type(last).__name__ if last else ''}）", "network")


def _charset(body: bytes, ctype_header: str) -> str:
    h = re.search(r"charset=([\w-]+)", ctype_header or "", re.I)
    m = re.search(rb'<meta[^>]+charset=["\']?([\w-]+)', body[:4096], re.I)
    enc = h.group(1).lower() if h else m.group(1).decode("ascii", "ignore").lower() if m else "utf-8"
    try:
        "".encode(enc)
        return enc
    except LookupError:
        return "utf-8"
