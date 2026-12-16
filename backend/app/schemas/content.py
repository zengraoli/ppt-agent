"""SlideContent: what the agent writes for a page. Limits from task doc v0.2 section 6.2 / 6.3."""
import math

LAYOUTS = ["cover", "toc", "section", "bullets", "cards", "image_text", "big_image", "statement", "end",
           "flow", "timeline", "table", "compare", "phases", "icon_cards", "stats"]
# "content layouts": the rules about variety and minimum text only apply to these (task doc v0.2 6.1)
CONTENT_LAYOUTS = ["bullets", "cards", "image_text", "flow", "timeline", "table", "compare", "phases", "icon_cards", "stats"]
LAYOUT_NAMES_ZH = {"cover": "封面", "toc": "目录", "section": "章节页", "bullets": "要点", "cards": "卡片", "image_text": "图文",
                   "big_image": "大图", "statement": "结论", "end": "结束页", "flow": "流程", "timeline": "时间线", "table": "表格",
                   "compare": "左右对比", "phases": "分阶段", "icon_cards": "图标卡片", "stats": "数字指标"}

# character limits (reference values). Up to 20 % over is tolerated and left to the layout engine (overflow check);
# more than that is a hard error.
SOFT = 1.2
LIMITS = {"title": 28, "subtitle": 40, "statement": 40, "lead": 60, "takeaway": 60, "source": 80, "caption": 60}
POINT_LIMIT = {"bullets": 70, "image_text": 60, "toc": 30}
MAX_POINTS = {"bullets": 6, "image_text": 5, "toc": 8}
STEP_RULES = {  # layout -> (min, max, {field: limit}, max points per step, point limit)
    "flow": (3, 5, {"title": 10, "text": 40, "label": 8}, 0, 0),
    "timeline": (3, 5, {"label": 8, "title": 12, "text": 56}, 0, 0),
    "phases": (2, 4, {"label": 12, "title": 14, "text": 60}, 4, 30),
}
ITEM_RULES = {"cards": (2, 4, 14, 80), "icon_cards": (2, 4, 14, 80)}
MIN_TEXT = 90  # content layouts: fewer characters than this (title excluded) -> "too little"

_STR = {"type": "string"}
SLIDE_CONTENT_SCHEMA = {
    "type": "object",
    "properties": {
        "layout": {"type": "string", "enum": LAYOUTS},
        "title": {"type": "string", "description": "结论式标题，≤ 28 字"},
        "subtitle": {"type": "string", "description": "≤ 40 字（封面、章节页、结束页）"},
        "lead": {"type": "string", "description": "导语：标题下面的一句话，≤ 60 字，按需要"},
        "takeaway": {"type": "string", "description": "结论条：这一页最想让人记住的一句话，≤ 60 字，按需要"},
        "source": {"type": "string", "description": "来源说明，例如“来源：NIST IR 8547”，≤ 80 字；只写大纲 sources 或用户资料里有的"},
        "points": {"type": "array", "items": _STR, "description": "bullets ≤ 6 条、每条 ≤ 70 字；image_text ≤ 5 条、每条 ≤ 60 字；toc ≤ 8 条"},
        "items": {"type": "array", "items": {"type": "object", "properties": {"title": _STR, "text": _STR, "icon": _STR}, "required": ["title", "text"]},
                  "description": "cards / icon_cards 用，2–4 个；title ≤ 14 字，text ≤ 80 字；icon_cards 每个配 icon（图标名）。toc 也可以用它给章节加一句说明"},
        "steps": {"type": "array", "items": {"type": "object", "properties": {
            "label": _STR, "title": _STR, "text": _STR, "points": {"type": "array", "items": _STR}, "icon": _STR}, "required": ["title"]},
            "description": "flow（3–5 步，title ≤ 10、text ≤ 40，可配 icon）、timeline（3–5 个，label ≤ 8 如年份、title ≤ 12、text ≤ 56）、"
                           "phases（2–4 栏，label ≤ 12、title ≤ 14、points 每栏 ≤ 4 条、每条 ≤ 30）"},
        "columns": {"type": "array", "items": {"type": "object", "properties": {
            "title": _STR, "items": {"type": "array", "items": {"type": "object", "properties": {"title": _STR, "text": _STR}, "required": ["title"]}}},
            "required": ["title", "items"]}, "description": "compare 用，固定 2 栏，每栏 2–4 条；栏标题 ≤ 16，条目 title ≤ 14、text ≤ 44"},
        "table": {"type": "object", "properties": {"columns": {"type": "array", "items": _STR},
                                                   "rows": {"type": "array", "items": {"type": "array", "items": _STR}}},
                  "required": ["columns", "rows"], "description": "table 用：2–4 列、2–5 行（rows 不含表头）；表头 ≤ 8 字，首列 ≤ 10 字，其他单元格 ≤ 30 字"},
        "stats": {"type": "array", "items": {"type": "object", "properties": {"value": _STR, "label": _STR, "text": _STR}, "required": ["value", "label"]},
                  "description": "stats 用，2–4 个；value ≤ 8 字（如“2048 位”“87%”），label ≤ 14，text ≤ 36"},
        "statement": {"type": "string", "description": "≤ 40 字"},
        "image": {"type": "object", "properties": {"asset_id": _STR}, "required": ["asset_id"]},
        "image_side": {"type": "string", "enum": ["left", "right"]},
        "caption": {"type": "string"},
        "notes": {"type": "string", "description": "演讲备注，80–200 字"},
        "design": {"type": "string", "description": "只在 HTML 自由设计时用：给版面设计的一句排版提示，≤ 80 字，可以不写"},
    },
    "required": ["layout", "notes"],
}


