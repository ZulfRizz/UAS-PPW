"""Tests for crawler.parser, crawler.fetcher._validate_response, crawler.engine."""
import socket

import pytest

from crawler.engine import crawl
from crawler.fetcher import (
    FetchHttpError,
    FetchNonHtmlError,
    FetchTooLargeError,
    _validate_response,
)
from crawler.parser import extract_links, extract_title


class FakeResponse:
    """Minimal stand-in for requests.Response."""

    def __init__(self, status_code=200, headers=None, content=b"<html></html>", url="https://trunojoyo.ac.id/"):
        self.status_code = status_code
        self.headers = headers if headers is not None else {"Content-Type": "text/html; charset=utf-8"}
        self.content = content
        self.url = url


class TestValidateResponse:
    """Response validation: status, content type, size."""

    def test_html_accepted(self):
        _validate_response(FakeResponse())  # tidak raise

    def test_http_error_raises(self):
        with pytest.raises(FetchHttpError):
            _validate_response(FakeResponse(status_code=404))

    def test_non_html_rejected(self):
        with pytest.raises(FetchNonHtmlError):
            _validate_response(FakeResponse(headers={"Content-Type": "application/pdf"}))

    def test_oversized_response_rejected(self, monkeypatch):
        monkeypatch.setattr("crawler.fetcher.MAX_RESPONSE_BYTES", 10)
        with pytest.raises(FetchTooLargeError):
            _validate_response(FakeResponse(content=b"x" * 11))


class TestParser:
    """HTML parsing."""

    def test_extract_links_internal_only(self):
        html = """
        <html><body>
            <a href="/page1">Page 1</a>
            <a href="https://trunojoyo.ac.id/page2">Page 2</a>
            <a href="https://google.com">External</a>
        </body></html>
        """
        links = extract_links(html, "https://trunojoyo.ac.id/")
        assert "https://trunojoyo.ac.id/page1" in links
        assert "https://trunojoyo.ac.id/page2" in links
        assert all("google.com" not in link for link in links)

    def test_extract_links_skips_pseudo_schemes(self):
        html = """<html><body>
            <a href="#top">Top</a>
            <a href="javascript:void(0)">JS</a>
            <a href="mailto:info@trunojoyo.ac.id">Mail</a>
            <a href="">Empty</a>
            <a>No href</a>
        </body></html>"""
        assert extract_links(html, "https://trunojoyo.ac.id/") == set()

    def test_extract_links_returns_set(self):
        html = '<html><body><a href="/a">A</a><a href="/a">A again</a></body></html>'
        links = extract_links(html, "https://trunojoyo.ac.id/")
        assert links == {"https://trunojoyo.ac.id/a"}

    def test_extract_title(self):
        assert extract_title("<html><head><title>Test Page</title></head></html>") == "Test Page"

    def test_extract_title_missing(self):
        assert extract_title("<html><body>No title</body></html>") == ""


class TestEngine:
    """BFS engine with fetch/parse mocked out (no network)."""

    @pytest.fixture(autouse=True)
    def _stub_dns(self, monkeypatch):
        monkeypatch.setattr(socket, "gethostbyname", lambda host: "103.10.10.10")

    def test_crawl_single_page(self, monkeypatch):
        monkeypatch.setattr("crawler.engine.fetch_html", lambda url: "<html><body>Content</body></html>")
        monkeypatch.setattr("crawler.engine.extract_links", lambda html, url: set())

        result = crawl(seeds=["https://trunojoyo.ac.id/"], max_pages=1, max_depth=0, delay=0)

        assert result.fetched_count == 1
        assert len(result.visited) == 1
        assert result.failed_count == 0

    def test_crawl_respects_max_pages(self, monkeypatch):
        monkeypatch.setattr("crawler.engine.fetch_html", lambda url: "<html><body>x</body></html>")
        monkeypatch.setattr(
            "crawler.engine.extract_links",
            lambda html, url: {"https://trunojoyo.ac.id/p1", "https://trunojoyo.ac.id/p2"},
        )

        result = crawl(seeds=["https://trunojoyo.ac.id/"], max_pages=1, max_depth=2, delay=0)

        assert len(result.visited) <= 1

    def test_crawl_depth_zero_does_not_follow_links(self, monkeypatch):
        monkeypatch.setattr("crawler.engine.fetch_html", lambda url: "<html><body>x</body></html>")
        monkeypatch.setattr("crawler.engine.extract_links", lambda html, url: {"https://trunojoyo.ac.id/p1"})

        result = crawl(seeds=["https://trunojoyo.ac.id/"], max_pages=10, max_depth=0, delay=0)

        assert len(result.visited) == 1

    def test_crawl_records_failed_fetch(self, monkeypatch):
        def boom(url):
            raise FetchHttpError(404, url)

        monkeypatch.setattr("crawler.engine.fetch_html", boom)

        result = crawl(seeds=["https://trunojoyo.ac.id/missing"], max_pages=1, max_depth=0, delay=0)

        assert result.failed_count >= 1

    def test_crawl_invalid_seed_skipped(self, monkeypatch):
        calls = []
        monkeypatch.setattr("crawler.engine.fetch_html", lambda url: calls.append(url) or "<html></html>")

        result = crawl(seeds=["https://google.com/"], max_pages=10, max_depth=1, delay=0)

        assert result.fetched_count == 0
        assert calls == []
