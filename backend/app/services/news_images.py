"""Find usable pictures in news pages about a topic (task doc 9.4, validated in Phase 0 / V5)."""
import base64
import hashlib
import io
import re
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
    return _host_in(url, NEWS_DOMAINS)


def is_doc_site(url: str) -> bool:
    return _host_in(url, DOC_DOMAINS)


def page_rank(url: str) -> int:
    """0 = news site, 1 = other, 2 = document library."""
    return 0 if is_news(url) else 2 if is_doc_site(url) else 1


def search_pages(queries: list[str], seen: set[str]) -> list[dict]:
    """Search each query, dedupe; news sites first, document libraries last (search order kept within each group)."""
    out = []
    for q in queries:
        for r in deepseek.search(q, count=10):
            if r["url"] not in seen:
                seen.add(r["url"])
                out.append(r)
    return sorted(out, key=lambda r: page_rank(r["url"]))


def broader_queries(topic: str) -> list[str]:
    try:
        return structured("把这个配图搜索主题改写成 3 个更宽泛、更容易搜到新闻照片的中文搜索词（去掉修饰语，保留核心对象；可以换成上位概念或相关的著名事件/地点）。",
                          f"主题：{topic}", "queries", BROADEN_SCHEMA)["queries"][:3]
    except Exception:  # noqa: BLE001
        words = [w for w in re.split(r"[\s，,、]+", topic) if w]
        return words[:2] or [topic[:4]]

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


def collect(topic: str, cancelled=lambda: False, want: int = 6) -> list[dict]:
    """Candidates from news pages first; if fewer than want*1.5, search again with broader keywords."""
    seen: set[str] = set()
    cands: list[dict] = []
    hashes: set[str] = set()
    _collect_from(search_pages([f"{topic} 新闻", topic, f"{topic} 新闻 图片"], seen), cands, hashes, cancelled)
    if len(cands) < min(MAX_CANDIDATES, int(want * 1.5)) and not cancelled():
        _collect_from(search_pages([f"{q} 新闻" for q in broader_queries(topic)], seen), cands, hashes, cancelled)
    return cands


def _collect_from(results: list[dict], cands: list[dict], hashes: set[str], cancelled) -> None:
    with httpx.Client(headers={"User-Agent": UA}, timeout=httpx.Timeout(10, connect=5), follow_redirects=True, trust_env=False) as web:
        for res in results[:MAX_PAGES]:
            if cancelled() or len(cands) >= MAX_CANDIDATES:
                break
            try:
                page = web.get(res["url"])
                if page.status_code != 200:
                    continue
            except httpx.HTTPError:
                continue
            got = 0
            for iu in extract_image_urls(page.text, str(page.url))[:15]:
                try:
                    ir = web.get(iu, headers={"Referer": str(page.url)})
                except httpx.HTTPError:
                    continue
                if ir.status_code != 200 or usable(ir.content) is None:
                    continue
                h = hashlib.sha1(ir.content).hexdigest()
                if h in hashes:
                    continue
                hashes.add(h)
                cands.append({"data": ir.content, "page_url": res["url"], "page_title": res.get("title", ""),
                              "site_name": res.get("site_name") or urlparse(res["url"]).netloc})
                got += 1
                if got >= PER_PAGE or len(cands) >= MAX_CANDIDATES:
                    break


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
                     f"带明显水印、台标或网站 logo 的图；PPT 页面、文档或网页的截图；图表、信息图、海报、广告、二维码、人物头像。"
                     f"最多 {count} 张，每张写一句不超过 20 字的中文说明。都不合适就返回空数组。", content, "picks", PICK_SCHEMA)
    picks, used = [], set()
    for p in out["picks"]:
        if 0 <= p["index"] < len(cands) and p["index"] not in used:
            used.add(p["index"])
            picks.append({**cands[p["index"]], "caption": p["caption"]})
    return picks[:count]


def find_news_images(db: Session, topic: str, count: int = 6, cancelled=lambda: False) -> list[dict]:
    count = max(1, min(10, count))
    picks = choose(topic, collect(topic, cancelled, count), count)
    out = []
    for p in picks:
        src = {"page_url": p["page_url"], "page_title": p["page_title"], "site_name": p["site_name"]}
        a = save_asset(db, p["data"], "news_image", source=src, prompt=p["caption"])
        out.append({"asset_id": a.id, "caption": p["caption"], "width": a.width, "height": a.height,
                    "site_name": p["site_name"], "page_title": p["page_title"], "url": asset_url(a)})
    return out
