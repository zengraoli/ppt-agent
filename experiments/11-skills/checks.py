"""Countable checklist items per skill (acceptance tool, not product code; task doc 7.4).
    python experiments/11-skills/checks.py RUN_NAME [...]     (reads out/runs/NAME.json + NAME.deck.json)"""
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
RUNS = HERE / "out" / "runs"
sys.path.insert(0, str(HERE.parents[1] / "backend"))
from app.layout.color import luminance  # noqa: E402

FULL = {"cover", "toc", "section", "end"}
FRAME_ROLES = {"title", "page_number", "source", "decor", "title_box"}


def content_pages(deck):
    return [s for s in deck["slides"] if s["layout"] not in FULL]


def title_of(s):
    t = (s.get("content") or {}).get("title") or (s.get("content") or {}).get("statement") or ""
    return t.strip()


def body_text(s):
    out = []
    for e in s["elements"]:
        if e.get("type") != "text" or e.get("role") in FRAME_ROLES or e.get("locked"):
            continue
        for p in e["text"]["paragraphs"]:
            out.append(p.get("text") or "".join(r.get("text", "") for r in p.get("runs") or []))
    return "".join(out)


def n_chars(t):
    return len(re.sub(r"\s", "", t))


def n_items(c):
    for k in ("points", "items", "steps", "stats"):
        if c.get(k):
            return len(c[k])
    if c.get("table"):
        return len(c["table"].get("rows") or [])
    if c.get("columns"):
        return max(len(col.get("items") or []) for col in c["columns"])
    return 0


def has_source(s):
    return bool((s.get("content") or {}).get("source")) or any(e.get("role") == "source" for e in s["elements"])


def has_takeaway(s):
    return bool((s.get("content") or {}).get("takeaway")) or any(e.get("role") == "takeaway" for e in s["elements"])


def icons(s):
    return sum(1 for e in s["elements"] if e.get("type") == "image" and str((e.get("image") or {}).get("src", "")).startswith("/icons/"))


def fonts(deck):
    out = set()
    for s in deck["slides"]:
        for e in s["elements"]:
            if e.get("type") == "text":
                out.add(e["text"].get("font"))
                for p in e["text"]["paragraphs"]:
                    if p.get("font"):
                        out.add(p["font"])
    return {f for f in out if f}


def share(pages, pred):
    return sum(1 for s in pages if pred(s)) / max(1, len(pages))


def starts(pages, name):
    return [s for s in pages if title_of(s).startswith(name)]


def main_text_chars(c):
    """正文: everything visible except title, lead, takeaway, source and notes."""
    from app.schemas.content import body_text as bt
    skip = {c.get(k) for k in ("lead", "takeaway", "source") if c.get(k)}
    return sum(n_chars(x) for x in bt(c) if x not in skip)


def page_colors(deck):
    out = []
    for s in deck["slides"]:
        for e in s["elements"]:
            if e.get("type") == "shape":
                out += [e["shape"].get(k) for k in ("fill", "stroke")]
            elif e.get("type") == "line":
                out.append((e.get("line") or {}).get("color"))
            elif e.get("type") == "text":
                t = e["text"]
                out.append(t.get("color"))
                for p in t["paragraphs"]:
                    out.append(p.get("color"))
                    out += [r.get("color") for r in p.get("runs") or []]
    return [c for c in out if isinstance(c, str) and re.fullmatch(r"#[0-9A-Fa-f]{6}", c)]


def hue_bins(colors):
    import colorsys
    bins = set()
    for c in colors:
        r, g, b = (int(c[i:i + 2], 16) / 255 for i in (1, 3, 5))
        h, sat, v = colorsys.rgb_to_hsv(r, g, b)
        if sat >= 0.35:
            bins.add(int(h * 12) % 12)
    return bins


def one_hue(bins):
    if len(bins) <= 1:
        return True
    if len(bins) == 2:
        a, b = sorted(bins)
        return b - a == 1 or (a == 0 and b == 11)
    return False


