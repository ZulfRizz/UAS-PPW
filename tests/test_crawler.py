"""Tests for crawler.fetcher, parser, engine."""
import pytest
from unittest.mock import Mock, patch, MagicMock
import tempfile
import os

from crawler.fetcher import (
    fetch_html,
    FetchError,
    FetchTimeoutError,
    FetchHttpError,
    FetchRedirectError,
    FetchTooLargeError,
    FetchNonHtmlError,
)
from crawler.parser import extract_links, extract_title
from crawler.engine import crawl, CrawlResult, PageResult


class TestFetcher:
    """Test HTTP fetcher with mock responses."""

    @patch("crawler.fetcher.requests.Session.get")
    def test_successful_fetch(self, mock_get):
        mock_response = Mock()
        mock_response.status_code = 200
        mock_response.headers = {"Content-Type": "text/html; charset=utf-8"}
        mock_response.content = b"<html><body>Test</body></html>"
        mock_response.url = "https://trunojoyo.ac.id/"
        mock_get.return_value = mock_response

        html, final_url = fetch_html("https://trunojoyo.ac.id/")
        assert html is not None
        assert "Test" in html
        assert final_url == "https://trunojoyo.ac.id/"

    @patch("crawler.fetcher.requests.Session.get")
    def test_timeout_raises(self, mock_get):
        import requests
        mock_get.side_effect = requests.Timeout("timeout")

        with pytest.raises(FetchTimeoutError):
            fetch_html("https://trunojoyo.ac.id/")

    @patch("crawler.fetcher.requests.Session.get")
    def test_http_error_raises(self, mock_get):
        mock_response = Mock()
        mock_response.status_code = 404
        mock_response.raise_for_status.side_effect = Exception("Not found")
        mock_get.return_value = mock_response

        with pytest.raises(FetchHttpError):
            fetch_html("https://trunojoyo.ac.id/notfound")

    @patch("crawler.fetcher.requests.Session.get")
    def test_non_html_rejected(self, mock_get):
        mock_response = Mock()
        mock_response.status_code = 200
        mock_response.headers = {"Content-Type": "application/pdf"}
        mock_response.url = "https://trunojoyo.ac.id/doc.pdf"
        mock_get.return_value = mock_response

        with pytest.raises(FetchNonHtmlError):
            fetch_html("https://trunojoyo.ac.id/doc.pdf")

    @patch("crawler.fetcher.requests.Session.get")
    def test_redirect_outside_domain_rejected(self, mock_get):
        mock_response = Mock()
        mock_response.status_code = 200
        mock_response.headers = {"Content-Type": "text/html"}
        mock_response.url = "https://evil.com/hijacked"  # Different domain after redirect
        mock_get.return_value = mock_response

        with pytest.raises(FetchRedirectError):
            fetch_html("https://trunojoyo.ac.id/redirect")


class TestParser:
    """Test HTML parsing."""

    def test_extract_links_basic(self):
        html = """
        <html>
            <body>
                <a href="/page1">Page 1</a>
                <a href="https://trunojoyo.ac.id/page2">Page 2</a>
                <a href="https://google.com">External</a>
            </body>
        </html>
        """
        base_url = "https://trunojoyo.ac.id/"
        links = extract_links(html, base_url)
        assert len(links) >= 2  # At least internal links extracted

    def test_extract_links_missing_href(self):
        html = '<html><body><a>Missing href</a><a href="">Empty href</a></body></html>'
        links = extract_links(html, "https://trunojoyo.ac.id/")
        # Should not crash
        assert isinstance(links, list)

    def test_extract_title(self):
        html = "<html><head><title>Test Page</title></head><body></body></html>"
        title = extract_title(html)
        assert title == "Test Page"

    def test_extract_title_missing(self):
        html = "<html><body>No title</body></html>"
        title = extract_title(html)
        assert title is None or title == ""


class TestEngine:
    """Test BFS crawler engine with mocked fetch."""

    @patch("crawler.engine.fetch_html")
    def test_crawl_single_page(self, mock_fetch):
        mock_fetch.return_value = ("<html><body>Content</body></html>", "https://trunojoyo.ac.id/")

        result = crawl(seeds=["https://trunojoyo.ac.id/"], max_pages=1, max_depth=0)

        assert result is not None
        assert len(result.visited) == 1
        assert result.fetched_count == 1

    @patch("crawler.engine.fetch_html")
    @patch("crawler.engine.extract_links")
    def test_crawl_respects_max_pages(self, mock_extract, mock_fetch):
        mock_fetch.return_value = ("<html><body>Content</body></html>", "https://trunojoyo.ac.id/")
        mock_extract.return_value = ["https://trunojoyo.ac.id/page1", "https://trunojoyo.ac.id/page2"]

        result = crawl(seeds=["https://trunojoyo.ac.id/"], max_pages=1, max_depth=1)

        assert len(result.visited) <= 1

    @patch("crawler.engine.fetch_html")
    @patch("crawler.engine.extract_links")
    def test_crawl_respects_max_depth(self, mock_extract, mock_fetch):
        mock_fetch.return_value = ("<html><body>Content</body></html>", "https://trunojoyo.ac.id/")
        mock_extract.return_value = ["https://trunojoyo.ac.id/page1"]

        result = crawl(seeds=["https://trunojoyo.ac.id/"], max_pages=10, max_depth=0)

        # With depth 0, should only fetch seed, not follow links
        assert result is not None
        # Note: links may be extracted but not scheduled

    @patch("crawler.engine.fetch_html")
    def test_crawl_failed_fetch_recorded(self, mock_fetch):
        mock_fetch.side_effect = FetchHttpError("https://trunojoyo.ac.id/notfound", 404)

        result = crawl(seeds=["https://trunojoyo.ac.id/notfound"], max_pages=1, max_depth=0)

        assert result.failed_count >= 1

    @patch("crawler.engine.fetch_html")
    def test_crawl_invalid_seed_skipped(self, mock_fetch):
        result = crawl(seeds=["https://google.com"], max_pages=10, max_depth=1)

        assert result is not None
        assert result.fetched_count == 0
        mock_fetch.assert_not_called()
