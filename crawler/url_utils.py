"""
URL validation, normalization, and resolution utilities
"""
from urllib.parse import urljoin, urlparse, urldefrag, urlunparse, parse_qsl, urlencode
from typing import Optional

from config import ALLOWED_DOMAIN, SKIP_EXTENSIONS, TRACKING_PARAMS
from utils.validators import is_allowed_domain, is_safe_hostname


def normalize_url(url: str, base_url: Optional[str] = None) -> Optional[str]:
    """
    Normalize URL for queue deduplication.
    
    Rules:
    - Resolve relative URLs against base_url
    - Remove fragments (#...)
    - Remove tracking parameters
    - Normalize trailing slash
    - Lowercase hostname
    - Reject non-HTTP schemes
    - Reject non-HTML file extensions
    
    Returns normalized URL or None if invalid.
    """
    if not url:
        return None
    
    url = url.strip()
    
    # Resolve relative URLs
    if base_url:
        try:
            url = urljoin(base_url, url)
        except ValueError:
            return None
    
    # Remove fragment
    url, _ = urldefrag(url)
    
    try:
        parsed = urlparse(url)
    except ValueError:
        return None
    
    # Only http/https
    if parsed.scheme not in ("http", "https"):
        return None
    
    # Reject URLs with credentials
    if parsed.username or parsed.password:
        return None
    
    # Lowercase hostname
    hostname = (parsed.hostname or "").lower()
    if not hostname:
        return None
    
    # Reject non-HTML extensions
    path_lower = parsed.path.lower()
    for ext in SKIP_EXTENSIONS:
        if path_lower.endswith(ext):
            return None
    
    # Normalize path: remove tracking params, keep meaningful query params
    query_params = [
        (k, v) for k, v in parse_qsl(parsed.query, keep_blank_values=True)
        if k.lower() not in TRACKING_PARAMS
    ]
    new_query = urlencode(query_params) if query_params else ""
    
    # Reconstruct
    normalized = urlunparse((
        parsed.scheme,
        hostname,
        parsed.path or "/",
        parsed.params,
        new_query,
        ""
    ))
    
    # Normalize trailing slash: //domain -> //domain/
    if normalized.endswith("/"):
        # Remove trailing slash only if path is just "/"
        return normalized
    
    return normalized


def is_internal_url(url: str) -> bool:
    """Check if URL belongs to allowed domain (strict check)."""
    return is_allowed_domain(url)


def resolve_url(url: str, base_url: str) -> str:
    """Resolve relative URL against base URL to absolute form."""
    return urljoin(base_url, url)


def is_safe_url(url: str) -> bool:
    """
    Full safety check for URL before crawling.
    Combines domain validation, SSRF, and scheme checks.
    """
    try:
        parsed = urlparse(url)
        hostname = parsed.hostname or ""
        
        if parsed.scheme not in ("http", "https"):
            return False
        if parsed.username or parsed.password:
            return False
        if not is_allowed_domain(url):
            return False
        if not is_safe_hostname(hostname):
            return False
        
        return True
    except Exception:
        return False


def get_extension(url: str) -> str:
    """Return file extension from URL path."""
    try:
        parsed = urlparse(url)
        path = parsed.path
        if "." in path.split("/")[-1]:
            return path.split("/")[-1].rsplit(".", 1)[-1].lower()
        return ""
    except Exception:
        return ""


def normalize_trailing_slash(url: str) -> str:
    """
    Consistently normalize trailing slash.
    Root path "/" is kept, everything else is stripped.
    """
    parsed = urlparse(url)
    path = parsed.path
    
    if path != "/" and path.endswith("/"):
        path = path.rstrip("/")
    
    return urlunparse((parsed.scheme, parsed.netloc, path, parsed.params, parsed.query, ""))