class TooLong(str):
    """A short field (title, caption, header, item title ...) over its limit: write_slides saves the page anyway and lists
    it for the agent to fix with update_slide (v0.3.1 round 8). Still a str, so callers that join messages keep working."""


SHORT_TOP = ("title", "subtitle", "caption", "source")  # top-level fields that count as short
SHORT_LIMIT = 16  # nested fields with a limit up to this are short (titles, labels, headers, first column, values)


def _len(errs: list, what: str, v: str | None, limit: int, short: bool | None = None) -> None:
    if v and len(v) > math.floor(limit * SOFT):
        msg = f"{what}有 {len(v)} 字，超过上限 {limit} 字太多"
        errs.append(TooLong(msg) if (short if short is not None else limit <= SHORT_LIMIT) else msg)


def split_problems(errs: list[str]) -> tuple[list[str], list[str]]:
    """(hard problems that reject the page, short fields that are only too long)."""
    return [e for e in errs if not isinstance(e, TooLong)], [e for e in errs if isinstance(e, TooLong)]


def _count(errs: list, what: str, n: int, lo: int, hi: int) -> None:
    if not lo <= n <= hi:
        errs.append(f"{what}需要 {lo}–{hi} 个，现在 {n} 个")


def validate(c: dict, images: set[str] | None = None) -> list[str]:
    """Hard problems (Chinese, for the model): the page is rejected. Empty list = ok.
    Text up to 20 % over the reference limits is not an error here; the layout's overflow check decides."""
    errs: list[str] = []
    lay = c.get("layout")
    if lay not in LAYOUTS:
        return [f"layout 必须是 {LAYOUTS} 之一"]
    for key, limit in LIMITS.items():
        _len(errs, key, c.get(key), limit, short=key in SHORT_TOP)
    pts = c.get("points") or []
    if lay in MAX_POINTS and len(pts) > MAX_POINTS[lay]:
        errs.append(f"{lay} 最多 {MAX_POINTS[lay]} 条 points，现在 {len(pts)} 条")
    for i, p in enumerate(pts, 1):
        _len(errs, f"第 {i} 条 point ", p, POINT_LIMIT.get(lay, 70))
    if lay in ("bullets", "image_text") and not pts:
        errs.append(f"{lay} 至少要 1 条 points")
    if lay in ITEM_RULES:
        lo, hi, tl, xl = ITEM_RULES[lay]
        items = c.get("items") or []
        _count(errs, f"{lay} 的 items ", len(items), lo, hi)
        for i, it in enumerate(items, 1):
            _len(errs, f"第 {i} 个 item 的 title ", it.get("title"), tl)
            _len(errs, f"第 {i} 个 item 的 text ", it.get("text"), xl)
    if lay in STEP_RULES:
        lo, hi, fields, max_pts, pl = STEP_RULES[lay]
        steps = c.get("steps") or []
        _count(errs, f"{lay} 的 steps ", len(steps), lo, hi)
        for i, st in enumerate(steps, 1):
            if not st.get("title"):
                errs.append(f"第 {i} 个 step 缺 title")
            for f, limit in fields.items():
                _len(errs, f"第 {i} 个 step 的 {f} ", st.get(f), limit)
            sp = st.get("points") or []
            if max_pts and len(sp) > max_pts:
                errs.append(f"第 {i} 栏最多 {max_pts} 条 points，现在 {len(sp)} 条")
            for j, p in enumerate(sp, 1):
                _len(errs, f"第 {i} 个 step 的第 {j} 条 point ", p, pl or 40)
    if lay == "compare":
        cols = c.get("columns") or []
        if len(cols) != 2:
            errs.append(f"compare 需要正好 2 栏 columns，现在 {len(cols)} 栏")
        for i, col in enumerate(cols, 1):
            _len(errs, f"第 {i} 栏标题", col.get("title"), 16)
            items = col.get("items") or []
            _count(errs, f"第 {i} 栏的条目", len(items), 2, 4)
            for j, it in enumerate(items, 1):
                _len(errs, f"第 {i} 栏第 {j} 条的 title ", it.get("title"), 14)
                _len(errs, f"第 {i} 栏第 {j} 条的 text ", it.get("text"), 44)
    if lay == "table":
        t = c.get("table") or {}
        cols, rows = t.get("columns") or [], t.get("rows") or []
        if not cols:
            errs.append("table 需要 table.columns 和 table.rows")
        else:
            _count(errs, "表格的列", len(cols), 2, 4)
            _count(errs, "表格的行（不含表头）", len(rows), 2, 5)
            for j, h in enumerate(cols, 1):
                _len(errs, f"第 {j} 列表头", h, 8)
            for i, r in enumerate(rows, 1):
                if len(r) != len(cols):
                    errs.append(f"表格第 {i} 行有 {len(r)} 格，和表头的 {len(cols)} 列不一致")
                for j, cell in enumerate(r):
                    _len(errs, f"表格第 {i} 行第 {j + 1} 格", cell, 10 if j == 0 else 30)
    if lay == "stats":
        stats = c.get("stats") or []
        _count(errs, "stats ", len(stats), 2, 4)
        for i, s in enumerate(stats, 1):
            _len(errs, f"第 {i} 个数字的 value ", s.get("value"), 8)
            _len(errs, f"第 {i} 个数字的 label ", s.get("label"), 14)
            _len(errs, f"第 {i} 个数字的 text ", s.get("text"), 36)
    if lay in ("image_text", "big_image"):
        aid = (c.get("image") or {}).get("asset_id")
        if not aid:
            errs.append(f"{lay} 需要 image.asset_id；没有图片就换成别的版式")
        elif images is not None and aid not in images:
            errs.append(f"image.asset_id={aid} 不存在")
    if lay == "statement" and not (c.get("statement") or c.get("title")):
        errs.append("statement 需要 statement 字段")
    if not c.get("notes"):
        errs.append("缺少 notes（演讲备注）")
    return errs


