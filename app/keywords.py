"""把用户的心情/场景描述转成适合搜梗图的关键词。

有 LLM key 时走 OpenAI 兼容接口；没有 key，或调用失败时，
回退到内置中英词典 + 规则切词。
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field

import httpx

from app.config import LLM_API_BASE, LLM_API_KEY, LLM_MODEL

# 常见心情/场景 → 英文梗图搜索词。越长的短语越优先匹配。
MOOD_LEXICON: dict[str, list[str]] = {
    "不想上班": ["don't want to work", "monday blues", "I hate monday"],
    "想下班": ["want to go home", "clock out meme", "waiting for 5pm"],
    "生无可恋": ["dead inside meme", "empty stare", "I have no will to live"],
    "心花怒放": ["overjoyed meme", "so happy", "heart blooming"],
    "找个地缝钻进去": ["want to disappear", "hide in a hole", "so embarrassed"],
    "社死现场": ["socially awkward meme", "cringe moment", "embarrassment meme"],
    "笑不活了": ["dying of laughter", "laughing so hard", "lol meme"],
    "笑死": ["laughing so hard", "lol meme", "dying of laughter"],
    "不会吧": ["no way meme", "are you kidding", "shocked meme"],
    "真的吗": ["really meme", "are you serious", "doubt meme"],
    "下周再说": ["I'll do it later", "procrastination meme"],
    "今天也要加油": ["you got this", "encouragement meme", "fighting"],
    "好累": ["so tired meme", "exhausted", "too tired"],
    "好难": ["this is hard", "struggling meme", "it's so difficult"],
    "气死": ["so angry", "I'm done", "furious meme"],
    "绝了": ["unbelievable meme", "that's crazy", "wow meme"],
    "摆烂": ["giving up meme", "I quit", "zero motivation"],
    "躺平": ["lying flat", "too tired to care", "give up meme"],
    "内卷": ["hustle culture meme", "overworking meme", "rat race"],
    "摸鱼": ["slacking off at work", "looking busy meme", "procrastination"],
    "加班": ["working late meme", "overtime work", "still at the office"],
    "上班": ["monday work meme", "office tired", "I don't want to work"],
    "周一": ["monday mood", "monday again meme", "monday blues"],
    "周五": ["friday feeling", "weekend coming", "tgif"],
    "周末": ["weekend vibes", "finally the weekend"],
    "社死": ["socially awkward meme", "embarrassment meme", "cringe"],
    "尴尬": ["awkward moment", "embarrassed meme", "awkward smile"],
    "无语": ["speechless meme", "facepalm", "are you serious"],
    "无奈": ["what can I say", "sigh meme", "whatever meme"],
    "崩溃": ["meltdown meme", "I can't even", "screaming meme"],
    "震惊": ["shocked pikachu", "mind blown", "surprised meme"],
    "吃惊": ["shocked meme", "wait what", "surprised"],
    "开心": ["happy meme", "celebration gif", "yay meme"],
    "高兴": ["happy dance", "excited meme", "so happy"],
    "得意": ["smug meme", "told you so", "smug face"],
    "悲伤": ["sad meme", "crying cat", "disappointed"],
    "难过": ["sad gif", "crying meme", "feeling down"],
    "愤怒": ["angry meme", "rage gif", "furious"],
    "生气": ["mad meme", "angry cat", "so angry"],
    "可爱": ["cute meme", "adorable gif", "too cute"],
    "吃瓜": ["popcorn gif", "watching drama", "here for the tea"],
    "羡慕": ["jealous meme", "I want that", "envious"],
    "同意": ["agree meme", "this is facts", "nodding gif"],
    "反对": ["nope meme", "hard pass", "shake head"],
    "加油": ["you got this", "encouragement meme", "cheer up"],
    "安慰": ["there there meme", "hug gif", "it's okay"],
    "讽刺": ["sarcastic meme", "yeah right", "sure jan"],
    "搞笑": ["funny meme", "lol gif", "hilarious"],
    "佛系": ["chill meme", "not bothered", "whatever happens"],
    "倒霉": ["unlucky meme", "worst day ever", "why me"],
    "中奖": ["winner meme", "jackpot", "lucky"],
    "面试": ["job interview nervous", "interview meme", "good luck interview"],
    "考试": ["exam stress meme", "studying panic", "test anxiety"],
    "开学": ["back to school meme", "school starts"],
    "毕业": ["graduation meme", "we made it"],
    "恋爱": ["love meme", "crush meme", "falling in love"],
    "分手": ["breakup meme", "heartbreak", "it's over"],
    "减肥": ["diet fail meme", "I should exercise", "trying to eat healthy"],
    "好吃": ["delicious food meme", "yummy gif", "so good"],
    "下雨": ["rainy day mood", "stay in bed", "rainy weather"],
    "困": ["sleepy meme", "too tired", "need coffee"],
    "懒": ["lazy meme", "don't want to move", "couch potato"],
    "猫咪": ["cat meme", "funny cat"],
    "小猫": ["cat meme", "cute cat"],
    "小狗": ["dog meme", "funny dog"],
    "熊猫": ["panda meme", "funny panda"],
    "deadline": ["deadline panic", "last minute work"],
    "ddl": ["deadline meme", "running out of time"],
}

# 英文常见说法也做一份映射，大小写不敏感。
EN_LEXICON: dict[str, list[str]] = {
    "monday blues": ["monday mood", "monday again meme", "don't want to work"],
    "don't want to work": ["monday work meme", "I hate work", "office tired"],
    "so tired": ["exhausted meme", "too tired", "need sleep"],
    "cringe": ["cringe meme", "awkward moment", "embarrassment"],
    "facepalm": ["facepalm meme", "speechless", "are you serious"],
    "procrastinating": ["procrastination meme", "I'll do it later", "slacking off"],
    "deadline": ["deadline panic", "last minute work", "running out of time"],
}

_STOP_ZH = set("的了呢吧吗啊呀嘛哦噢呵哈哇嗯我你他她它是就都也还和与及在有没有不很太最更非常真的一下这个那个什么怎么怎样为了可以能会要")
_STOP_EN = {
    "a", "an", "the", "and", "or", "but", "if", "to", "of", "in", "on", "for",
    "with", "at", "by", "from", "is", "am", "are", "was", "were", "be", "been",
    "i", "you", "he", "she", "it", "we", "they", "me", "my", "your", "this",
    "that", "these", "those", "so", "very", "just", "about", "when",
}

_HAS_CJK = re.compile(r"[\u4e00-\u9fff]")
_ZH_CHUNK = re.compile(r"[\u4e00-\u9fff]{2,}")
_EN_WORD = re.compile(r"[a-zA-Z][a-zA-Z0-9']+")
_PUNCT = re.compile(r"[\s,，。！？!?;；:：、~～…·\-—_（）()【】\[\]\"“”‘’《》]+")


@dataclass
class KeywordResult:
    queries: list[str]
    keywords_zh: list[str] = field(default_factory=list)
    keywords_en: list[str] = field(default_factory=list)
    llm_used: bool = False
    source: str = "fallback"  # fallback | llm | llm_fallback


def has_llm_key() -> bool:
    return bool(LLM_API_KEY)


def queries_for_source(result: KeywordResult, source_id: str) -> list[str]:
    """按图源收一收搜索词。

    Giphy 继续用原来的 queries。Reddit 把英文短语放前面，中文留作补充
    （中文版块用得上）。4chan 的目录是本地子串匹配，短英文词比一整句中文更容易命中。
    """
    if source_id == "reddit":
        return _reddit_queries(result)
    if source_id == "4chan":
        return _fourchan_queries(result)
    return result.queries[:5]


def _reddit_queries(result: KeywordResult) -> list[str]:
    english = [query for query in result.queries if not _HAS_CJK.search(query)]
    chinese = [query for query in result.queries if _HAS_CJK.search(query)]
    seen = {query.lower() for query in english + chinese}
    extra: list[str] = []
    for term in result.keywords_en:
        if term.lower() in seen:
            continue
        extra.append(term)
        seen.add(term.lower())
    return _dedupe_keep_order(english + extra + chinese)[:4]


def _fourchan_queries(result: KeywordResult) -> list[str]:
    out = [term.strip() for term in result.keywords_en if term and term.strip()]
    if not out:
        for query in result.queries:
            # 整句中文在 4chan 目录里几乎对不上，留更短的查询。
            if _HAS_CJK.search(query) and len(query) > 12:
                continue
            out.append(query)
    if not out:
        out = list(result.queries)
    return _dedupe_keep_order(out)[:5]


def completions_url(base: str) -> str:
    """兼容用户填写 https://api.deepseek.com 或 .../v1 两种写法。"""
    base = (base or "").rstrip("/")
    if base.endswith("/v1"):
        return f"{base}/chat/completions"
    return f"{base}/v1/chat/completions"


