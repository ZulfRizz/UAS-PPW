"""Tests for utils.validators module (domain policy + SSRF guard)."""
import socket

import pytest

from utils.validators import (
    is_allowed_domain,
    is_safe_hostname,
    validate_crawl_params,
    validate_seed_url,
)


class TestIsAllowedDomain:
    """Domain validation against the trunojoyo.ac.id policy."""

    def test_exact_domain_accepted(self):
        assert is_allowed_domain("https://trunojoyo.ac.id/") is True

    def test_valid_subdomain_accepted(self):
        assert is_allowed_domain("https://www.trunojoyo.ac.id/") is True
        assert is_allowed_domain("https://library.trunojoyo.ac.id/catalog") is True
        assert is_allowed_domain("https://a.b.c.trunojoyo.ac.id/") is True

    def test_fake_similar_domain_rejected(self):
        """Prevent typosquatting and look-alike attacks."""
        assert is_allowed_domain("https://trunojoyo.ac.id.evil.com/") is False
        assert is_allowed_domain("https://faketrunojoyo.ac.id/") is False
        assert is_allowed_domain("https://trunojoyo.ac.idx/") is False
        assert is_allowed_domain("https://trunojoyo.com/") is False

    def test_external_domain_rejected(self):
        assert is_allowed_domain("https://google.com/") is False
        assert is_allowed_domain("https://example.com/") is False

    def test_empty_or_invalid_hostname(self):
        assert is_allowed_domain("") is False
        assert is_allowed_domain("not a url") is False


class TestIsSafeHostname:
    """SSRF prevention via IP/hostname filtering."""

    def test_public_ip_allowed(self, monkeypatch):
        monkeypatch.setattr(socket, "gethostbyname", lambda host: "8.8.8.8")
        assert is_safe_hostname("trunojoyo.ac.id") is True

    def test_loopback_blocked(self, monkeypatch):
        monkeypatch.setattr(socket, "gethostbyname", lambda host: "127.0.0.1")
        assert is_safe_hostname("localhost") is False

    def test_private_ip_blocked(self, monkeypatch):
        monkeypatch.setattr(socket, "gethostbyname", lambda host: "192.168.1.10")
        assert is_safe_hostname("internal.local") is False

    def test_link_local_blocked(self, monkeypatch):
        monkeypatch.setattr(socket, "gethostbyname", lambda host: "169.254.169.254")
        assert is_safe_hostname("metadata.local") is False

    def test_dns_failure_is_not_a_blocker(self, monkeypatch):
        def boom(host):
            raise socket.gaierror("no dns")

        monkeypatch.setattr(socket, "gethostbyname", boom)
        assert is_safe_hostname("unknown.example") is True

    def test_empty_hostname_rejected(self):
        assert is_safe_hostname("") is False


class TestValidateSeedUrl:
    """Seed URL validation combines domain + safety checks."""

    @pytest.fixture(autouse=True)
    def _public_dns(self, monkeypatch):
        monkeypatch.setattr(socket, "gethostbyname", lambda host: "103.10.10.10")

    def test_valid_seed_https(self):
        ok, msg = validate_seed_url("https://trunojoyo.ac.id/")
        assert ok is True
        assert msg is None

    def test_valid_subdomain_seed(self):
        ok, msg = validate_seed_url("https://library.trunojoyo.ac.id/catalog")
        assert ok is True
        assert msg is None

    def test_external_domain_rejected(self):
        ok, msg = validate_seed_url("https://google.com/")
        assert ok is False
        assert "domain" in msg.lower()

    def test_invalid_scheme_rejected(self):
        ok, msg = validate_seed_url("ftp://trunojoyo.ac.id/")
        assert ok is False
        assert "scheme" in msg.lower()

    def test_credentials_rejected(self):
        ok, msg = validate_seed_url("https://user:pass@trunojoyo.ac.id/")
        assert ok is False
        assert "credential" in msg.lower()

    def test_empty_url_rejected(self):
        ok, msg = validate_seed_url("")
        assert ok is False

    def test_malformed_url_rejected(self):
        ok, msg = validate_seed_url("not a url")
        assert ok is False


class TestValidateCrawlParams:
    """Crawl parameter validation returns (ok, message), never raises."""

    def test_valid_params(self):
        ok, msg = validate_crawl_params(max_pages=50, max_depth=2)
        assert ok is True
        assert msg is None

    def test_max_pages_above_policy_limit(self):
        ok, msg = validate_crawl_params(max_pages=151, max_depth=2)
        assert ok is False
        assert "max_pages" in msg

    def test_max_pages_below_one(self):
        ok, msg = validate_crawl_params(max_pages=0, max_depth=2)
        assert ok is False
        assert "max_pages" in msg

    def test_max_depth_above_policy_limit(self):
        ok, msg = validate_crawl_params(max_pages=50, max_depth=4)
        assert ok is False
        assert "max_depth" in msg

    def test_max_depth_negative(self):
        ok, msg = validate_crawl_params(max_pages=50, max_depth=-1)
        assert ok is False
        assert "max_depth" in msg
