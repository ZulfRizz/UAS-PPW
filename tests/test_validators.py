"""Tests for utils.validators module."""
import pytest

from utils.validators import (
    is_allowed_domain,
    is_safe_hostname,
    validate_seed_url,
    validate_crawl_params,
)


class TestIsAllowedDomain:
    """Test domain validation against trunojoyo.ac.id policy."""

    def test_exact_domain_accepted(self):
        assert is_allowed_domain("trunojoyo.ac.id") is True

    def test_valid_subdomain_accepted(self):
        assert is_allowed_domain("www.trunojoyo.ac.id") is True
        assert is_allowed_domain("library.trunojoyo.ac.id") is True
        assert is_allowed_domain("perpus.trunojoyo.ac.id") is True
        assert is_allowed_domain("a.b.c.trunojoyo.ac.id") is True

    def test_fake_similar_domain_rejected(self):
        """Prevent typosquatting and look-alike attacks."""
        assert is_allowed_domain("trunojoyo.ac.id.evil.com") is False
        assert is_allowed_domain("faketrunojoyo.ac.id") is False
        assert is_allowed_domain("trunojoyo.ac.idx") is False
        assert is_allowed_domain("trunojoyo.com") is False

    def test_external_domain_rejected(self):
        assert is_allowed_domain("google.com") is False
        assert is_allowed_domain("wikipedia.org") is False
        assert is_allowed_domain("example.com") is False

    def test_empty_or_invalid_hostname(self):
        assert is_allowed_domain("") is False
        assert is_allowed_domain(" ") is False
        assert is_allowed_domain("not a hostname") is False


class TestIsSafeHostname:
    """Test SSRF prevention via IP/hostname filtering."""

    def test_public_domain_allowed(self):
        assert is_safe_hostname("trunojoyo.ac.id") is True
        assert is_safe_hostname("google.com") is True

    def test_loopback_blocked(self):
        assert is_safe_hostname("localhost") is False
        assert is_safe_hostname("127.0.0.1") is False
        assert is_safe_hostname("::1") is False

    def test_private_ip_blocked(self):
        assert is_safe_hostname("192.168.1.1") is False
        assert is_safe_hostname("10.0.0.1") is False
        assert is_safe_hostname("172.16.0.1") is False

    def test_link_local_blocked(self):
        assert is_safe_hostname("169.254.1.1") is False


class TestValidateSeedUrl:
    """Test seed URL validation combines domain + safety checks."""

    def test_valid_seed_https(self):
        ok, msg = validate_seed_url("https://trunojoyo.ac.id/")
        assert ok is True
        assert msg == ""

    def test_valid_seed_http(self):
        ok, msg = validate_seed_url("http://trunojoyo.ac.id/")
        assert ok is True

    def test_valid_subdomain_seed(self):
        ok, msg = validate_seed_url("https://library.trunojoyo.ac.id/catalog")
        assert ok is True

    def test_external_domain_rejected(self):
        ok, msg = validate_seed_url("https://google.com")
        assert ok is False
        assert msg and "domain" in msg.lower()

    def test_invalid_scheme_rejected(self):
        ok, msg = validate_seed_url("ftp://trunojoyo.ac.id/")
        assert ok is False
        assert msg and ("scheme" in msg.lower() or "http" in msg.lower())

    def test_localhost_rejected(self):
        ok, msg = validate_seed_url("http://localhost/trunojoyo.ac.id")
        assert ok is False

    def test_malformed_url_rejected(self):
        ok, msg = validate_seed_url("not a url")
        assert ok is False

    def test_empty_url_rejected(self):
        ok, msg = validate_seed_url("")
        assert ok is False


class TestValidateCrawlParams:
    """Test crawl parameter validation."""

    def test_valid_params(self):
        validate_crawl_params(seed_urls=["https://trunojoyo.ac.id/"], max_pages=50, max_depth=2)
        # Should not raise

    def test_empty_seeds_rejected(self):
        with pytest.raises(ValueError, match="seed"):
            validate_crawl_params(seed_urls=[], max_pages=50, max_depth=2)

    def test_invalid_seed_rejected(self):
        with pytest.raises(ValueError, match="Invalid seed"):
            validate_crawl_params(seed_urls=["https://google.com"], max_pages=50, max_depth=2)

    def test_max_pages_out_of_range(self):
        with pytest.raises(ValueError, match="max_pages"):
            validate_crawl_params(seed_urls=["https://trunojoyo.ac.id/"], max_pages=0, max_depth=2)
        with pytest.raises(ValueError, match="max_pages"):
            validate_crawl_params(seed_urls=["https://trunojoyo.ac.id/"], max_pages=999, max_depth=2)

    def test_max_depth_out_of_range(self):
        with pytest.raises(ValueError, match="max_depth"):
            validate_crawl_params(seed_urls=["https://trunojoyo.ac.id/"], max_pages=50, max_depth=-1)
        with pytest.raises(ValueError, match="max_depth"):
            validate_crawl_params(seed_urls=["https://trunojoyo.ac.id/"], max_pages=50, max_depth=999)
