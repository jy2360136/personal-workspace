from __future__ import annotations

import html
import json
import re
import urllib.request
from dataclasses import dataclass
from datetime import datetime
from typing import Any
from urllib.parse import urlparse

import trafilatura

from .agent_jobs import SHANGHAI
from .web_research import _validate_public_url


@dataclass(frozen=True)
class ArticleDocument:
    url: str
    title: str
    text: str
    author: str = ""
    published_at: str = ""
    site: str = ""
    excerpt: str = ""


class ArticleExtractor:
    USER_AGENT = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/131 Safari/537.36"

    def extract(self, url: str, *, timeout: float = 30.0) -> ArticleDocument:
        safe_url = _validate_public_url(url.strip())
        headers = {
            "User-Agent": self.USER_AGENT,
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,text/plain;q=0.8,*/*;q=0.5",
            "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.7",
        }
        if self._is_wechat(safe_url):
            headers["Referer"] = "https://mp.weixin.qq.com/"
        request = urllib.request.Request(safe_url, headers=headers)
        with urllib.request.urlopen(request, timeout=timeout) as response:
            raw = response.read(8_000_000)
            charset = response.headers.get_content_charset() or "utf-8"
            final_url = response.geturl()
        page = raw.decode(charset, errors="replace")
        extracted = trafilatura.extract(
            page,
            output_format="json",
            with_metadata=True,
            include_comments=False,
            include_tables=False,
            favor_precision=True,
        )
        payload: dict[str, Any] = {}
        if extracted:
            try:
                value = json.loads(extracted)
                payload = value if isinstance(value, dict) else {}
            except json.JSONDecodeError:
                payload = {}
        title = str(payload.get("title") or self._html_title(page) or urlparse(final_url).netloc).strip()
        text = str(payload.get("text") or "").strip()
        if self._looks_blocked(title, text):
            raise ValueError("文章页面要求登录、验证码或环境验证，暂时无法抽取正文")
        if len(text) < 120:
            raise ValueError("未能从文章中提取到足够的正文内容")
        published = str(payload.get("date") or "").strip()
        if published:
            try:
                published = datetime.fromisoformat(published).strftime("%Y-%m-%d")
            except ValueError:
                pass
        return ArticleDocument(
            url=final_url,
            title=html.unescape(title)[:300],
            text=text[:300_000],
            author=str(payload.get("author") or "").strip()[:200],
            published_at=published,
            site="微信公众号" if self._is_wechat(final_url) else str(payload.get("hostname") or urlparse(final_url).netloc),
            excerpt=str(payload.get("excerpt") or text[:500]).strip()[:1000],
        )

    @staticmethod
    def _is_wechat(url: str) -> bool:
        return urlparse(url).hostname == "mp.weixin.qq.com"

    @staticmethod
    def _html_title(page: str) -> str:
        match = re.search(r"<title[^>]*>(.*?)</title>", page, flags=re.IGNORECASE | re.DOTALL)
        return re.sub(r"\s+", " ", html.unescape(match.group(1))).strip() if match else ""

    @staticmethod
    def _looks_blocked(title: str, text: str) -> bool:
        combined = f"{title}\n{text[:500]}"
        markers = ("环境异常", "访问过于频繁", "请完成验证", "verify you are human", "captcha")
        return any(marker in combined.lower() for marker in markers)
