from app.keywords import completions_url, fallback_keywords, queries_for_source, _parse_llm_json


def test_monday_work_maps_to_english_meme_terms():
    result = fallback_keywords("周一上班，生无可恋")
    assert result.llm_used is False
    assert result.source == "fallback"
    assert "周一上班，生无可恋" in result.queries
    joined = " ".join(result.queries + result.keywords_en + result.keywords_zh).lower()
    assert "monday" in joined
    assert "生无可恋" in result.keywords_zh or any("dead" in q.lower() for q in result.queries)
    assert any("不想上班" in result.keywords_zh or "上班" in result.keywords_zh or "周一" in result.keywords_zh for _ in [0])


def test_social_death_phrase():
    result = fallback_keywords("社死现场，想找个地缝钻进去")
    joined = " ".join(result.queries).lower()
    assert "embarrass" in joined or "cringe" in joined or "awkward" in joined or "disappear" in joined
    assert result.queries


def test_english_prompt_appends_meme_suffix():
    result = fallback_keywords("that feeling when the weekend is over")
    assert any("meme" in q.lower() for q in result.queries)
    assert result.queries[0] == "that feeling when the weekend is over"


def test_deadline_english_lexicon():
    result = fallback_keywords("deadline is coming and I start slacking")
    joined = " ".join(result.queries).lower()
    assert "deadline" in joined


def test_empty_prompt():
    result = fallback_keywords("   ")
    assert result.queries == []


def test_deduplicates_and_caps_queries():
    result = fallback_keywords("开心开心开心高兴高兴")
    assert len(result.queries) <= 5
    lowered = [q.lower() for q in result.queries]
    assert len(lowered) == len(set(lowered))


def test_completions_url_normalizes_base():
    assert completions_url("https://api.deepseek.com") == "https://api.deepseek.com/v1/chat/completions"
    assert completions_url("https://api.openai.com/v1/") == "https://api.openai.com/v1/chat/completions"
    assert completions_url("https://api.openai.com/v1") == "https://api.openai.com/v1/chat/completions"


def test_source_queries_adapt_the_same_keywords():
    result = fallback_keywords("周一上班，生无可恋")
    assert queries_for_source(result, "giphy") == result.queries[:5]

    reddit = queries_for_source(result, "reddit")
    assert reddit
    assert "周一" not in reddit[0]
    assert any("monday" in query.lower() or "work" in query.lower() for query in reddit)

    chan = queries_for_source(result, "4chan")
    assert chan
    assert all("生无可恋" not in query for query in chan)
    joined = " ".join(chan).lower()
    assert "monday" in joined or "work" in joined or "dead" in joined


def test_parse_llm_json_handles_fences_and_noise():
    raw = """好的，这是结果：
```json
{"queries": ["monday blues"], "keywords_zh": ["周一"], "keywords_en": ["monday mood"]}
```
"""
    data = _parse_llm_json(raw)
    assert data["queries"] == ["monday blues"]
    assert _parse_llm_json("not json at all") == {}
