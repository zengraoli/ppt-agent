"""v0.3.2 F1: toc entries that carry their own number."""
from app.layout.tocnum import leading_number, strip_numbers, strip_toc


def test_numbers_removed():
    assert strip_numbers(["01 大二定位｜不急着定", "02 自我认知", "03 职业探索"]) == ["大二定位｜不急着定", "自我认知", "职业探索"]
    assert strip_numbers(["1. 背景", "2、方法", "3：结果", "4|讨论"]) == ["背景", "方法", "结果", "讨论"]
    assert strip_numbers(["一、现状", "二、问题", "三、建议"]) == ["现状", "问题", "建议"]
    assert strip_numbers(["01｜现状", "02｜问题", "结论"]) == ["现状", "问题", "结论"]  # more than half, 1, 2 in order
    assert strip_numbers(["十、甲", "十一、乙"]) == ["十、甲", "十一、乙"]  # doesn't start at 1


def test_unnumbered_and_lookalikes_unchanged():
    for titles in (["前提与边界", "直接影响", "行业冲击"],
                   ["2026 年计划", "2027 年目标", "长期愿景"],
                   ["1 号线规划", "2 号线规划", "3 号线规划"],
                   ["3 个阶段", "4 类风险", "5 项措施"],
                   ["1. 背景", "背景二", "背景三", "背景四"],          # only one of four
                   ["2. 方法", "1. 背景", "3. 结果"],                 # not in order
                   ["1"]):
        assert strip_numbers(titles) == titles, titles
    assert leading_number("1 号线规划") is None and leading_number("2026 年计划") is None
    assert leading_number("01 大二定位") == (1, "大二定位")


def test_toc_content_and_design_input():
    from app.layout.free import design_content
    c = {"layout": "toc", "title": "目录", "items": [{"title": "01 甲", "text": "说明"}, {"title": "02 乙", "text": ""}]}
    assert [it["title"] for it in strip_toc(c)["items"]] == ["甲", "乙"] and c["items"][0]["title"] == "01 甲"
    assert strip_toc({"layout": "toc", "points": ["1. 甲", "2. 乙"]})["points"] == ["甲", "乙"]
    assert strip_toc({"layout": "bullets", "points": ["1. 甲", "2. 乙"]})["points"] == ["1. 甲", "2. 乙"]
    assert [it["title"] for it in design_content(c, "toc")["items"]] == ["甲", "乙"]


def test_toc_layout_draws_one_number():
    from app.layout.engine import layout_slide, theme_for
    from app.services.templates import PLAIN
    c = {"layout": "toc", "title": "目录", "points": ["01 大二定位", "02 自我认知", "03 职业探索"]}
    s = layout_slide(c, PLAIN, theme_for(PLAIN))
    titles = [e["text"]["paragraphs"][0]["text"] for e in s["elements"] if e.get("role") == "item_title"]
    assert titles == ["大二定位", "自我认知", "职业探索"]
    assert s["content"]["points"][0] == "01 大二定位"  # the stored content keeps what the agent wrote
