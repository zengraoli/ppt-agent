"""Find usable pictures in web pages about a topic (v0.1 task doc 9.4; v0.3.1 round 7, task doc 16.4).

Search results are no longer dropped by domain: domestic sites are fetched directly, other sites directly with a 3 s
connect timeout and through the web-fetch proxy (WEB_FETCH_PROXY / OPENAI_PROXY_URL) when that fails; without a proxy
they are skipped. At most 12 candidates go to the picking model. Returns the pictures and the counts of every step."""
import base64
import hashlib
import io
import re
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from urllib.parse import urljoin, urlparse

import httpx
from PIL import Image
from sqlalchemy.orm import Session

from . import deepseek, webfetch
from .assets import asset_url, save_asset
from .openai_client import structured

UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36"
BAD_NAME = re.compile(r"logo|icon|qrcode|qr_code|avatar|sprite|banner_ad|placeholder|loading", re.I)
IMG_RE = re.compile(r"<img\b[^>]*>", re.I)
ATTR_RE = re.compile(r'\b(data-src|data-original|data-lazy-src|src)\s*=\s*["\']([^"\']+)["\']', re.I)
OG_RE = re.compile(r'<meta[^>]+(?:property|name)=["\'](?:og:image|twitter:image)["\'][^>]*>', re.I)
CONTENT_RE = re.compile(r'content=["\']([^"\']+)["\']', re.I)
MAX_PAGES, MAX_CANDIDATES, PER_PAGE = 24, 12, 3
TIME_BUDGET = 45       # seconds for search + downloads; what's found by then goes to the picking model (whole tool: about 90 s)
WORKERS = 8            # pages downloaded in parallel
PAGE_TIMEOUT = httpx.Timeout(5, connect=3)
PROXY_TIMEOUT = httpx.Timeout(8, connect=5)
THUMB = 384            # long side of the thumbnails sent to the picking model
# domestic design / architecture media (case images, site plans), searched like news sites
DESIGN_DOMAINS = ("gooood.cn", "archdaily.cn", "landscape.cn", "zhulong.com", "rushi.net.cn", "archcollege.com",
                  "ikuku.cn", "mooool.com", "iarch.cn", "goood.cn", "chla.com.cn", "abbs.com.cn")
# other domestic hosts without a .cn suffix
DOMESTIC_EXTRA = ("163.com", "qq.com", "sohu.com", "ifeng.com", "36kr.com", "eastmoney.com", "dfcfw.com", "zhihu.com",
                  "bilibili.com", "toutiao.com", "baidu.com", "douban.com", "weibo.com", "huxiu.com", "jiemian.com",
                  "yicai.com", "cls.cn", "guancha.cn", "huanqiu.com", "zhulong.com", "xinhuanet.com", "cctv.com")
NEWS_DOMAINS = ("thepaper.cn", "news.cn", "xinhuanet.com", "people.com.cn", "chinanews.com", "cctv.com", "cnr.cn",
                "chinadaily.com.cn", "gmw.cn", "ce.cn", "huanqiu.com", "bjnews.com.cn", "jiemian.com", "yicai.com",
                "caixin.com", "36kr.com", "ifeng.com", "163.com", "sina.com.cn", "sohu.com", "qq.com", "guancha.cn",
                "cls.cn", "stcn.com", "cnstock.com", "sciencenet.cn", "dfcfw.com", "eastmoney.com")
# document libraries mostly host scanned pages / PPT slides: searched last
DOC_DOMAINS = ("wenku.baidu.com", "doc88.com", "docin.com", "book118.com", "360doc.com", "renrendoc.com", "mbalib.com",
               "wenku.so.com", "taodocs.com", "zhangqiaokeyan.com", "max.book118.com", "doc.mbalib.com", "ppt.zol.com.cn",
               "1ppt.com", "51pptmoban.com", "docer.com", "ibaotu.com", "588ku.com")
BROADEN_SCHEMA = {"type": "object", "additionalProperties": False, "required": ["queries"],
                  "properties": {"queries": {"type": "array", "items": {"type": "string"}}}}


def _host_in(url: str, domains: tuple[str, ...]) -> bool:
    host = urlparse(url).netloc.lower()
    return any(host == d or host.endswith("." + d) for d in domains)


