from app.services import news_images as ni


def test_news_sites_first_and_broaden(monkeypatch):
    searched = []

    def fake_search(q, count=10):
        searched.append(q)
        return [{"url": f"https://wenku.baidu.com/{q}", "title": q}, {"url": f"https://blog.example.com/{q}", "title": q},
                {"url": f"https://www.thepaper.cn/{q}", "title": q}]
    monkeypatch.setattr(ni.deepseek, "search", fake_search)
    order = ni.search_pages(["a", "b"], set())
    assert [ni.page_rank(r["url"]) for r in order] == [0, 0, 1, 1, 2, 2]  # news first, document libraries last

    calls = []
    searched.clear()
    monkeypatch.setattr(ni, "_collect_from", lambda results, cands, hashes, cancelled: calls.append(len(results)))
    monkeypatch.setattr(ni, "broader_queries", lambda topic: ["宽泛词1", "宽泛词2"])
    ni.collect("C919 首航", want=6)
    assert len(calls) == 2  # nothing found in the first pass -> searched again with broader keywords
    assert "宽泛词1 新闻" in searched and searched[0] == "C919 首航 新闻"
