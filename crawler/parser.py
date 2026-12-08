"""
HTML parser for extracting hyperlinks from pages
"""
from bs4 import BeautifulSoup
from typing import Set

from crawler.url_utils import normalize_url, is_internal_url


def extract_links(html: str, source_url: str) -> Set[str]:
    """
    Extract all valid internal links from HTML.
    
    Args:
        html: HTML content string
        source_url: URL of the source page (for resolving relative links)
    
    Returns:
        Set of normalized absolute URLs (internal domain only)
    """
    soup = BeautifulSoup(html, "html.parser")
    links = set()
    
    for a in soup.find_all("a", href=True):
        try:
            href = a.get("href")
            if href is None:
                continue
            href = href.strip() if isinstance(href, str) else str(href).strip()
        except Exception:
            continue
        
        if not href or href.startswith(("#", "javascript:", "mailto:", "tel:", "data:")):
            continue
        
        # Normalize and resolve URL
        normalized = normalize_url(href, base_url=source_url)
        if not normalized:
            continue
        
        # Only keep internal URLs
        if is_internal_url(normalized):
            links.add(normalized)
    
    return links


def extract_title(html: str) -> str:
    """Extract page title from HTML."""
    try:
        soup = BeautifulSoup(html, "html.parser")
        if soup.title and soup.title.string:
            return soup.title.string.strip()
        return ""
    except Exception:
        return ""
