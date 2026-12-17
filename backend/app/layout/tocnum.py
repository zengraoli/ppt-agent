"""Toc entries that carry their own number ("01 大二定位｜…", "一、背景"): the toc layout draws 01, 02 itself, so the
written number is removed before layout and before the HTML design call (v0.3.2 F1). Pure functions."""
import re

CN = {"一": 1, "二": 2, "三": 3, "四": 4, "五": 5, "六": 6, "七": 7, "八": 8, "九": 9, "十": 10}
# number, then a separator: space, dot, 顿号, colon or vertical bar
NUM = re.compile(r"^\s*(\d{1,2}|[一二三四五六七八九十]{1,3})\s*([.．、:：|｜]|\s)\s*")
# after a bare space the number is part of the text when a unit follows: "1 号线规划", "2026 年计划", "3 个阶段"
UNIT = set("年月日号个种条次期届位名层楼路周天时分秒元万亿岁倍点件项步类级代季份家所页章节部")


def _cn(s: str) -> int | None:
    if s == "十":
        return 10
    if len(s) == 1:
        return CN.get(s)
    if len(s) == 2 and s[0] == "十":
        return 10 + CN[s[1]] if s[1] in CN and s[1] != "十" else None
    if len(s) == 2 and s[1] == "十":
        return CN[s[0]] * 10 if s[0] in CN and s[0] != "十" else None
    if len(s) == 3 and s[1] == "十":
        return CN[s[0]] * 10 + CN[s[2]] if s[0] in CN and s[2] in CN and "十" not in (s[0], s[2]) else None
    return None


def leading_number(text: str) -> tuple[int, str] | None:
    """(number, text without it) when the text starts with an entry number, else None."""
    m = NUM.match(text or "")
    if not m:
        return None
    rest = text[m.end():]
    if not rest.strip():
        return None
    if m.group(2).isspace() and rest[0] in UNIT:
        return None
    raw = m.group(1)
    n = int(raw) if raw.isdigit() else _cn(raw)
    return (n, rest) if n else None


def strip_numbers(titles: list[str]) -> list[str]:
    """Remove the entry numbers only when more than half of the entries carry one and they count 1, 2, 3 … in order."""
    found = [leading_number(t) for t in titles]
    if sum(1 for f in found if f) * 2 <= len(titles):
        return list(titles)
    if any(f and f[0] != i + 1 for i, f in enumerate(found)):
        return list(titles)
    return [f[1] if f else t for t, f in zip(titles, found)]


def strip_toc(content: dict) -> dict:
    """Copy of a toc content with the entry numbers removed (points or items[].title); other layouts unchanged."""
    if content.get("layout") != "toc":
        return content
    out = dict(content)
    if content.get("points"):
        out["points"] = strip_numbers(content["points"])
    elif content.get("items"):
        titles = strip_numbers([it.get("title", "") for it in content["items"]])
        out["items"] = [{**it, "title": t} for it, t in zip(content["items"], titles)]
    return out
