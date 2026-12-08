"""
Input and configuration validators
"""
from urllib.parse import urlparse
import ipaddress
import socket
from typing import Optional

from config import ALLOWED_DOMAIN


def is_allowed_domain(url: str) -> bool:
    """
    Check if URL belongs to allowed domain.
    
    STRICT: hostname must be exactly ALLOWED_DOMAIN or end with .ALLOWED_DOMAIN
    Rejects: trunojoyo.ac.id.evil.com, fake-trunojoyo.ac.id
    """
    try:
        parsed = urlparse(url)
        hostname = (parsed.hostname or "").lower()
        
        if not hostname:
            return False
        
        # Exact match
        if hostname == ALLOWED_DOMAIN:
            return True
        
        # Subdomain match: must end with .ALLOWED_DOMAIN
        if hostname.endswith("." + ALLOWED_DOMAIN):
            return True
        
        return False
    except Exception:
        return False


def is_safe_hostname(hostname: str) -> bool:
    """
    Check if hostname is safe (not internal/private network).
    SSRF prevention: block loopback, private, link-local, multicast.
    """
    if not hostname:
        return False
    
    try:
        # Try to resolve hostname to IP
        ip_str = socket.gethostbyname(hostname)
        ip = ipaddress.ip_address(ip_str)
        
        # Block private/internal addresses
        if ip.is_loopback:
            return False
        if ip.is_private:
            return False
        if ip.is_link_local:
            return False
        if ip.is_multicast:
            return False
        if ip.is_reserved:
            return False
        
        # Block metadata endpoints (cloud providers)
        if ip_str.startswith("169.254."):  # AWS/Azure metadata
            return False
        
        return True
    except (socket.gaierror, socket.herror, ValueError):
        # DNS resolution failed - conservative: allow it
        # (will fail later at HTTP request stage)
        return True


def validate_seed_url(url: str) -> tuple[bool, Optional[str]]:
    """
    Validate seed URL before crawling starts.
    Returns: (is_valid, error_message)
    """
    if not url or not isinstance(url, str):
        return False, "URL must be a non-empty string"
    
    url = url.strip()
    
    try:
        parsed = urlparse(url)
        
        # Check scheme
        if parsed.scheme not in ("http", "https"):
            return False, f"Invalid scheme '{parsed.scheme}'. Only http/https allowed"
        
        # Check hostname exists
        if not parsed.hostname:
            return False, "URL must have a valid hostname"
        
        # Check domain
        if not is_allowed_domain(url):
            return False, f"Domain must be {ALLOWED_DOMAIN} or its subdomains"
        
        # Check for username/password (security risk)
        if parsed.username or parsed.password:
            return False, "URLs with credentials are not allowed"
        
        # SSRF check
        if not is_safe_hostname(parsed.hostname):
            return False, f"Hostname '{parsed.hostname}' is not safe (internal/private network)"
        
        return True, None
    
    except Exception as e:
        return False, f"Invalid URL format: {e}"


def validate_crawl_params(max_pages: int, max_depth: int) -> tuple[bool, Optional[str]]:
    """
    Validate crawling parameters against policy limits.
    """
    if max_pages > 150:
        return False, "max_pages cannot exceed 150 (policy limit)"
    
    if max_pages < 1:
        return False, "max_pages must be at least 1"
    
    if max_depth > 3:
        return False, "max_depth cannot exceed 3 (policy limit)"
    
    if max_depth < 0:
        return False, "max_depth cannot be negative"
    
    return True, None
