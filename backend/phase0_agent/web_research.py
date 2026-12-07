from __future__ import annotations

import html
import ipaddress
import json
import os
import re
import socket
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from html.parser import HTMLParser
from typing import Any


USER_AGENT = "Personal-AI-OS/1.0 (+research)"


@dataclass(frozen=True)
class ExternalDocument:
    title: str
    url: str
    text: str
    snippet: str = ""


class _TextExtractor(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self._skip = 0
        self._title: list[str] = []
        self._body: list[str] = []
        self._in_title = False

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        del attrs
        tag = tag.lower()
        if tag in {"script", "style", "noscript", "svg", "nav", "footer"}:
            self._skip += 1
        elif tag == "title":
            self._in_title = True
        elif tag in {"p", "div", "section", "article", "h1", "h2", "h3", "li", "br"}:
            self._body.append("\n")

    def handle_endtag(self, tag: str) -> None:
        tag = tag.lower()
        if tag in {"script", "style", "noscript", "svg", "nav", "footer"} and self._skip:
            self._skip -= 1
        elif tag == "title":
            self._in_title = False
        elif tag in {"p", "div", "section", "article", "h1", "h2", "h3", "li"}:
            self._body.append("\n")

    def handle_data(self, data: str) -> None:
        if self._in_title:
            self._title.append(data)
        elif not self._skip:
            self._body.append(data)

    @property
    def title(self) -> str:
        return _clean_text(" ".join(self._title))

    @property
    def text(self) -> str:
        return _clean_text(" ".join(self._body))


def _clean_text(value: str) -> str:
    value = html.unescape(value).replace("\u00a0", " ").replace("\u200b", "")
    value = re.sub(r"[\t\r\f\v]+", " ", value)
    value = re.sub(r" *\n *", "\n", value)
    value = re.sub(r"\n{3,}", "\n\n", value)
    value = re.sub(r"[ ]{2,}", " ", value)
    return value.strip()


def _validate_public_url(url: str) -> str:
    parsed = urllib.parse.urlparse(url)
    if parsed.scheme not in {"http", "https"} or not parsed.hostname:
        raise ValueError("Only public http/https URLs are supported")
    host = parsed.hostname.strip().lower()
    if host in {"localhost", "localhost.localdomain"} or host.endswith(".local"):
        raise ValueError("Private research URLs are not allowed")
    infos = socket.getaddrinfo(host, parsed.port or (443 if parsed.scheme == "https" else 80), type=socket.SOCK_STREAM)
    for info in infos:
        address = ipaddress.ip_address(info[4][0])
        if not address.is_global:
            raise ValueError("Private research URLs are not allowed")
    return urllib.parse.urlunparse(parsed._replace(fragment=""))


def fetch_url(url: str, *, timeout: float = 20.0, max_bytes: int = 2_000_000) -> ExternalDocument:
    safe_url = _validate_public_url(url)
    request = urllib.request.Request(safe_url, headers={"User-Agent": USER_AGENT, "Accept": "text/html,application/xhtml+xml,text/plain"})
    with urllib.request.urlopen(request, timeout=timeout) as response:
        raw = response.read(max_bytes + 1)
        if len(raw) > max_bytes:
            raw = raw[:max_bytes]
        content_type = response.headers.get_content_type()
        charset = response.headers.get_content_charset() or "utf-8"
        final_url = response.geturl()
    text = raw.decode(charset, errors="replace")
    if content_type in {"text/html", "application/xhtml+xml"}:
        parser = _TextExtractor()
        parser.feed(text)
        title = parser.title or urllib.parse.urlparse(final_url).netloc
        body = parser.text
    else:
        title = urllib.parse.urlparse(final_url).path.rsplit("/", 1)[-1] or final_url
        body = _clean_text(text)
    if len(body) < 80:
        raise ValueError(f"Fetched page has too little readable text: {final_url}")
    return ExternalDocument(title=title[:300], url=final_url, text=body[:120_000], snippet=body[:500])


class SearchProvider:
    def search(self, query: str, *, limit: int = 5) -> list[ExternalDocument]:
        raise NotImplementedError


class TavilySearchProvider(SearchProvider):
    def __init__(self, api_key: str) -> None:
        self._api_key = api_key

    def search(self, query: str, *, limit: int = 5) -> list[ExternalDocument]:
        payload = json.dumps({"query": query, "max_results": max(1, min(limit, 10)), "search_depth": "advanced", "include_raw_content": True}, ensure_ascii=False).encode("utf-8")
        request = urllib.request.Request("https://api.tavily.com/search", data=payload, headers={"Content-Type": "application/json", "User-Agent": USER_AGENT}, method="POST")
        with urllib.request.urlopen(request, timeout=30) as response:
            value = json.loads(response.read().decode("utf-8", errors="replace"))
        results: list[ExternalDocument] = []
        for item in value.get("results", []) if isinstance(value, dict) else []:
            if not isinstance(item, dict) or not item.get("url"):
                continue
            content = str(item.get("raw_content") or item.get("content") or "").strip()
            results.append(ExternalDocument(title=str(item.get("title") or item["url"])[:300], url=str(item["url"]), text=content[:120_000], snippet=str(item.get("content") or content[:500])[:1000]))
        return results[:limit]


class BraveSearchProvider(SearchProvider):
    def __init__(self, api_key: str) -> None:
        self._api_key = api_key

    def search(self, query: str, *, limit: int = 5) -> list[ExternalDocument]:
        params = urllib.parse.urlencode({"q": query, "count": max(1, min(limit, 10)), "text_decorations": "false"})
        request = urllib.request.Request("https://api.search.brave.com/res/v1/web/search?" + params, headers={"Accept": "application/json", "X-Subscription-Token": self._api_key, "User-Agent": USER_AGENT})
        with urllib.request.urlopen(request, timeout=30) as response:
            value = json.loads(response.read().decode("utf-8", errors="replace"))
        results: list[ExternalDocument] = []
        for item in (value.get("web", {}) if isinstance(value, dict) else {}).get("results", []):
            if not isinstance(item, dict) or not item.get("url"):
                continue
            results.append(ExternalDocument(title=str(item.get("title") or item["url"])[:300], url=str(item["url"]), text=str(item.get("description") or "")[:120_000], snippet=str(item.get("description") or "")[:1000]))
        return results[:limit]


class ResearchCollector:
    def __init__(self, provider: SearchProvider | None = None) -> None:
        self._provider = provider

    @classmethod
    def from_env(cls) -> "ResearchCollector":
        tavily = os.environ.get("TAVILY_API_KEY", "").strip()
        brave = os.environ.get("BRAVE_SEARCH_API_KEY", "").strip()
        if tavily:
            return cls(TavilySearchProvider(tavily))
        if brave:
            return cls(BraveSearchProvider(brave))
        return cls()

    @property
    def search_enabled(self) -> bool:
        return self._provider is not None

    def collect(self, query: str, *, urls: tuple[str, ...] | list[str] = (), limit: int = 5) -> list[ExternalDocument]:
        documents: list[ExternalDocument] = []
        seen: set[str] = set()
        for url in urls:
            try:
                document = fetch_url(url)
            except (OSError, ValueError, urllib.error.URLError):
                continue
            if document.url not in seen:
                documents.append(document)
                seen.add(document.url)
            if len(documents) >= limit:
                return documents
        if self._provider is None or len(documents) >= limit:
            return documents
        try:
            candidates = self._provider.search(query, limit=limit - len(documents))
        except (OSError, ValueError, urllib.error.URLError, json.JSONDecodeError):
            return documents
        for candidate in candidates:
            if candidate.url in seen:
                continue
            text = candidate.text.strip()
            if len(text) < 120:
                try:
                    text = fetch_url(candidate.url).text
                except (OSError, ValueError, urllib.error.URLError):
                    text = candidate.text
            documents.append(ExternalDocument(title=candidate.title, url=candidate.url, text=text, snippet=candidate.snippet))
            seen.add(candidate.url)
            if len(documents) >= limit:
                break
        return documents