def fallback_keywords(prompt: str) -> KeywordResult:
    """不调用模型，用词典和简单规则生成搜索词。"""
    text = (prompt or "").strip()
    if not text:
        return KeywordResult(queries=[], source="fallback")

    lowered = text.lower()
    keywords_zh: list[str] = []
    keywords_en: list[str] = []
    queries: list[str] = []

    # 先匹配较长的中文短语
    remaining = text
    for phrase in sorted(MOOD_LEXICON, key=len, reverse=True):
        if phrase in remaining:
            keywords_zh.append(phrase)
            keywords_en.extend(MOOD_LEXICON[phrase])
            remaining = remaining.replace(phrase, " ")

    for phrase, terms in EN_LEXICON.items():
        if phrase in lowered:
            keywords_en.extend(terms)
            keywords_en.append(phrase)

    # 剩余中文片段
    for chunk in _ZH_CHUNK.findall(remaining):
        cleaned = "".join(ch for ch in chunk if ch not in _STOP_ZH)
        if len(cleaned) >= 2:
            keywords_zh.append(cleaned)

    # 英文单词
    for word in _EN_WORD.findall(remaining):
        w = word.lower()
        if w not in _STOP_EN and len(w) > 1:
            keywords_en.append(w)

    # 组织查询：原句 + 词典英文短语 + 提炼出的中文
    queries.append(text)
    # 词典命中时，用最相关的 2 条英文梗词作为独立查询
    seen_en: list[str] = []
    for term in keywords_en:
        if term not in seen_en:
            seen_en.append(term)
    queries.extend(seen_en[:3])

    if keywords_zh:
        # 把命中的中文心情拼成一条补充查询
        compact = " ".join(dict.fromkeys(keywords_zh))
        if compact not in queries:
            queries.append(compact)

    # 纯英文且没有词典命中时，补一个 meme 后缀提高命中率
    if not _HAS_CJK.search(text) and not any(p in lowered for p in EN_LEXICON):
        meme_q = text if "meme" in lowered else f"{text} meme"
        if meme_q not in queries:
            queries.append(meme_q)

    queries = _dedupe_keep_order(q.strip() for q in queries if q and q.strip())
    return KeywordResult(
        queries=queries[:5],
        keywords_zh=_dedupe_keep_order(keywords_zh),
        keywords_en=_dedupe_keep_order(keywords_en)[:8],
        llm_used=False,
        source="fallback",
    )


