"""Tier 0 web tools backed by a local SearXNG instance."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
import hashlib
import json
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

from jarvis.core.config import WebSettings, load_web_settings
from jarvis.core.permissions import PermissionManager, PermissionTier, requires_permission


class WebToolError(RuntimeError):
    """A clear error from local search or page extraction."""


def _require_http_url(url: str) -> None:
    if urlparse(url).scheme not in {"http", "https"}:
        raise WebToolError("fetch_page accepts only http:// and https:// URLs.")


@requires_permission(
    tier=PermissionTier.READ_ONLY,
    description=lambda values: f"I want to search the web for: {values['query']}",
)
def web_search(
    query: str,
    *,
    permission_manager: PermissionManager,
    settings: WebSettings | None = None,
) -> list[dict[str, str]]:
    """Search the local SearXNG endpoint and return concise result metadata."""
    if not query.strip():
        raise WebToolError("Search query cannot be empty.")
    active_settings = settings or load_web_settings()
    try:
        import requests

        response = requests.get(
            f"{active_settings.searxng_url}/search",
            params={"q": query, "format": "json"},
            timeout=20,
        )
        response.raise_for_status()
        raw_results = response.json().get("results", [])
    except Exception as exc:
        raise WebToolError(
            "Cannot reach SearXNG. Start the local Docker service and check search.searxng_url."
        ) from exc

    return [
        {
            "title": str(result.get("title", "Untitled")),
            "url": str(result.get("url", "")),
            "snippet": str(result.get("content", "")),
        }
        for result in raw_results[: active_settings.max_results]
        if result.get("url")
    ]


def _cache_file(url: str, cache_directory: Path) -> Path:
    return cache_directory / f"{hashlib.sha256(url.encode()).hexdigest()}.json"


def _read_cache(url: str, settings: WebSettings) -> dict[str, str] | None:
    path = _cache_file(url, settings.page_cache_path)
    try:
        cached = json.loads(path.read_text(encoding="utf-8"))
        cached_at = datetime.fromisoformat(cached["cached_at"])
        if datetime.now(timezone.utc) - cached_at <= timedelta(hours=settings.fetch_cache_hours):
            return cached["page"]
    except (OSError, KeyError, ValueError, json.JSONDecodeError):
        return None
    return None


def _write_cache(url: str, page: dict[str, str], settings: WebSettings) -> None:
    settings.page_cache_path.mkdir(parents=True, exist_ok=True)
    payload = {"cached_at": datetime.now(timezone.utc).isoformat(), "page": page}
    _cache_file(url, settings.page_cache_path).write_text(json.dumps(payload), encoding="utf-8")


def _readable_text(html: str, url: str) -> dict[str, str]:
    try:
        from bs4 import BeautifulSoup
    except ImportError as exc:
        raise WebToolError("BeautifulSoup is missing. Run: pip install -r requirements.txt") from exc

    soup = BeautifulSoup(html, "html.parser")
    for element in soup(["script", "style", "noscript", "svg", "nav", "footer", "header", "aside", "form"]):
        element.decompose()
    title = soup.title.get_text(" ", strip=True) if soup.title else url
    root = soup.find("article") or soup.find("main") or soup.body or soup
    text = " ".join(root.stripped_strings)
    return {"url": url, "title": title, "text": text[:12000]}


def _fetch_with_playwright(url: str) -> dict[str, str]:
    try:
        from playwright.sync_api import sync_playwright
    except ImportError as exc:
        raise WebToolError(
            "Playwright is missing. Run: pip install -r requirements.txt && playwright install chromium"
        ) from exc
    try:
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(headless=True)
            page = browser.new_page()
            page.goto(url, wait_until="networkidle", timeout=30_000)
            html = page.content()
            browser.close()
    except Exception as exc:
        raise WebToolError("Could not render this JavaScript-heavy page with Playwright.") from exc
    return _readable_text(html, url)


@requires_permission(
    tier=PermissionTier.READ_ONLY,
    description=lambda values: f"I want to read this web page: {values['url']}",
)
def fetch_page(
    url: str,
    *,
    permission_manager: PermissionManager,
    settings: WebSettings | None = None,
) -> dict[str, str]:
    """Fetch a page as readable text, using a local cache and JS fallback."""
    _require_http_url(url)
    active_settings = settings or load_web_settings()
    cached = _read_cache(url, active_settings)
    if cached:
        return {**cached, "source": "cache"}

    try:
        import requests

        response = requests.get(
            url,
            timeout=20,
            headers={"User-Agent": "LocalJarvis/0.1 (+personal local assistant)"},
        )
        response.raise_for_status()
        page = _readable_text(response.text, url)
    except WebToolError:
        raise
    except Exception as exc:
        raise WebToolError(f"Could not fetch {url}: {exc}") from exc

    if len(page["text"]) < 400:
        page = _fetch_with_playwright(url)
        source = "playwright"
    else:
        source = "requests"
    _write_cache(url, page, active_settings)
    return {**page, "source": source}
