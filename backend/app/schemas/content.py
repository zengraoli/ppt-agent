"""SlideContent: what the agent writes for a page. Length limits from task doc section 4."""
LAYOUTS = ["cover", "toc", "section", "bullets", "cards", "image_text", "big_image", "statement", "end"]

LIMITS = {"title": 24, "subtitle": 40, "point": 50, "item_title": 12, "item_text": 60, "statement": 40}
MAX_POINTS = {"bullets": 6, "image_text": 4, "toc": 8}

SLIDE_CONTENT_SCHEMA = {
    "type": "object",
    "properties": {
        "layout": {"type": "string", "enum": LAYOUTS},
        "title": {"type": "string", "description": "≤ 24 字"},
        "subtitle": {"type": "string", "description": "≤ 40 字"},
        "points": {"type": "array", "items": {"type": "string"}, "description": "每条 ≤ 50 字；bullets ≤ 6 条，image_text ≤ 4 条，toc ≤ 8 条"},
        "items": {"type": "array", "items": {"type": "object", "properties": {"title": {"type": "string"}, "text": {"type": "string"}},
                                             "required": ["title", "text"]}, "description": "cards 用，2–4 个；标题 ≤ 12 字，正文 ≤ 60 字"},
        "statement": {"type": "string", "description": "≤ 40 字"},
        "image": {"type": "object", "properties": {"asset_id": {"type": "string"}}, "required": ["asset_id"]},
        "image_side": {"type": "string", "enum": ["left", "right"]},
        "caption": {"type": "string"},
        "notes": {"type": "string", "description": "演讲备注，80–200 字"},
    },
    "required": ["layout", "notes"],
}


def validate(c: dict, images: set[str] | None = None) -> list[str]:
    """Returns problems (Chinese, for the model). Empty list = ok."""
    errs = []
    lay = c.get("layout")
    if lay not in LAYOUTS:
        return [f"layout 必须是 {LAYOUTS} 之一"]
    for key in ("title", "subtitle", "statement"):
        v = c.get(key)
        if v and len(v) > LIMITS[key]:
            errs.append(f"{key} 有 {len(v)} 字，超过上限 {LIMITS[key]} 字")
    pts = c.get("points") or []
    if lay in MAX_POINTS and len(pts) > MAX_POINTS[lay]:
        errs.append(f"{lay} 最多 {MAX_POINTS[lay]} 条 points，现在 {len(pts)} 条")
    for i, p in enumerate(pts, 1):
        if len(p) > LIMITS["point"]:
            errs.append(f"第 {i} 条 point 有 {len(p)} 字，超过 {LIMITS['point']} 字")
    if lay == "cards":
        items = c.get("items") or []
        if not 2 <= len(items) <= 4:
            errs.append(f"cards 需要 2–4 个 items，现在 {len(items)} 个")
        for i, it in enumerate(items, 1):
            if len(it.get("title", "")) > LIMITS["item_title"]:
                errs.append(f"第 {i} 个卡片标题超过 {LIMITS['item_title']} 字")
            if len(it.get("text", "")) > LIMITS["item_text"]:
                errs.append(f"第 {i} 个卡片正文超过 {LIMITS['item_text']} 字")
    if lay in ("bullets", "image_text") and not pts:
        errs.append(f"{lay} 至少要 1 条 points")
    if lay in ("image_text", "big_image"):
        aid = (c.get("image") or {}).get("asset_id")
        if not aid:
            errs.append(f"{lay} 需要 image.asset_id；没有图片就换成 bullets / cards")
        elif images is not None and aid not in images:
            errs.append(f"image.asset_id={aid} 不存在")
    if lay == "statement" and not (c.get("statement") or c.get("title")):
        errs.append("statement 需要 statement 字段")
    if not c.get("notes"):
        errs.append("缺少 notes（演讲备注）")
    return errs