def is_news(url: str) -> bool:
    return _host_in(url, NEWS_DOMAINS) or _host_in(url, DESIGN_DOMAINS)


def is_domestic(url: str) -> bool:
    """Sites reachable quickly from mainland China without a proxy (direct connection)."""
    host = (urlparse(url).hostname or "").lower()
    return host.endswith(".cn") or _host_in(url, DOMESTIC_EXTRA + NEWS_DOMAINS + DESIGN_DOMAINS + DOC_DOMAINS)


def is_doc_site(url: str) -> bool:
    return _host_in(url, DOC_DOMAINS)


def page_rank(url: str) -> int:
    """0 = news site, 1 = other, 2 = document library."""
    return 0 if is_news(url) else 2 if is_doc_site(url) else 1


def search_pages(queries: list[str], seen: set[str]) -> list[dict]:
    """Search each query, dedupe (no site is dropped any more); news / design sites first, document libraries last
    (search order kept within each group)."""
    out = []
    for q in queries:
        for r in deepseek.search(q, count=10):
            if r["url"] not in seen:
                seen.add(r["url"])
                out.append(r)
    return sorted(out, key=lambda r: page_rank(r["url"]))


QUERY_SCHEMA = {"type": "object", "additionalProperties": False, "required": ["queries", "broader"],
                "properties": {"queries": {"type": "array", "items": {"type": "string"}},
                               "broader": {"type": "array", "items": {"type": "string"}}}}


def plan_queries(topic: str) -> tuple[list[str], list[str]]:
    """Short Chinese search words for the topic (the agent's topic can be a long English sentence)."""
    try:
        d = structured("给 PPT 配图找网页图片，把主题改写成搜索词。queries：2–3 个简短的搜索词（每个不超过 16 个字），"
                       "至少 2 个必须保留主题里的专名（产品名、版本号、项目名、地名、人名，原样保留，例如 DeepSeek-V4.1、C919），"
                       "外国地名、人名可以写常见中文译名；不要改写成“官方演示”“技术解读”这类泛词。"
                       "broader：3 个更宽泛的词（上位概念或相关的著名事件 / 地点），也尽量带上专名。不要堆砌网站名和图纸类型。",
                       f"主题：{topic}", "queries", QUERY_SCHEMA, effort="low")
        q = [x.strip()[:24] for x in d["queries"] if x.strip()][:3]
        b = [x.strip()[:24] for x in d["broader"] if x.strip()][:3]
        if q:
            return q, b
    except Exception:  # noqa: BLE001
        pass
    words = [w for w in re.split(r"[\s，,、]+", topic) if w]
    return [" ".join(words[:3])[:24] or topic[:12]], words[:2]


def broader_queries(topic: str) -> list[str]:
    return plan_queries(topic)[1]


PICK_SCHEMA = {"type": "object", "additionalProperties": False, "required": ["picks"],
               "properties": {"picks": {"type": "array", "items": {
                   "type": "object", "additionalProperties": False, "required": ["index", "caption"],
                   "properties": {"index": {"type": "integer"}, "caption": {"type": "string"}}}}}}


def extract_image_urls(html: str, base: str) -> list[str]:
    urls = [m.group(1) for tag in OG_RE.findall(html) if (m := CONTENT_RE.search(tag))]
    for tag in IMG_RE.findall(html):
        attrs = {k.lower(): v for k, v in ATTR_RE.findall(tag)}
        src = attrs.get("data-src") or attrs.get("data-original") or attrs.get("data-lazy-src") or attrs.get("src")
        if src and not src.startswith("data:"):
            urls.append(src)
    out, seen = [], set()
    for u in urls:
        u = urljoin(base, u.strip())
        path = urlparse(u).path.lower()
        if u in seen or not u.startswith("http") or path.endswith((".gif", ".svg")) or BAD_NAME.search(path):
            continue
        seen.add(u)
        out.append(u)
    return out


def usable(data: bytes) -> Image.Image | None:
    if len(data) < 30_000:
        return None
    try:
        im = Image.open(io.BytesIO(data))
        im.load()
    except Exception:  # noqa: BLE001
        return None
    w, h = im.size
    return im if w >= 600 and h >= 350 and 0.5 <= w / h <= 3 else None


