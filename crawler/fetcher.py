"""
HTTP fetcher with timeout, retry, redirect handling, robots.txt, and response validation
"""
import requests
import logging
import io
from urllib.parse import urljoin, urlparse
from urllib.robotparser import RobotFileParser
from typing import Optional

from config import (
    HEADERS, REQUEST_TIMEOUT, MAX_RESPONSE_BYTES, MAX_RETRIES, USER_AGENT
)
from utils.validators import is_allowed_domain

logger = logging.getLogger(__name__)

# Robots.txt cache: {netloc: RobotFileParser or None}
_robots_cache = {}


class FetchError(Exception):
    """Base exception for fetch failures"""
    pass


class FetchTimeoutError(FetchError):
    """Request timed out"""
    pass


class FetchHttpError(FetchError):
    """HTTP error status"""
    def __init__(self, status_code, url=""):
        self.status_code = status_code
        super().__init__(f"HTTP {status_code} for {url}")


class FetchRedirectError(FetchError):
    """Redirected to disallowed domain"""
    pass


class FetchTooLargeError(FetchError):
    """Response exceeded size limit"""
    pass


class FetchNonHtmlError(FetchError):
    """Response is not HTML"""
    pass


def _get_robots_parser(netloc: str, scheme: str) -> Optional[RobotFileParser]:
    """Get cached robots parser for a netloc, or None if unavailable."""
    key = f"{scheme}://{netloc}"
    if key in _robots_cache:
        return _robots_cache[key]
    
    rp = RobotFileParser()
    rp.set_url(f"{key}/robots.txt")
    try:
        rp.read()
    except Exception as e:
        logger.warning(f"Failed to read robots.txt for {key}: {e}")
        rp = None
    
    _robots_cache[key] = rp
    return rp


def is_allowed_by_robots(url: str) -> bool:
    """
    Check URL against robots.txt.
    Conservative: if robots.txt can't be parsed, treat as allowed
    but log it (handled conservatively).
    """
    try:
        parsed = urlparse(url)
        netloc = parsed.netloc
        scheme = parsed.scheme
        
        rp = _get_robots_parser(netloc, scheme)
        
        if rp is None:
            # Conservative fallback: allow but log
            logger.info(f"robots.txt unavailable for {netloc}, allowing by default")
            return True
        
        return rp.can_fetch(USER_AGENT, url)
    except Exception as e:
        logger.warning(f"Error checking robots.txt for {url}: {e}")
        return True


def _validate_response(response: requests.Response) -> None:
    """Validate response status, content type, and size."""
    if response.status_code >= 400:
        raise FetchHttpError(response.status_code, response.url)
    
    content_type = response.headers.get("Content-Type", "").lower()
    if "text/html" not in content_type and "application/xhtml+xml" not in content_type:
        raise FetchNonHtmlError(f"Not HTML content: {content_type}")
    
    if len(response.content) > MAX_RESPONSE_BYTES:
        raise FetchTooLargeError(
            f"Response exceeds {MAX_RESPONSE_BYTES} bytes: {len(response.content)}"
        )


def fetch_html(url: str, timeout: Optional[int] = None) -> Optional[str]:
    """
    Fetch HTML content from URL with retries.
    
    Returns page HTML as string, or None on failure (for crawler to skip).
    Raises FetchError subclasses for expected failures.
    """
    timeout = timeout or REQUEST_TIMEOUT
    
    # Check robots.txt first
    if not is_allowed_by_robots(url):
        logger.info(f"Blocked by robots.txt: {url}")
        return None
    
    session = requests.Session()
    session.headers.update(HEADERS)
    
    # Disable redirect following at session level; handle manually
    session.max_redirects = 0
    
    last_error = None
    for attempt in range(MAX_RETRIES + 1):
        try:
            response = requests.get(
                url,
                headers=HEADERS,
                timeout=timeout,
                allow_redirects=False
            )
            
            # Handle redirects manually to validate domain
            redirect_count = 0
            current_url = url
            while response.is_redirect and redirect_count < 5:
                redirect_count += 1
                redirect_url = response.headers.get("Location", "")
                if not redirect_url:
                    break
                
                redirect_url = urljoin(current_url, redirect_url)
                
                # Validate redirect target stays in allowed domain
                if not is_allowed_domain(redirect_url):
                    raise FetchRedirectError(f"Redirect outside domain: {redirect_url}")
                
                current_url = redirect_url
                response = requests.get(
                    current_url,
                    headers=HEADERS,
                    timeout=timeout,
                    allow_redirects=False
                )
            
            # Validate final response
            _validate_response(response)
            
            return response.text
        
        except FetchError:
            raise  # Don't retry domain violations or HTTP errors
        except requests.exceptions.Timeout as e:
            last_error = FetchTimeoutError(f"Timeout for {url}: {e}")
            retry_delay = 2 ** attempt
            logger.warning(f"Timeout for {url}, retry {attempt+1} in {retry_delay}s")
            import time
            time.sleep(retry_delay)
        
        except requests.exceptions.RequestException as e:
            last_error = FetchError(f"Request failed for {url}: {e}")
            import time
            time.sleep(2 ** attempt)
    
    raise last_error if last_error else FetchError(f"Unknown error for {url}")
