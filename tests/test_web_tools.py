import json
from datetime import datetime, timezone

from jarvis.core.config import WebSettings
from jarvis.core.permissions import PermissionManager
from jarvis.tools.web import fetch_page, web_search


def tier_zero_manager(tmp_path):
    config = tmp_path / "permissions.yaml"
    config.write_text('{"always_allow": {"apps": [], "folders": []}}')
    return PermissionManager(config, tmp_path / "audit.jsonl", lambda _: (_ for _ in ()).throw(AssertionError("Tier 0 must not prompt")))


def settings(tmp_path):
    return WebSettings("http://searx.test", 2, 12, tmp_path / "cache")


def test_web_search_returns_limited_clean_metadata(monkeypatch, tmp_path):
    class Response:
        def raise_for_status(self):
            pass

        def json(self):
            return {"results": [{"title": "One", "url": "https://one.test", "content": "first"}, {"title": "Two", "url": "https://two.test", "content": "second"}, {"title": "Three", "url": "https://three.test", "content": "third"}]}

    class Requests:
        @staticmethod
        def get(*args, **kwargs):
            return Response()

    monkeypatch.setitem(__import__("sys").modules, "requests", Requests)
    results = web_search("local assistants", permission_manager=tier_zero_manager(tmp_path), settings=settings(tmp_path))
    assert results == [{"title": "One", "url": "https://one.test", "snippet": "first"}, {"title": "Two", "url": "https://two.test", "snippet": "second"}]
    assert not (tmp_path / "audit.jsonl").exists()


def test_fetch_page_uses_fresh_cache_without_network(tmp_path):
    active_settings = settings(tmp_path)
    active_settings.page_cache_path.mkdir()
    # Name the entry exactly as the tool's URL hash so no request library is needed.
    from jarvis.tools.web import _cache_file
    _cache_file("https://example.test", active_settings.page_cache_path).write_text(json.dumps({"cached_at": datetime.now(timezone.utc).isoformat(), "page": {"url": "https://example.test", "title": "Cached", "text": "cached text"}}))
    page = fetch_page("https://example.test", permission_manager=tier_zero_manager(tmp_path), settings=active_settings)
    assert page == {"url": "https://example.test", "title": "Cached", "text": "cached text", "source": "cache"}
    assert not (tmp_path / "audit.jsonl").exists()
