"""web_search / web_fetch / read_file tools."""
from urllib.parse import urlparse

from ..models import File
from ..services import deepseek
from ..services.files import read_text
from .tools import ToolContext, obj, tool

FETCH_LIMIT = 8000


@tool("web_search", "联网搜索（DeepSeek）。用于需要最新信息、事实、数据或案例的时候。返回标题、链接、摘要和日期。",
      obj({"query": {"type": "string", "description": "搜索词，1–128 字，可用 site:/lang:/after: 语法"},
           "count": {"type": "integer", "description": "结果数，默认 5"}}, ["query"]),
      lambda a, c: f"搜索：{a.get('query', '')}")
def web_search(ctx: ToolContext, args: dict):
    results = deepseek.search(args["query"], count=int(args.get("count") or 5))
    return [{"title": r.get("title"), "url": r.get("url"), "site_name": r.get("site_name"), "date": r.get("date"),
             "summary": (r.get("summary") or r.get("snippet") or "")[:800]} for r in results]


@tool("web_fetch", "读取一个网页的正文（Markdown）。正文过长时截断。",
      obj({"url": {"type": "string"}}, ["url"]),
      lambda a, c: f"读取网页：{urlparse(a.get('url', '')).netloc or a.get('url', '')}")
def web_fetch(ctx: ToolContext, args: dict):
    page = deepseek.fetch(args["url"])
    content = page.get("content") or ""
    out = {"title": page.get("title"), "url": args["url"], "content": content[:FETCH_LIMIT]}
    if len(content) > FETCH_LIMIT:
        out["note"] = f"正文共 {len(content)} 字，只返回前 {FETCH_LIMIT} 字"
    return out


def _file_label(a: dict, ctx: ToolContext) -> str:
    f = ctx.db.get(File, a.get("file_id", ""))
    return f"读取 {f.name}" if f else "读取文件"


@tool("read_file", "按字符分段读取用户上传并已解析的文档全文。",
      obj({"file_id": {"type": "string"}, "offset": {"type": "integer", "description": "起始字符，默认 0"},
           "limit": {"type": "integer", "description": "读取字符数，默认 6000，最大 20000"}}, ["file_id"]),
      _file_label)
def read_file(ctx: ToolContext, args: dict):
    f = ctx.db.get(File, args["file_id"])
    if f is None or f.conversation_id != ctx.conv.id:
        return {"error": "没有这个文件"}
    if f.status != "ready":
        return {"error": f"文件状态：{f.status}"}
    return read_text(f, int(args.get("offset") or 0), min(20000, int(args.get("limit") or 6000)))
