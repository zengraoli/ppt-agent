"""Find usable pictures in news pages about a topic (task doc 9.4, validated in Phase 0 / V5)."""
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

from . import deepseek
from .assets import asset_url, save_asset
from .openai_client import structured

UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36"
BAD_NAME = re.compile(r"logo|icon|qrcode|qr_code|avatar|sprite|banner_ad|placeholder|loading", re.I)
IMG_RE = re.compile(r"<img\b[^>]*>", re.I)
ATTR_RE = re.compile(r'\b(data-src|data-original|data-lazy-src|src)\s*=\s*["\']([^"\']+)["\']', re.I)
OG_RE = re.compile(r'<meta[^>]+(?:property|name)=["\'](?:og:image|twitter:image)["\'][^>]*>', re.I)
CONTENT_RE = re.compile(r'content=["\']([^"\']+)["\']', re.I)
MAX_PAGES, MAX_CANDIDATES, PER_PAGE = 24, 20, 3
TIME_BUDGET = 60       # seconds for one find_news_images call (search + downloads); what's found by then is used
WORKERS = 8            # pages downloaded in parallel
PAGE_TIMEOUT = httpx.Timeout(5, connect=3)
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


def search_pages(queries: list[str], seen: set[str], foreign: bool = False) -> list[dict]:
    """Search each query, dedupe; foreign sites dropped unless asked for (slow or blocked over a direct connection);
    news / design sites first, document libraries last (search order kept within each group)."""
    out = []
    for q in queries:
        for r in deepseek.search(q, count=10):
            if r["url"] not in seen and (foreign or is_domestic(r["url"])):
                seen.add(r["url"])
                out.append(r)
    return sorted(out, key=lambda r: page_rank(r["url"]))


QUERY_SCHEMA = {"type": "object", "additionalProperties": False, "required": ["queries", "broader"],
                "properties": {"queries": {"type": "array", "items": {"type": "string"}},
                               "broader": {"type": "array", "items": {"type": "string"}}}}


def plan_queries(topic: str) -> tuple[list[str], list[str]]:
    """Short Chinese search words for the topic (the agent's topic can be a long English sentence)."""
    try:
        d = structured("给 PPT 配图找网页图片，把主题改写成中文搜索词。queries：2–3 个简短的中文搜索词（每个不超过 12 个字，"
                       "外国地名、人名、项目名用常见中文译名，可保留一个英文专名）；broader：3 个更宽泛的中文词（上位概念或相关的著名事件 / 地点）。"
                       "不要堆砌网站名和图纸类型。", f"主题：{topic}", "queries", QUERY_SCHEMA)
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


def collect(topic: str, cancelled=lambda: False, want: int = 6, foreign: bool = False, budget: float = TIME_BUDGET) -> list[dict]:
    """Candidates from news / design pages; if fewer than want*1.5, search again with broader words. Stops at the time
    budget and uses what it has."""
    deadline = time.time() + budget
    seen: set[str] = set()
    cands: list[dict] = []
    hashes: set[str] = set()
    queries, broader = plan_queries(topic)
    _collect_from(search_pages(queries, seen, foreign), cands, hashes, lambda: cancelled() or time.time() > deadline)
    if len(cands) < min(MAX_CANDIDATES, int(want * 1.5)) and not cancelled() and time.time() < deadline - 10:
        _collect_from(search_pages(broader, seen, foreign), cands, hashes, lambda: cancelled() or time.time() > deadline)
    return cands


def _page_images(web: httpx.Client, res: dict, hashes: set[str], lock: threading.Lock, stop) -> list[dict]:
    out = []
    try:
        page = web.get(res["url"])
        if page.status_code != 200:
            return out
    except httpx.HTTPError:
        return out
    for iu in extract_image_urls(page.text, str(page.url))[:15]:
        if stop():
            break
        try:
            ir = web.get(iu, headers={"Referer": str(page.url)})
        except httpx.HTTPError:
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
    with httpx.Client(headers={"User-Agent": UA}, timeout=PAGE_TIMEOUT, follow_redirects=True, trust_env=False) as web, \
            ThreadPoolExecutor(WORKERS) as pool:
        futs = {pool.submit(_page_images, web, r, hashes, lock, stop): i for i, r in enumerate(pages)}
        for fut in as_completed(futs):
            try:
                found[futs[fut]] = fut.result()
            except Exception:  # noqa: BLE001
                found[futs[fut]] = []
            if stop():
                for f in futs:
                    f.cancel()
                break
    for i in sorted(found):
        for c in found[i]:
            if len(cands) < MAX_CANDIDATES:
                cands.append(c)


def _thumb(data: bytes) -> str:
    im = Image.open(io.BytesIO(data)).convert("RGB")
    im.thumbnail((512, 512))
    buf = io.BytesIO()
    im.save(buf, "JPEG", quality=80)
    return "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode()


def choose(topic: str, cands: list[dict], count: int) -> list[dict]:
    if not cands:
        return []
    content = [{"type": "input_text", "text": f"主题：{topic}。下面是 {len(cands)} 张候选图，编号 0..{len(cands) - 1}。"}]
    for i, c in enumerate(cands):
        content += [{"type": "input_text", "text": f"图 {i}，来自文章《{c['page_title']}》"},
                    {"type": "input_image", "image_url": _thumb(c["data"])}]
    out = structured(f"为 PPT 挑配图。只选与主题相关、清晰的照片。必须排除：画面里有大字标题、大段文字或字幕条的图；"
                     f"带明显水印、台标或网站 logo 的图；PPT 页面、文档或网页的截图；数据图表、信息图、海报、广告、二维码、人物头像。"
                     f"建筑、景观、产品这类设计主题，总平面、剖面、效果图等设计图纸可以选。"
                     f"最多 {count} 张，每张写一句不超过 20 字的中文说明。都不合适就返回空数组。", content, "picks", PICK_SCHEMA)
    picks, used = [], set()
    for p in out["picks"]:
        if 0 <= p["index"] < len(cands) and p["index"] not in used:
            used.add(p["index"])
            picks.append({**cands[p["index"]], "caption": p["caption"]})
    return picks[:count]


def find_news_images(db: Session, topic: str, count: int = 6, cancelled=lambda: False, foreign: bool = False) -> list[dict]:
    count = max(1, min(10, count))
    picks = choose(topic, collect(topic, cancelled, count, foreign), count)
    out = []
    for p in picks:
        src = {"page_url": p["page_url"], "page_title": p["page_title"], "site_name": p["site_name"]}
        a = save_asset(db, p["data"], "news_image", source=src, prompt=p["caption"])
        out.append({"asset_id": a.id, "caption": p["caption"], "width": a.width, "height": a.height,
                    "site_name": p["site_name"], "page_title": p["page_title"], "url": asset_url(a)})
    return out