def collect(topic: str, cancelled=lambda: False, want: int = 6, budget: float = TIME_BUDGET, progress=lambda label: None,
            stats: dict | None = None) -> list[dict]:
    """Candidates from the result pages; if fewer than want*1.5, search again with broader words. Stops at the time
    budget and uses what it has. stats (optional) gets queries / pages / candidates."""
    stats = stats if stats is not None else {}
    deadline = time.time() + budget
    seen: set[str] = set()
    cands: list[dict] = []
    hashes: set[str] = set()
    progress("正在搜索")
    queries, broader = plan_queries(topic)
    pages = search_pages(queries, seen)
    stats.update(queries=list(queries), pages=len(pages))
    progress("正在下载")
    _collect_from(pages, cands, hashes, lambda: cancelled() or time.time() > deadline)
    if len(cands) < min(MAX_CANDIDATES, int(want * 1.5)) and not cancelled() and time.time() < deadline - 10:
        progress("正在搜索")
        more = search_pages(broader, seen)
        stats["queries"] += list(broader)
        stats["pages"] += len(more)
        progress("正在下载")
        _collect_from(more, cands, hashes, lambda: cancelled() or time.time() > deadline)
    stats["candidates"] = len(cands)
    return cands


def safe_get(web: httpx.Client, url: str, headers: dict | None = None, max_redirects: int = 5) -> httpx.Response:
    """GET that follows redirects by hand: the address and every redirect hop go through webfetch.check_url (no
    private / loopback / link-local / shared addresses). Raises webfetch.Blocked or httpx errors."""
    for _ in range(max_redirects + 1):
        webfetch.check_url(url)
        r = web.get(url, headers=headers or {})
        if r.status_code in (301, 302, 303, 307, 308) and r.headers.get("location"):
            url = urljoin(str(r.url), r.headers["location"])
            continue
        return r
    raise httpx.TooManyRedirects("too many redirects", request=r.request)


def _page_images(web: httpx.Client, res: dict, hashes: set[str], lock: threading.Lock, stop, proxied: httpx.Client | None = None) -> list[dict]:
    """Pictures of one result page. Domestic sites directly; other sites directly first (3 s to connect) and through the
    proxy client when that cannot connect; the page's pictures are fetched the same way as the page. The page, every
    picture and every redirect hop are checked (safe_get)."""
    out = []
    try:
        page = safe_get(web, res["url"])
    except webfetch.Blocked:
        return out
    except httpx.TransportError:
        if proxied is None or is_domestic(res["url"]):
            return out
        web = proxied
        try:
            page = safe_get(web, res["url"])
        except (httpx.HTTPError, webfetch.Blocked):
            return out
    except httpx.HTTPError:
        return out
    if page.status_code != 200:
        return out
    for iu in extract_image_urls(page.text, str(page.url))[:15]:
        if stop():
            break
        try:
            ir = safe_get(web, iu, headers={"Referer": str(page.url)})
        except (httpx.HTTPError, webfetch.Blocked):
            continue
        if ir.status_code != 200 or usable(ir.content) is None:
            continue
        h = hashlib.sha1(ir.content).hexdigest()
        with lock:
            if h in hashes:
                continue
            hashes.add(h)
        out.append({"data": ir.content, "page_url": res["url"], "page_title": res.get("title", ""),
                    "site_name": res.get("site_name") or urlparse(res["url"]).netloc})
        if len(out) >= PER_PAGE:
            break
    return out


