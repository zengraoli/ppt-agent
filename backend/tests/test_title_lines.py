"""v0.3.2 F5: a title whose last line has only 1–2 characters gets a slightly smaller size so it takes one line less."""
import re

import pytest

from app.layout.engine import layout_slide, theme_for
from app.layout.layouts import measure_helpers as mh
from app.layout.measure import wrap
from app.services.fonts import manifest
from app.services.templates import load_template

pytestmark = pytest.mark.skipif(not manifest(), reason="fonts not downloaded")
IMG = {"a": {"url": "/assets/x.png", "width": 1200, "height": 900}}
CASES = [("mist-paper", {"layout": "cover", "title": "走进秋天的果园", "subtitle": "一次亲子采摘活动", "image": {"asset_id": "a"}}),  # cover with a picture
         ("deep-blue-tech", {"layout": "cover", "title": "中国高铁：从京津城际到五万公里路网"}),
         ("mist-paper", {"layout": "end", "title": "出发吧，节气小观察员！"}),
         ("morandi-watercolor", {"layout": "cover", "title": "社区共享工具图书馆试点提案"})]


def title_lines(slide):
    e = next(x for x in slide["elements"] if x.get("role") == "title")
    t = e["text"]
    return e, wrap(t["paragraphs"][0]["text"], t["font"], t["bold"], t["size"], e["w"])


def lay(tid, c):
    t = load_template(tid)
    return layout_slide(c, t, theme_for(t), IMG)


@pytest.mark.parametrize("tid,content", CASES)
def test_short_last_line_avoided(tid, content, monkeypatch):
    e, lines = title_lines(lay(tid, content))
    monkeypatch.setattr(mh, "SHORT_LAST", -1)  # the old behaviour: no adjustment
    e0, lines0 = title_lines(lay(tid, content))
    assert len(re.sub(r"\s", "", lines0[-1])) <= 2, lines0  # the case really has the problem
    assert len(lines) == len(lines0) - 1 and len(re.sub(r"\s", "", lines[-1])) > 2, lines
    assert e["text"]["size"] >= max(int(e0["text"]["size"] * 0.8), 36 if content["layout"] == "cover" else 40)


def test_titles_without_the_problem_unchanged(monkeypatch):
    for tid, c in (("mist-paper", {"layout": "cover", "title": "秋天"}), ("plain", {"layout": "cover", "title": "如果 RSA 被 AI 攻破：影响评估与迁移路线"}),
                   ("deep-blue-tech", {"layout": "section", "title": "直接影响"}), ("plain", {"layout": "statement", "statement": "迁移要在攻破之前完成"})):
        a = lay(tid, c)
        monkeypatch.setattr(mh, "SHORT_LAST", -1)
        b = lay(tid, c)
        monkeypatch.undo()
        strip = lambda s: [{k: v for k, v in e.items() if k != "id"} for e in s["elements"]]  # noqa: E731
        assert strip(a) == strip(b), (tid, c)