def neutral_white(c):
    r, g, b = (int(c[i:i + 2], 16) for i in (1, 3, 5))
    return max(r, g, b) - min(r, g, b) <= 4 and min(r, g, b) >= 245


def academic(outline, deck):
    """task doc 11, P0.6: the 8 academic-talk items (fixed before the re-run)."""
    cp, sl = content_pages(deck), deck["slides"]
    bgs = [(s.get("background") or {}).get("color") or "#FFFFFF" for s in sl]
    return {
        "1 参考文献页": any(title_of(s) == "参考文献" for s in sl),
        "2 前4页有研究问题": bool(starts(sl[:4], "研究问题")),
        "3 有实验设置": bool(starts(sl, "实验设置")),
        "4 有局限": bool(starts(sl, "局限")),
        "5 最后4页有总结": bool(starts(sl[-4:], "总结")),
        "6 正文≤90字占八成": share(cp, lambda s: main_text_chars(s.get("content") or {}) <= 90) >= 0.8,
        "7 九成无导语和结论条": share(cp, lambda s: not (s.get("content") or {}).get("lead") and not (s.get("content") or {}).get("takeaway")) >= 0.9,
        "8 中性白底且一种色相": all(neutral_white(c) for c in bgs) and one_hue(hue_bins(page_colors(deck))),
    }


SCR = [r"情境|现状", r"冲突|问题|挑战", r"解决|建议|方案"]


def scr(outline):
    secs = [s.get("title", "") for s in (outline or {}).get("sections") or [] if (s.get("title") or "").strip()]
    return len(secs) == 3 and all(re.search(p, t) for p, t in zip(SCR, secs))


def consulting(outline, deck):
    cp, sl = content_pages(deck), deck["slides"]
    ex = starts(sl[:4], "执行摘要")
    cmp_ = starts(sl, "方案对比")
    return {
        "1 前4页有执行摘要且3-4条": any(3 <= n_items(s.get("content") or {}) <= 4 for s in ex),
        "2 大纲三章情境-冲突-解决": scr(outline),
        "3 有主要风险": bool(starts(sl, "主要风险")),
        "4 方案对比且compare/table": any(s["layout"] in ("compare", "table") for s in cmp_),
        "5 有关键假设": bool(starts(sl, "关键假设")),
        "6 最后3页有下一步行动": bool(starts(sl[-3:], "下一步行动")),
        "7 八成有结论条": share(cp, lambda s: bool((s.get("content") or {}).get("takeaway"))) >= 0.8,
        "8 九成无导语": share(cp, lambda s: not (s.get("content") or {}).get("lead")) >= 0.9,
    }


CHECKS = {"academic": academic, "consulting": consulting}


def detail(deck):
    cp = content_pages(deck)
    return {"main_chars": [main_text_chars(s.get("content") or {}) for s in cp], "hue_bins": sorted(hue_bins(page_colors(deck))),
            "leads": sum(1 for s in cp if (s.get("content") or {}).get("lead")), "pages": len(deck["slides"]), "content_pages": len(cp), "free_pages": sum(1 for s in deck["slides"] if s.get("free")),
            "fonts": sorted(fonts(deck)), "bg": sorted({(s.get("background") or {}).get("color") for s in deck["slides"]} - {None}),
            "body_chars": [n_chars(body_text(s)) for s in cp], "title_chars": [n_chars(title_of(s)) for s in cp],
            "icons": [icons(s) for s in cp], "sources": sum(has_source(s) for s in cp), "takeaways": sum(1 for s in cp if (s.get("content") or {}).get("takeaway")),
            "titles": [title_of(s) for s in deck["slides"]], "sections": [s.get("title") for s in (deck.get("outline") or {}).get("sections") or []]}


def run(name, kind):
    rec = json.loads((RUNS / f"{name}.json").read_text(encoding="utf-8"))
    deck = json.loads((RUNS / f"{name}.deck.json").read_text(encoding="utf-8"))
    deck = deck.get("deck", deck)
    res = CHECKS[kind](rec.get("outline"), deck)
    return {"name": name, "passed": sum(res.values()), "items": res, "detail": detail(deck)}


