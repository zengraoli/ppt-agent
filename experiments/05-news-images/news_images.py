"""V5: find usable images from news pages for a topic (task doc 9.4).

usage: python news_images.py OUT_DIR "topic1" "topic2" ...
"""
import base64
import hashlib
import io
import json
import re
import sys
import time
from collections import Counter
from pathlib import Path
from urllib.parse import urljoin, urlparse

import httpx
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from common import deepseek_client, openai_client  # noqa: E402
import os  # noqa: E402

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) "
      "Chrome/131.0 Safari/537.36")
BAD_NAME = re.compile(r"logo|icon|qrcode|qr_code|avatar|sprite|banner_ad|placeholder|loading", re.I)
IMG_RE = re.compile(r"<img\b[^>]*>", re.I)
ATTR_RE = re.compile(r'\b(data-src|data-original|data-lazy-src|src)\s*=\s*["\']([^"\']+)["\']', re.I)
OG_RE = re.compile(r'<meta[^>]+(?:property|name)=["\'](?:og:image|twitter:image)["\'][^>]*>', re.I)
CONTENT_RE = re.compile(r'content=["\']([^"\']+)["\']', re.I)


def extract_image_urls(html: str, base: str) -> list[str]:
    urls = []
    for tag in OG_RE.findall(html):
        m = CONTENT_RE.search(tag)
        if m:
            urls.append(m.group(1))
    for tag in IMG_RE.findall(html):
        attrs = dict((k.lower(), v) for k, v in ATTR_RE.findall(tag))
        src = attrs.get("data-src") or attrs.get("data-original") or attrs.get("data-lazy-src") or attrs.get("src")
        if src and not src.startswith("data:"):
            urls.append(src)
    out, seen = [], set()
    for u in urls:
        u = urljoin(base, u.strip())
        path = urlparse(u).path.lower()
        if u in seen or path.endswith((".gif", ".svg")) or BAD_NAME.search(path):
            continue
        seen.add(u)
        out.append(u)
    return out


def ok_image(data: bytes) -> Image.Image | None:
    if len(data) < 30_000:
        return None
    try:
        im = Image.open(io.BytesIO(data))
        im.load()
    except Exception:
        return None
    w, h = im.size
    if w < 600 or h < 350 or not (0.5 <= w / h <= 3):
        return None
    return im


def collect(topic: str, stats: Counter, max_pages: int = 16) -> list[dict]:
    ds = deepseek_client()
    results, seen_urls = [], set()
    for q in (topic, f"{topic} 新闻 图片"):
        for res in ds.post("/v1/tools/search", json={"query": q[:128], "count": 10}).json().get("results", []):
            if res["url"] not in seen_urls:
                seen_urls.add(res["url"])
                results.append(res)
    cands, hashes = [], set()
    with httpx.Client(headers={"User-Agent": UA}, timeout=httpx.Timeout(10, connect=5), follow_redirects=True, trust_env=False) as web:
        for res in results[:max_pages]:
            url = res["url"]
            try:
                r = web.get(url)
                if r.status_code != 200:
                    stats[f"page_http_{r.status_code}"] += 1
                    continue
            except httpx.HTTPError as e:
                stats[f"page_{type(e).__name__}"] += 1
                continue
            img_urls = extract_image_urls(r.text, str(r.url))[:15]
            if not img_urls:
                stats["page_no_img_tag"] += 1
                continue
            got = 0
            for iu in img_urls:
                try:
                    ir = web.get(iu, headers={"Referer": str(r.url)})
                except httpx.HTTPError:
                    stats["img_fetch_error"] += 1
                    continue
                if ir.status_code != 200:
                    stats["img_http_error"] += 1
                    continue
                im = ok_image(ir.content)
                if im is None:
                    stats["img_filtered"] += 1
                    continue
                hsh = hashlib.sha1(ir.content).hexdigest()
                if hsh in hashes:
                    continue
                hashes.add(hsh)
                cands.append({"url": iu, "data": ir.content, "w": im.size[0], "h": im.size[1],
                              "page_url": url, "page_title": res.get("title", ""), "site_name": res.get("site_name", "")})
                got += 1
                if got >= 3:
                    break
            if got == 0:
                stats["page_no_usable_img"] += 1
            else:
                stats["page_ok"] += 1
            if len(cands) >= 12:
                break
    return cands


def thumb_url(data: bytes) -> str:
    im = Image.open(io.BytesIO(data)).convert("RGB")
    im.thumbnail((512, 512))
    buf = io.BytesIO()
    im.save(buf, "JPEG", quality=80)
    return "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode()


SCHEMA = {"type": "object", "additionalProperties": False, "required": ["picks"],
          "properties": {"picks": {"type": "array", "items": {
              "type": "object", "additionalProperties": False, "required": ["index", "caption"],
              "properties": {"index": {"type": "integer"}, "caption": {"type": "string"}}}}}}


def choose(topic: str, cands: list[dict], count: int = 6) -> list[dict]:
    if not cands:
        return []
    content = [{"type": "input_text", "text": f"主题：{topic}。下面是 {len(cands)} 张候选图，按顺序编号 0..{len(cands)-1}。"}]
    for i, c in enumerate(cands):
        content.append({"type": "input_text", "text": f"图 {i}，来自文章《{c['page_title']}》"})
        content.append({"type": "input_image", "image_url": thumb_url(c["data"])})
    r = openai_client().responses.create(
        model=os.environ["OPENAI_TEXT_MODEL"], store=False, reasoning={"effort": "low"},
        instructions=(f"为 PPT 挑配图。选出与主题相关、清晰、没有明显水印或大段文字、不是广告和二维码的图，最多 {count} 张，"
                      "每张写一句不超过 20 字的中文说明。都不合适就返回空数组。"),
        input=[{"role": "user", "content": content}],
        text={"format": {"type": "json_schema", "name": "picks", "schema": SCHEMA, "strict": True}})
    picks = json.loads(r.output_text)["picks"]
    return [{**cands[p["index"]], "caption": p["caption"]} for p in picks if 0 <= p["index"] < len(cands)]


if __name__ == "__main__":
    out = Path(sys.argv[1])
    out.mkdir(parents=True, exist_ok=True)
    summary, total_stats = [], Counter()
    for topic in sys.argv[2:]:
        stats = Counter()
        t = time.time()
        cands = collect(topic, stats)
        picks = choose(topic, cands)
        d = out / hashlib.md5(topic.encode()).hexdigest()[:8]
        d.mkdir(exist_ok=True)
        for i, p in enumerate(picks):
            (d / f"{i}.img").write_bytes(p["data"])
        row = {"topic": topic, "candidates": len(cands), "picked": len(picks), "seconds": round(time.time() - t, 1),
               "stats": dict(stats), "picks": [{k: p[k] for k in ("caption", "site_name", "page_url", "w", "h")} for p in picks]}
        summary.append(row)
        total_stats.update(stats)
        print(json.dumps({k: row[k] for k in ("topic", "candidates", "picked", "seconds", "stats")}, ensure_ascii=False), flush=True)
    ok = sum(1 for r in summary if r["picked"] >= 3)
    print(f"topics with >=3 usable images: {ok}/{len(summary)}")
    print("failure reasons:", dict(total_stats))
    (out / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
