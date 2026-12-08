"""
Configuration for Web Crawler and PageRank Analysis
"""
import os
from typing import Tuple

# Domain Configuration
ALLOWED_DOMAIN = "trunojoyo.ac.id"

# Crawling Limits (STRICT - DO NOT EXCEED)
MAX_PAGES = 150
MAX_DEPTH = 3

# Request Configuration
REQUEST_TIMEOUT = 10  # seconds
REQUEST_DELAY_SECONDS = 1.0  # polite delay between requests
MAX_RESPONSE_BYTES = 5 * 1024 * 1024  # 5MB limit
MAX_RETRIES = 2

# User Agent
USER_AGENT = "UTM-PageRank-Crawler/1.0 (Academic Research; +https://trunojoyo.ac.id)"

# HTTP Headers
HEADERS = {
    "User-Agent": USER_AGENT,
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "id,en;q=0.9",
    "Accept-Encoding": "gzip, deflate",
    "DNT": "1",
    "Connection": "keep-alive",
    "Upgrade-Insecure-Requests": "1"
}

# File Extensions to Skip (non-HTML)
SKIP_EXTENSIONS: Tuple[str, ...] = (
    ".pdf", ".doc", ".docx", ".xls", ".xlsx", ".ppt", ".pptx",
    ".jpg", ".jpeg", ".png", ".gif", ".svg", ".bmp", ".webp", ".ico",
    ".zip", ".rar", ".tar", ".gz", ".7z",
    ".mp3", ".mp4", ".avi", ".mov", ".wmv", ".flv",
    ".exe", ".dmg", ".pkg", ".deb", ".rpm",
    ".css", ".js", ".woff", ".woff2", ".ttf", ".eot",
    ".xml", ".json", ".csv"
)

# Tracking parameters to remove (normalize URLs)
TRACKING_PARAMS = {
    "utm_source", "utm_medium", "utm_campaign", "utm_term", "utm_content",
    "fbclid", "gclid", "ref", "source"
}

# PageRank Configuration
PAGERANK_ALPHA = 0.85  # damping factor
PAGERANK_MAX_ITER = 100
PAGERANK_TOL = 1.0e-6

# Output Configuration (crawl results, page 2)
DATA_DIR = os.environ.get("DATA_DIR", "data/outputs")
OUTPUT_PAGES_CSV = "pages.csv"
OUTPUT_EDGES_CSV = "edges.csv"
OUTPUT_PAGERANK_CSV = "pagerank.csv"
OUTPUT_METADATA_JSON = "crawl_metadata.json"

# ---------------------------------------------------------------------------
# SLR citation / co-citation dataset (page 1)
# ---------------------------------------------------------------------------
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DATA_ROOT = os.environ.get("SLR_DATA_ROOT", os.path.join(BASE_DIR, "data"))
RAW_DIR = os.path.join(DATA_ROOT, "raw")
DERIVED_DIR = os.path.join(DATA_ROOT, "derived")
CACHE_DIR = os.path.join(DATA_ROOT, "cache")

RAW_PAPERS_CSV = os.path.join(RAW_DIR, "papers.csv")
RAW_QUERY_JSON = os.path.join(RAW_DIR, "kueri_dipakai.json")
RAW_SEARCH_LOG_CSV = os.path.join(RAW_DIR, "log_pencarian.csv")

DERIVED_PAPERS_CSV = os.path.join(DERIVED_DIR, "papers_enriched.csv")
DERIVED_REFERENCES_CSV = os.path.join(DERIVED_DIR, "references.csv")
DERIVED_EDGES_CSV = os.path.join(DERIVED_DIR, "citation_edges.csv")
DERIVED_COCITATION_PAIRS_CSV = os.path.join(DERIVED_DIR, "cocitation_pairs.csv")
DERIVED_COCITATION_JOURNALS_CSV = os.path.join(DERIVED_DIR, "cocitation_journals.csv")
DERIVED_COCITATION_CORPUS_CSV = os.path.join(DERIVED_DIR, "cocitation_corpus.csv")
DERIVED_SUMMARY_JSON = os.path.join(DERIVED_DIR, "summary.json")

# OpenAlex polite pool
OPENALEX_MAILTO = os.environ.get("OPENALEX_MAILTO", "230411100176@student.trunojoyo.ac.id")
OPENALEX_BASE = "https://api.openalex.org"
OPENALEX_BATCH_SIZE = 50
OPENALEX_SLEEP = float(os.environ.get("OPENALEX_SLEEP", "0.12"))

# Flask
SECRET_KEY = os.environ.get("SECRET_KEY", "slr-pagerank-dev-key")
CRAWL_JOB_TTL_SECONDS = int(os.environ.get("CRAWL_JOB_TTL_SECONDS", "3600"))

# Ensure data directory exists
os.makedirs(DATA_DIR, exist_ok=True)


def validate_config():
    """Validate configuration on startup"""
    errors = []
    
    if MAX_PAGES > 150:
        errors.append(f"MAX_PAGES={MAX_PAGES} exceeds policy limit of 150")
    
    if MAX_DEPTH > 3:
        errors.append(f"MAX_DEPTH={MAX_DEPTH} exceeds policy limit of 3")
    
    if REQUEST_TIMEOUT < 1:
        errors.append(f"REQUEST_TIMEOUT={REQUEST_TIMEOUT} too low")
    
    if REQUEST_DELAY_SECONDS < 0.5:
        errors.append(f"REQUEST_DELAY_SECONDS={REQUEST_DELAY_SECONDS} too aggressive")
    
    if not ALLOWED_DOMAIN:
        errors.append("ALLOWED_DOMAIN must be set")
    
    if errors:
        raise ValueError(f"Configuration validation failed:\n" + "\n".join(f"  - {e}" for e in errors))
    
    return True


# Validate on import
validate_config()
