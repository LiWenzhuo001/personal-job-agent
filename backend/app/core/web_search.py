"""Minimal async web search used as a no-key fallback.

DuckDuckGo HTML is the primary source and Bing RSS is the secondary source. Both
are parsed with the standard library, so deployment needs no extra dependency.
"""
import asyncio
import html
import re
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from urllib.parse import parse_qs, unquote, urlencode, urlparse
from urllib.request import Request, build_opener

from app.config import settings
from app.core.logging_config import get_logger

log = get_logger("web_search")


@dataclass(frozen=True)
class WebSearchResult:
    title: str
    url: str
    snippet: str


def _strip_html(value: str) -> str:
    value = re.sub(r"<[^>]+>", " ", value)
    return re.sub(r"\s+", " ", html.unescape(value)).strip()


def _unwrap_duckduckgo_url(url: str) -> str:
    decoded = html.unescape(url)
    parsed = urlparse(decoded)
    if "duckduckgo.com" in parsed.netloc and parsed.path.startswith("/l/"):
        target = parse_qs(parsed.query).get("uddg", [""])[0]
        return unquote(target) or decoded
    return decoded


def _parse_results(page: str, limit: int) -> list[WebSearchResult]:
    link_pattern = re.compile(
        r'<a[^>]+class="[^"]*result__a[^"]*"[^>]+href="([^"]+)"[^>]*>(.*?)</a>',
        flags=re.IGNORECASE | re.DOTALL,
    )
    snippet_pattern = re.compile(
        r'<(?:a|div)[^>]+class="[^"]*result__snippet[^"]*"[^>]*>(.*?)</(?:a|div)>',
        flags=re.IGNORECASE | re.DOTALL,
    )
    links = link_pattern.findall(page)
    snippets = snippet_pattern.findall(page)
    results: list[WebSearchResult] = []
    for index, (url, title) in enumerate(links[:limit]):
        clean_url = _unwrap_duckduckgo_url(url)
        if not clean_url.startswith(("http://", "https://")):
            continue
        snippet = _strip_html(snippets[index]) if index < len(snippets) else ""
        results.append(WebSearchResult(
            title=_strip_html(title),
            url=clean_url,
            snippet=snippet,
        ))
    return results


def _open_url(url: str) -> bytes:
    request = Request(
        url,
        headers={
            "User-Agent": "Mozilla/5.0 (compatible; JobAgent/1.0; +local-rag-assistant)",
            "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.7",
        },
    )
    with build_opener().open(request, timeout=settings.web_search_timeout) as response:
        return response.read()


def _parse_bing_rss(payload: bytes, limit: int) -> list[WebSearchResult]:
    root = ET.fromstring(payload)
    results: list[WebSearchResult] = []
    for item in root.findall("./channel/item")[:limit]:
        title = _strip_html(item.findtext("title", default=""))
        url = item.findtext("link", default="").strip()
        snippet = _strip_html(item.findtext("description", default=""))
        if title and url.startswith(("http://", "https://")):
            results.append(WebSearchResult(title=title, url=url, snippet=snippet))
    return results


def _search_sync(query: str, limit: int) -> list[WebSearchResult]:
    duck_url = "https://html.duckduckgo.com/html/?" + urlencode({"q": query})
    try:
        duck_page = _open_url(duck_url).decode("utf-8", errors="replace")
        results = _parse_results(duck_page, limit)
        if results:
            return results
    except Exception as exc:  # noqa: BLE001
        log.warning("web_search.duckduckgo_failed", error=str(exc))

    bing_url = "https://www.bing.com/search?" + urlencode({"q": query, "format": "rss"})
    return _parse_bing_rss(_open_url(bing_url), limit)


async def search_web(query: str, limit: int | None = None) -> list[WebSearchResult]:
    """Search the web without blocking the event loop.

    Raises the underlying network error so callers can emit a truthful tool status
    and fall back to the knowledge-base path.
    """
    result_limit = max(1, min(limit or settings.web_search_max_results, 10))
    try:
        return await asyncio.wait_for(
            asyncio.to_thread(_search_sync, query.strip(), result_limit),
            timeout=settings.web_search_timeout + 1,
        )
    except Exception as exc:  # noqa: BLE001
        log.warning("web_search.failed", error=str(exc))
        raise


def format_web_context(results: list[WebSearchResult]) -> str:
    if not results:
        return "(no web search results)"
    return "\n\n".join(
        f"[{index}] {item.title}\nURL: {item.url}\nSnippet: {item.snippet}"
        for index, item in enumerate(results, start=1)
    )