if __name__ == "__main__":
    for n in sys.argv[1:]:
        kind = "academic" if n.startswith("A") else "consulting"
        r = run(n, kind)
        print(n, r["passed"], "/ 8", json.dumps(r["items"], ensure_ascii=False))


def sparse_metrics(deck):
    """task doc 6.6: median body font size of content pages (model-designed text weighted by characters) and the number of
    content pages whose topmost element starts below 30% of the body height or whose lowest element ends above 80%."""
    sizes, empty = [], []
    for i, s in enumerate(deck["slides"]):
        if s["layout"] in FULL or not s.get("free"):
            continue
        b = s["free"]["body"]
        els = [e for e in s["elements"] if e.get("role") == "free"]
        for e in els:
            if e["type"] != "text":
                continue
            for p in e["text"]["paragraphs"]:
                n = n_chars(p.get("text") or "".join(r.get("text", "") for r in p.get("runs") or []))
                sizes += [p.get("size") or e["text"]["size"]] * n
        if not els:
            continue
        # all model-designed elements (text, icons, shapes, pictures): 6.6 as changed in the Phase 3 review
        top = (min(e["y"] for e in els) - b["y"]) / b["h"]
        bottom = (max(e["y"] + e["h"] for e in els) - b["y"]) / b["h"]
        if top > 0.30 or bottom < 0.80:
            empty.append({"page": i + 1, "top": round(top, 2), "bottom": round(bottom, 2)})
    sizes.sort()
    return {"median_size": sizes[len(sizes) // 2] if sizes else None, "empty_pages": empty}


def cards_of(s):
    """Cards on a model-designed content page: filled or stroked rect shapes inside the body, at least 3% of its area."""
    if not s.get("free"):
        return []
    b = s["free"]["body"]
    area = b["w"] * b["h"]
    out = []
    for e in s["elements"]:
        if e.get("role") != "free" or e.get("type") != "shape":
            continue
        sh = e["shape"]
        if sh.get("kind") not in ("rect", "round_rect", None) or not (sh.get("fill") or sh.get("stroke")):
            continue
        if e["w"] * e["h"] >= 0.03 * area and e["w"] * e["h"] <= 0.98 * area:
            out.append(e)
    return out


def number_card(s, cards):
    """A card holding a big number (text of at least 40 px with a digit, inside the card)."""
    for c in cards:
        for e in s["elements"]:
            if e.get("type") != "text" or e.get("role") != "free":
                continue
            size = max([e["text"]["size"]] + [p.get("size") or 0 for p in e["text"]["paragraphs"]])
            txt = "".join(p.get("text") or "" for p in e["text"]["paragraphs"])
            if size >= 40 and re.search(r"\d", txt) and c["x"] <= e["x"] + e["w"] / 2 <= c["x"] + c["w"] and c["y"] <= e["y"] + e["h"] / 2 <= c["y"] + c["h"]:
                return True
    return False


def bento_stats(deck):
    rows = []
    for i, s in enumerate(deck["slides"]):
        if s["layout"] in FULL or not s.get("free"):
            continue
        cs = cards_of(s)
        b = s["free"]["body"]
        areas = sorted((c["w"] * c["h"] for c in cs), reverse=True)
        rows.append({"page": i + 1, "cards": len(cs), "max_share": round(areas[0] / (b["w"] * b["h"]), 2) if areas else 0,
                     "ratio": round(areas[0] / areas[-1], 1) if len(areas) > 1 else 1, "number": number_card(s, cs),
                     "radius": sorted({c["shape"].get("radius") or 0 for c in cs})})
    return rows


# ------------------------------------------------------------------------------------------------ Phase 3: the other 8 built-in skills
def named(pages, name):
    """Pages whose title starts with "name：" (or "name:" / "name｜")."""
    return [s for s in pages if re.match(re.escape(name) + r"\s*[：:｜|]", title_of(s))]


def lay(pages, *layouts):
    return any(s["layout"] in layouts for s in pages)


def no_lead(s):
    return not (s.get("content") or {}).get("lead")


def has_tk(s):
    return bool((s.get("content") or {}).get("takeaway"))


def items_between(pages, lo, hi):
    return any(lo <= n_items(s.get("content") or {}) <= hi for s in pages)


def work_report(outline, deck):
    cp, sl = content_pages(deck), deck["slides"]
    return {
        "1 前3页有本期结论且3-4条": items_between(named(sl[:3], "本期结论"), 3, 4),
        "2 目标完成且table": lay(named(sl, "目标完成"), "table"),
        "3 至少2页进展": len(named(sl, "进展")) >= 2,
        "4 有问题与原因": bool(named(sl, "问题与原因")),
        "5 有需要的支持": bool(named(sl, "需要的支持")),
        "6 最后3页有下期计划且timeline/table": lay(named(sl[-3:], "下期计划"), "timeline", "table"),
        "7 没有目录页": not any(s["layout"] == "toc" for s in sl),
        "8 九成无导语": share(cp, no_lead) >= 0.9,
    }


def year_end_review(outline, deck):
    cp, sl = content_pages(deck), deck["slides"]
    wins = named(sl, "成果")
    return {
        "1 前3页有年度概览且stats": lay(named(sl[:3], "年度概览"), "stats"),
        "2 至少3页成果": len(wins) >= 3,
        "3 八成成果页有来源": bool(wins) and share(wins, has_source) >= 0.8,
        "4 有不足与反思": bool(named(sl, "不足与反思")),
        "5 有能力建设": bool(named(sl, "能力建设")),
        "6 明年目标且phases/table": lay(named(sl, "明年目标"), "phases", "table"),
        "7 最后3页有致谢": bool(named(sl[-3:], "致谢")),
        "8 八成有结论条": share(cp, has_tk) >= 0.8,
    }


def proposal(outline, deck):
    sl = deck["slides"]
    return {
        "1 前3页有提案摘要且3-4条": items_between(named(sl[:3], "提案摘要"), 3, 4),
        "2 有现状痛点": bool(named(sl, "现状痛点")),
        "3 至少2页方案": len(named(sl, "方案")) >= 2,
        "4 实施计划且timeline/phases": lay(named(sl, "实施计划"), "timeline", "phases"),
        "5 预算与资源且table": lay(named(sl, "预算与资源"), "table"),
        "6 风险与对策且table/compare": lay(named(sl, "风险与对策"), "table", "compare"),
        "7 预期效果且stats": lay(named(sl, "预期效果"), "stats"),
        "8 最后3页有请求决策且statement": lay(named(sl[-3:], "请求决策"), "statement"),
    }


def pitch_deck(outline, deck):
    cp, sl = content_pages(deck), deck["slides"]
    market = named(sl, "市场规模")
    return {
        "1 第2页是痛点": len(sl) > 1 and bool(named(sl[1:2], "痛点")),
        "2 有解决方案": bool(named(sl, "解决方案")),
        "3 市场规模且stats 3项": any(s["layout"] == "stats" and len((s.get("content") or {}).get("stats") or []) == 3 for s in market),
        "4 有商业模式": bool(named(sl, "商业模式")),
        "5 竞争格局且compare/table": lay(named(sl, "竞争格局"), "compare", "table"),
        "6 团队且cards/icon_cards": lay(named(sl, "团队"), "cards", "icon_cards"),
        "7 最后3页有融资计划": bool(named(sl[-3:], "融资计划")),
        "8 八成标题≤16字": share(cp, lambda s: n_chars(title_of(s)) <= 16) >= 0.8,
    }


def thesis_defense(outline, deck):
    sl = deck["slides"]
    res = named(sl, "主要结果")
    return {
        "1 有研究问题": bool(named(sl, "研究问题")),
        "2 有相关工作": bool(named(sl, "相关工作")),
        "3 至少2页研究方法": len(named(sl, "研究方法")) >= 2,
        "4 实验设置且table": lay(named(sl, "实验设置"), "table"),
        "5 至少2页主要结果且都有来源": len(res) >= 2 and all(has_source(s) for s in res),
        "6 有消融实验": bool(named(sl, "消融实验")),
        "7 创新点3条": items_between(named(sl, "创新点"), 3, 3),
        "8 有局限与展望": bool(named(sl, "局限与展望")),
    }


def courseware(outline, deck):
    sl = deck["slides"]
    return {
        "1 前3页有学习目标且3条": items_between(named(sl[:3], "学习目标"), 3, 3),
        "2 有导入": bool(named(sl, "导入")),
        "3 至少3页新知": len(named(sl, "新知")) >= 3,
        "4 例题且flow": lay(named(sl, "例题"), "flow"),
        "5 有课堂练习": bool(named(sl, "课堂练习")),
        "6 有易错点": bool(named(sl, "易错点")),
        "7 有小结": bool(named(sl, "小结")),
        "8 最后3页有作业": bool(named(sl[-3:], "作业")),
    }


def science_explainer(outline, deck):
    cp, sl = content_pages(deck), deck["slides"]
    q = named(sl[1:2], "一个问题")
    return {
        "1 第2页是一个问题且有问号": bool(q) and bool(re.search(r"[？?]", title_of(q[0]))),
        "2 有常见误解": bool(named(sl, "常见误解")),
        "3 至少2页原理": len(named(sl, "原理")) >= 2,
        "4 一个实验且flow": lay(named(sl, "一个实验"), "flow"),
        "5 生活中的例子且icon_cards": lay(named(sl, "生活中的例子"), "icon_cards"),
        "6 一句话记住且statement": lay(named(sl, "一句话记住"), "statement"),
        "7 最后3页有延伸阅读": bool(named(sl[-3:], "延伸阅读")),
        "8 八成正文≤100字": share(cp, lambda s: main_text_chars(s.get("content") or {}) <= 100) >= 0.8,
    }


def number_cards(s, cards):
    return sum(1 for c in cards if number_card(s, [c]))


def bento_grid(outline, deck):
    cp, sl = content_pages(deck), deck["slides"]
    rows = {r["page"]: r for r in bento_stats(deck)}
    free_cp = [s for s in cp if s.get("free")]
    ov = named(sl[1:2], "概览")
    nums = named(sl, "核心数字")
    radii = [c["shape"].get("radius") or 0 for s in free_cp for c in cards_of(s)]

    def row(s):
        return rows.get(sl.index(s) + 1) or {"max_share": 0, "ratio": 1, "number": False}
    return {
        "1 第2页是概览且≥5张卡片": bool(ov) and len(cards_of(ov[0])) >= 5,
        "2 核心数字且≥3张数字卡": any(number_cards(s, cards_of(s)) >= 3 for s in nums),
        "3 最后3页有要点回顾": bool(named(sl[-3:], "要点回顾")),
        "4 六成主卡≥正文四成": share(free_cp, lambda s: row(s)["max_share"] >= 0.4) >= 0.6,
        "5 六成有数字卡": share(free_cp, lambda s: row(s)["number"]) >= 0.6,
        "6 七成大小差一倍": share(free_cp, lambda s: row(s)["ratio"] >= 2) >= 0.7,
        "7 卡片圆角≥16": bool(radii) and min(radii) >= 16,
        "8 九成无导语和结论条": share(cp, lambda s: no_lead(s) and not has_tk(s)) >= 0.9,
    }


SKILL_CHECKS = {"academic-talk": academic, "consulting-report": consulting, "work-report": work_report, "year-end-review": year_end_review,
                "proposal": proposal, "pitch-deck": pitch_deck, "thesis-defense": thesis_defense, "courseware": courseware,
                "science-explainer": science_explainer, "bento-grid": bento_grid}
