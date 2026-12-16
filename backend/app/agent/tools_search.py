"""web_search / web_fetch / read_file tools."""
from urllib.parse import urlparse

from ..models import File
from ..errors import UserFacingError
from ..services import deepseek, webfetch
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
    """DeepSeek's fetch first; when it fails (or returns nothing) read the page ourselves: direct, then the proxy."""
    via, first = "deepseek", None
    try:
        page = deepseek.fetch(args["url"])
        if not (page.get("content") or "").strip():
            raise UserFacingError("搜索服务没有返回正文", "empty")
    except UserFacingError as e:
        first = e.message
        try:
            page = webfetch.fetch_page(args["url"])
        except UserFacingError as e2:
            raise UserFacingError(f"读取网页失败。搜索服务：{first}；自己读取：{e2.message}", e2.code, e2.retryable) from None
        via = page["via"]
    content = page.get("content") or ""
    out = {"title": page.get("title"), "url": args["url"], "content": content[:FETCH_LIMIT], "via": via}
    if len(content) > FETCH_LIMIT:
        out["note"] = f"正文共 {len(content)} 字，只返回前 {FETCH_LIMIT} 字"
    return out


def _file_label(a: dict, ctx: ToolContext) -> str:
    f = ctx.db.get(File, a.get("file_id", ""))
    return f"读取 {f.name}" if f else "读取文件"


@tool("read_file", "读取用户上传的文件。文档默认按字符分段读文字；图片返回图片本身让你直接看（截图里的公式、表格、文字都能读到）；"
      "PDF 用 as=pages 可以直接看页面（版式、配色、图表都在），pages 指定页码（如 \"1-3,7\"，不填就是整份）。"
      "按用途判断：资料类 PDF 可以整份看；只想了解模板风格时挑封面、目录、正文页几页即可。看过的页面只在本轮保留，之后需要再读。",
      obj({"file_id": {"type": "string"},
           "as": {"type": "string", "enum": ["text", "pages"], "description": "PDF：text=读文字（默认，便宜），pages=看页面"},
           "pages": {"type": "string", "description": "PDF 页码，如 1-3,7；不填为整份"},
           "offset": {"type": "integer", "description": "文字起始字符，默认 0"},
           "limit": {"type": "integer", "description": "读取字符数，默认 6000，最大 20000"}}, ["file_id"]),
      _file_label)
def read_file(ctx: ToolContext, args: dict):
    from pathlib import Path
    from ..services import file_parts as fp
    f = ctx.db.get(File, args["file_id"])
    if f is None or f.conversation_id != ctx.conv.id:
        return {"error": "没有这个文件"}
    if f.status != "ready":
        return {"error": f"文件状态：{f.status}"}
    if f.kind == "image":
        return {"name": f.name, "kind": "image", "summary": f.summary, "note": "图片附在这条结果里，直接看图",
                "_attach": [{"file_id": f.id, "kind": "image"}]}
    if fp.is_pdf(f) and args.get("as") == "pages":
        try:
            total = fp.pdf_page_count(Path(f.path))
            pages = fp.parse_pages(args.get("pages"), total)
            fp.check_pdf_pages(pages, fp.pdf_subset(Path(f.path), pages))
        except fp.PartError as e:
            return {"error": str(e)}
        return {"name": f.name, "kind": "pdf", "total_pages": total, "pages": pages, "note": "这些页附在这条结果里",
                "_attach": [{"file_id": f.id, "kind": "pdf", "pages": pages}]}
    if fp.is_pdf(f) and not f.text_path:
        return {"error": "这个 PDF 没有文字层，用 as=pages 直接看页面"}
    out = read_text(f, int(args.get("offset") or 0), min(20000, int(args.get("limit") or 6000)))
    if fp.is_pdf(f) and not out.get("error"):
        out["hint"] = "这是 PDF 的文字层；要看版式、配色或图表，用 as=pages"
    return out