async def extract_keywords(prompt: str, client: httpx.AsyncClient | None = None) -> KeywordResult:
    """优先走 LLM，失败则回退。"""
    fallback = fallback_keywords(prompt)
    if not prompt.strip() or not has_llm_key():
        return fallback

    try:
        llm = await _llm_keywords(prompt, client)
    except Exception:
        fallback.source = "llm_fallback"
        return fallback

    if not llm.queries:
        fallback.source = "llm_fallback"
        return fallback
    return llm


async def _llm_keywords(prompt: str, client: httpx.AsyncClient | None = None) -> KeywordResult:
    system = (
        "你把用户描述的心情或场景，转成适合搜索梗图的关键词。"
        "这些词会同时用于 Giphy、Reddit 和 4chan，所以要短、具体、像人们会打出来的梗。\n"
        "请只返回 JSON，不要 markdown，格式如下：\n"
        '{"keywords_zh": ["中文关键词"], "keywords_en": ["english meme terms"],'
        ' "queries": ["search phrase 1", "search phrase 2"]}\n'
        "要求：\n"
        "- queries 给出 2 到 4 条短搜索词，英文为主（英文在这几个图源里都更好搜），"
        "必要时可含一条中文，给中文版块用。\n"
        "- keywords_en 给 2 到 6 条更短的英文短语，适合在 Reddit 标题和 4chan 帖子里直接对上，"
        "不要写成完整句子。\n"
        "- 要捕捉情绪和场景，不要逐字翻译。例如“周一上班生无可恋”"
        "可以是 monday blues、dead inside at work、don't want to work。\n"
        "- 可以加入常见 meme 意象（facepalm、crying cat、side-eye 等），但不要编造具体版权角色名。"
    )
    payload = {
        "model": LLM_MODEL,
        "messages": [
            {"role": "system", "content": system},
            {"role": "user", "content": prompt},
        ],
        "temperature": 0.3,
    }
    headers = {
        "Authorization": f"Bearer {LLM_API_KEY}",
        "Content-Type": "application/json",
    }
    url = completions_url(LLM_API_BASE)
    own_client = client is None
    if own_client:
        client = httpx.AsyncClient(timeout=15.0)
    try:
        resp = await client.post(url, headers=headers, json=payload)
        resp.raise_for_status()
        data = resp.json()
        content = data["choices"][0]["message"]["content"]
        parsed = _parse_llm_json(content)
    finally:
        if own_client:
            await client.aclose()

    queries = _as_str_list(parsed.get("queries"))
    keywords_zh = _as_str_list(parsed.get("keywords_zh"))
    keywords_en = _as_str_list(parsed.get("keywords_en"))
    if not queries:
        queries = keywords_en + keywords_zh
    return KeywordResult(
        queries=_dedupe_keep_order(queries)[:5],
        keywords_zh=_dedupe_keep_order(keywords_zh),
        keywords_en=_dedupe_keep_order(keywords_en),
        llm_used=True,
        source="llm",
    )


def _parse_llm_json(text: str) -> dict:
    raw = (text or "").strip()
    if raw.startswith("```"):
        raw = re.sub(r"^```(?:json)?\s*", "", raw)
        raw = re.sub(r"\s*```$", "", raw)
    try:
        data = json.loads(raw)
        if isinstance(data, dict):
            return data
    except json.JSONDecodeError:
        pass
    match = re.search(r"\{[\s\S]*\}", raw)
    if not match:
        return {}
    try:
        data = json.loads(match.group(0))
        return data if isinstance(data, dict) else {}
    except json.JSONDecodeError:
        return {}


def _as_str_list(value: object) -> list[str]:
    if isinstance(value, str):
        value = [value]
    if not isinstance(value, list):
        return []
    return [str(item).strip() for item in value if str(item).strip()]


def _dedupe_keep_order(items) -> list[str]:
    seen: set[str] = set()
    out: list[str] = []
    for item in items:
        key = item.strip().lower()
        if not key or key in seen:
            continue
        seen.add(key)
        out.append(item.strip())
    return out