def body_text(c: dict) -> list[str]:
    """All visible text of a page except the title (and notes)."""
    out = [c.get(k) or "" for k in ("subtitle", "lead", "takeaway", "source", "statement", "caption")]
    out += c.get("points") or []
    for it in c.get("items") or []:
        out += [it.get("title", ""), it.get("text", "")]
    for st in c.get("steps") or []:
        out += [st.get("label", ""), st.get("title", ""), st.get("text", ""), *(st.get("points") or [])]
    for col in c.get("columns") or []:
        out.append(col.get("title", ""))
        for it in col.get("items") or []:
            out += [it.get("title", ""), it.get("text", "")]
    t = c.get("table") or {}
    out += t.get("columns") or []
    for r in t.get("rows") or []:
        out += r
    for s in c.get("stats") or []:
        out += [s.get("value", ""), s.get("label", ""), s.get("text", "")]
    return [x for x in out if x]


def text_chars(c: dict) -> int:
    """Characters of visible text without whitespace, title excluded."""
    return sum(len("".join(x.split())) for x in body_text(c))


def too_little(c: dict) -> int | None:
    """Character count when a content-layout page has less than MIN_TEXT characters besides the title, else None."""
    if c.get("layout") not in CONTENT_LAYOUTS:
        return None
    n = text_chars(c)
    return n if n < MIN_TEXT else None