def _collect_from(results: list[dict], cands: list[dict], hashes: set[str], cancelled) -> None:
    """Download pages in parallel (WORKERS at a time, short timeouts); keep page order among the results."""
    lock = threading.Lock()
    stop = lambda: cancelled() or len(cands) >= MAX_CANDIDATES  # noqa: E731
    pages = results[:MAX_PAGES]
    found: dict[int, list[dict]] = {}
    px = webfetch.proxy_url()
    proxied = httpx.Client(headers={"User-Agent": UA}, timeout=PROXY_TIMEOUT, follow_redirects=False, trust_env=False, proxy=px) if px else None
    with httpx.Client(headers={"User-Agent": UA}, timeout=PAGE_TIMEOUT, follow_redirects=False, trust_env=False) as web, \
            ThreadPoolExecutor(WORKERS) as pool:
        futs = {pool.submit(_page_images, web, r, hashes, lock, stop, proxied): i for i, r in enumerate(pages)}
        for fut in as_completed(futs):
            try:
                found[futs[fut]] = fut.result()
            except Exception:  # noqa: BLE001
                found[futs[fut]] = []
            if stop():
                for f in futs:
                    f.cancel()
                break
    if proxied is not None:
        proxied.close()
    for i in sorted(found):
        for c in found[i]:
            if len(cands) < MAX_CANDIDATES:
                cands.append(c)


def _thumb(data: bytes) -> str:
    im = Image.open(io.BytesIO(data)).convert("RGB")
    im.thumbnail((THUMB, THUMB))
    buf = io.BytesIO()
    im.save(buf, "JPEG", quality=80)
    return "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode()


def pick_rules(count: int, allow_figures: bool) -> str:
    common = ("必须排除：广告、logo、二维码、人物头像、带明显水印或台标的图、来自与主题无关的文章的图、PPT 页面或文档的截图。"
              "建筑、景观、产品这类设计主题，总平面、剖面、效果图等设计图纸可以选。")
    if allow_figures:
        rule = ("与主题直接相关的官方图表、评测对比表、折线图、产品界面截图可以选（例如这款产品官方发布的跑分对比），"
                "图里有文字也可以；与主题相关、清晰的照片也可以选。")
    else:
        rule = ("只选与主题相关、清晰的照片。还要排除：画面里有大字标题、大段文字或字幕条的图；数据图表、信息图、海报、网页截图。")
    return f"为 PPT 挑配图。{rule}{common}最多 {count} 张，每张写一句不超过 20 字的中文说明。都不合适就返回空数组。"


def choose(topic: str, cands: list[dict], count: int, allow_figures: bool = False) -> list[dict]:
    if not cands:
        return []
    cands = cands[:MAX_CANDIDATES]
    content = [{"type": "input_text", "text": f"主题：{topic}。下面是 {len(cands)} 张候选图，编号 0..{len(cands) - 1}。"}]
    for i, c in enumerate(cands):
        content += [{"type": "input_text", "text": f"图 {i}，来自文章《{c['page_title']}》（{c.get('site_name', '')}）"},
                    {"type": "input_image", "image_url": _thumb(c["data"])}]
    out = structured(pick_rules(count, allow_figures), content, "picks", PICK_SCHEMA, effort="low")
    picks, used = [], set()
    for p in out["picks"]:
        if 0 <= p["index"] < len(cands) and p["index"] not in used:
            used.add(p["index"])
            picks.append({**cands[p["index"]], "caption": p["caption"]})
    return picks[:count]


def find_news_images(db: Session, topic: str, count: int = 6, cancelled=lambda: False, allow_figures: bool = False,
                     progress=lambda label: None, stats: dict | None = None) -> list[dict]:
    """Saved pictures; stats (optional) gets queries, pages, candidates, picked and seconds per step."""
    stats = stats if stats is not None else {}
    count = max(1, min(10, count))
    t0 = time.time()
    cands = collect(topic, cancelled, count, progress=progress, stats=stats)
    stats["collect_seconds"] = round(time.time() - t0, 1)
    if cands and not cancelled():
        progress("正在挑图")
    t1 = time.time()
    picks = choose(topic, cands, count, allow_figures) if not cancelled() else []
    stats.update(picked=len(picks), choose_seconds=round(time.time() - t1, 1), seconds=round(time.time() - t0, 1))
    out = []
    for p in picks:
        src = {"page_url": p["page_url"], "page_title": p["page_title"], "site_name": p["site_name"]}
        a = save_asset(db, p["data"], "news_image", source=src, prompt=p["caption"])
        out.append({"asset_id": a.id, "caption": p["caption"], "width": a.width, "height": a.height,
                    "site_name": p["site_name"], "page_title": p["page_title"], "url": asset_url(a)})
    return out
