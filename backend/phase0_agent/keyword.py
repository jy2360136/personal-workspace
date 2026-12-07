from __future__ import annotations

import re
from difflib import SequenceMatcher
from typing import Iterable

import jieba.analyse


_JUNK = {
    "https", "http", "www", "com", "cn", "qq", "mp", "weixin", "bilibili", "b23", "tv", "youtube",
    "视频", "文章", "链接", "标题", "正文", "内容", "哔哩", "学习", "用户", "##", "#", "一句话摘要",
}
_COMMON = {
    "自己", "我们", "你们", "他们", "一个", "一种", "这个", "那个", "就是", "可以", "需要", "应该", "如何", "什么", "为什么",
    "已经", "还是", "但是", "因为", "所以", "如果", "然后", "现在", "未来", "内容", "视频", "文章", "问题", "东西", "事情",
    "进行", "通过", "以及", "其实", "可能", "非常", "越来越", "一定", "不是", "没有", "不能", "很多", "这些", "那些",
    "作者", "得学", "能力", "摘要", "关键词", "原文", "说明", "观点", "方法", "举例", "方面",
    "到底", "以个", "而应", "搞懂", "一口气", "几种", "四种", "错过", "最强", "反思", "契机", "小白必", "五节",
}

_CANONICAL_RULES = (
    (r"ai时代的自我学习|ai时代的学习|ai时代自我学习|ai时代学习", "AI学习"),
    (r"人工智能时代|ai时代", "AI时代"),
    (r"人工智能|ai", "AI"),
    (r"个人知识管理|第二大脑|知识管理", "个人知识管理"),
    (r"自我提升|个人成长", "个人成长"),
    (r"职场沟通|工作沟通", "职场沟通"),
    (r"健康管理|运动健康|健康保健", "健康管理"),
    (r"养老|养老服务", "养老"),
    (r"自媒体运营|内容自媒体", "自媒体"),
)


def _clean(value: str) -> str:
    value = re.sub(r"[\s\u3000]+", "", value or "")
    value = value.strip("，。！？、；：,.!?;:()（）[]【】<>《》\"'“”‘’-—_/\\|")
    return value


def canonical_keyword(value: str) -> str:
    normalized = _clean(value)
    lowered = normalized.lower()
    for pattern, replacement in _CANONICAL_RULES:
        if re.search(pattern, lowered, flags=re.IGNORECASE):
            return replacement
    normalized = normalized.replace("的", "")
    normalized = re.sub(r"^(如何|怎么|为什么|关于|关于如何)", "", normalized)
    normalized = re.sub(r"(的方法|的技巧|是什么|有哪些)$", "", normalized)
    return normalized[:40]


def _similar(left: str, right: str) -> bool:
    if left == right:
        return True
    if len(left) < 3 or len(right) < 3:
        return False
    shorter, longer = sorted((left, right), key=len)
    if shorter in longer and len(shorter) / max(1, len(longer)) >= 0.65:
        return True
    return SequenceMatcher(None, left, right).ratio() >= 0.84


def merge_keywords(values: Iterable[str]) -> list[str]:
    result: list[str] = []
    for raw in values:
        keyword = canonical_keyword(str(raw))
        if not keyword or keyword in _COMMON:
            continue
        if any(_similar(keyword, existing) for existing in result):
            continue
        result.append(keyword)
    return result


def extract_keywords(text: str, *, limit: int = 8) -> list[str]:
    source = (text or "").strip()
    if not source:
        return []
    candidates: list[str] = []
    for word in jieba.analyse.extract_tags(source, topK=max(limit * 3, 20), withWeight=False):
        cleaned = word.strip()
        if len(cleaned) < 2 or cleaned in _COMMON or cleaned.lower() in _JUNK:
            continue
        if re.fullmatch(r"[0-9]+|[A-Za-z]{1,2}", cleaned):
            continue
        if re.fullmatch(r"[A-Za-z0-9]{6,}", cleaned) and re.search(r"[a-z]", cleaned) and re.search(r"[A-Z]", cleaned):
            continue
        if re.search(r"https?|www|b23\.tv|mp\.weixin|bilibili", cleaned, flags=re.IGNORECASE):
            continue
        candidates.append(cleaned)
    for word in re.findall(r"[A-Za-z][A-Za-z0-9+#._-]{1,30}", source):
        if word.lower() in _JUNK or "." in word or "/" in word:
            continue
        if re.search(r"https?|www|b23|weixin|bilibili", word, flags=re.IGNORECASE):
            continue
        candidates.append(word)
    merged = merge_keywords(candidates)
    return merged[: max(1, min(limit, 20))]


def keyword_text(values: Iterable[str]) -> str:
    return ", ".join(merge_keywords(values))
