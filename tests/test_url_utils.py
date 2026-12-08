"""Tests for crawler.url_utils (normalization, resolution, safety)."""
from crawler.url_utils import (
    get_extension,
    is_internal_url,
    is_safe_url,
    normalize_trailing_slash,
    normalize_url,
    resolve_url,
)


class TestNormalizeUrl:
    """Test URL normalization."""

    def test_removes_fragment(self):
        assert normalize_url("https://trunojoyo.ac.id/page#section") == "https://trunojoyo.ac.id/page"

    def test_lowercases_hostname(self):
        assert normalize_url("https://TRUNOJOYO.AC.ID/Prodi") == "https://trunojoyo.ac.id/Prodi"

    def test_removes_tracking_params(self):
        assert normalize_url("https://trunojoyo.ac.id/page?utm_source=twitter&id=123") == "https://trunojoyo.ac.id/page?id=123"

    def test_preserves_content_params(self):
        assert normalize_url("https://trunojoyo.ac.id/search?q=test") == "https://trunojoyo.ac.id/search?q=test"

    def test_preserves_path(self):
        assert normalize_url("https://trunojoyo.ac.id/a/b/c.html") == "https://trunojoyo.ac.id/a/b/c.html"

    def test_rejects_non_http_scheme(self):
        assert normalize_url("mailto:info@trunojoyo.ac.id") is None
        assert normalize_url("ftp://trunojoyo.ac.id/file") is None

    def test_rejects_non_html_extension(self):
        assert normalize_url("https://trunojoyo.ac.id/dokumen.pdf") is None
        assert normalize_url("https://trunojoyo.ac.id/gambar.png") is None

    def test_rejects_url_with_credentials(self):
        assert normalize_url("https://user:pass@trunojoyo.ac.id/") is None

    def test_resolves_relative_against_base(self):
        assert normalize_url("../prodi", base_url="https://trunojoyo.ac.id/berita/") == "https://trunojoyo.ac.id/prodi"

    def test_root_path_keeps_slash(self):
        assert normalize_url("https://trunojoyo.ac.id") == "https://trunojoyo.ac.id/"


class TestResolveUrl:
    """Test relative URL resolution."""

    def test_absolute_target_unchanged(self):
        assert resolve_url("https://trunojoyo.ac.id/a", "https://trunojoyo.ac.id/b/") == "https://trunojoyo.ac.id/a"

    def test_relative_target_resolved(self):
        assert resolve_url("sub/hal", "https://trunojoyo.ac.id/berita/") == "https://trunojoyo.ac.id/berita/sub/hal"


class TestDomainChecks:
    """Test internal/safe URL detection (allowed domain = trunojoyo.ac.id)."""

    def test_internal_url_accepted(self):
        assert is_internal_url("https://trunojoyo.ac.id/page") is True
        assert is_internal_url("https://sub.trunojoyo.ac.id/page") is True

    def test_external_url_rejected(self):
        assert is_internal_url("https://google.com/page") is False
        assert is_internal_url("https://trunojoyo.ac.id.evil.com/") is False

    def test_safe_url_rejects_private_host(self):
        assert is_safe_url("http://127.0.0.1/") is False
        assert is_safe_url("http://localhost/") is False

    def test_safe_url_accepts_public_allowed_host(self):
        assert is_safe_url("https://trunojoyo.ac.id/") is True


class TestHelpers:
    """Test extension and trailing-slash helpers."""

    def test_get_extension(self):
        assert get_extension("https://trunojoyo.ac.id/file.PDF") == "pdf"
        assert get_extension("https://trunojoyo.ac.id/berita") == ""

    def test_normalize_trailing_slash(self):
        assert normalize_trailing_slash("https://trunojoyo.ac.id/") == "https://trunojoyo.ac.id/"
        assert normalize_trailing_slash("https://trunojoyo.ac.id/berita/") == "https://trunojoyo.ac.id/berita"
