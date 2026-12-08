"""Tests for crawler.url_utils module."""
import pytest

from crawler.url_utils import (
    normalize_url,
    resolve_relative_urls,
    extract_domain,
    is_internal_url,
    remove_tracking_params,
)


class TestNormalizeUrl:
    """Test URL normalization."""

    def test_removes_fragment(self):
        assert normalize_url("https://trunojoyo.ac.id/page#section") == "https://trunojoyo.ac.id/page"

    def test_removes_trailing_slash_consistently(self):
        # Should add or remove trailing slash based on config
        url1 = normalize_url("https://trunojoyo.ac.id/page/")
        url2 = normalize_url("https://trunojoyo.ac.id/page")
        assert url1 == url2

    def test_removes_tracking_params(self):
        assert normalize_url("https://trunojoyo.ac.id/page?utm_source=twitter&id=123") == "https://trunojoyo.ac.id/page?id=123"

    def test_preserves_content_params(self):
        assert normalize_url("https://trunojoyo.ac.id/search?q=test") == "https://trunojoyo.ac.id/search?q=test"

    def test_preserves_path(self):
        assert normalize_url("https://trunojoyo.ac.id/a/b/c.html") == "https://trunojoyo.ac.id/a/b/c.html"


class TestResolveRelativeUrls:
    """Test relative URL resolution."""

    def test_relative_path(self):
        base = "https://trunojoyo.ac.id/dir/page.html"
        resolved = resolve_relative_urls(base, ["../other.html", "./sub.html", "/root"])
        assert "https://trunojoyo.ac.id/other.html" in resolved
        assert "https://trunojoyo.ac.id/dir/sub.html" in resolved
        assert "https://trunojoyo.ac.id/root" in resolved

    def test_absolute_url_unchanged(self):
        base = "https://trunojoyo.ac.id/"
        resolved = resolve_relative_urls(base, ["https://example.com/page"])
        assert "https://example.com/page" in resolved

    def test_empty_list(self):
        assert resolve_relative_urls("https://trunojoyo.ac.id/", []) == []


class TestExtractDomain:
    """Test domain extraction from URL."""

    def test_simple_domain(self):
        assert extract_domain("https://trunojoyo.ac.id/page") == "trunojoyo.ac.id"

    def test_subdomain(self):
        assert extract_domain("https://www.trunojoyo.ac.id/page") == "www.trunojoyo.ac.id"

    def test_with_port(self):
        assert extract_domain("https://trunojoyo.ac.id:443/page") == "trunojoyo.ac.id"

    def test_invalid_url(self):
        assert extract_domain("not-a-url") is None


class TestIsInternalUrl:
    """Test internal URL detection."""

    def test_internal_url_accepted(self):
        assert is_internal_url("https://trunojoyo.ac.id/page", "trunojoyo.ac.id") is True
        assert is_internal_url("https://sub.trunojoyo.ac.id/page", "trunojoyo.ac.id") is True

    def test_external_url_rejected(self):
        assert is_internal_url("https://google.com/page", "trunojoyo.ac.id") is False

    def test_different_scheme_same_domain(self):
        assert is_internal_url("http://trunojoyo.ac.id/page", "trunojoyo.ac.id") is True


class TestRemoveTrackingParams:
    """Test tracking parameter removal."""

    def test_removes_utm_params(self):
        url = "https://trunojoyo.ac.id/page?utm_source=twitter&utm_medium=social&id=123"
        cleaned = remove_tracking_params(url)
        assert "utm_" not in cleaned
        assert "id=123" in cleaned

    def test_preserves_all_if_no_tracking(self):
        url = "https://trunojoyo.ac.id/page?id=123&name=test"
        cleaned = remove_tracking_params(url)
        assert cleaned == url
