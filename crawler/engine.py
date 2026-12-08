"""
BFS crawler engine.

Every URL is a graph node; every hyperlink is a directed edge.
Limits: MAX_PAGES=150 unique fetched pages, MAX_DEPTH=3.
"""
import time
import logging
from collections import deque
from dataclasses import dataclass, field
from typing import Callable, Optional

from config import MAX_PAGES, MAX_DEPTH, REQUEST_DELAY_SECONDS
from crawler.fetcher import fetch_html, FetchError
from crawler.parser import extract_links, extract_title
from crawler.url_utils import normalize_url, is_internal_url
from utils.validators import validate_seed_url

logger = logging.getLogger(__name__)


@dataclass
class PageResult:
    """Result of fetching one page."""
    url: str
    depth: int
    fetched: bool
    status_code: Optional[int] = None
    final_url: Optional[str] = None
    title: str = ""
    error: Optional[str] = None
    fetch_time: float = 0.0
    out_links: int = 0


@dataclass
class CrawlResult:
    """Aggregate result of a crawl run."""
    pages: list[PageResult] = field(default_factory=list)
    edges: set[tuple[str, str]] = field(default_factory=set)
    edge_targets_only: set[str] = field(default_factory=set)
    scheduled: set[str] = field(default_factory=set)
    visited: set[str] = field(default_factory=set)
    failed: set[str] = field(default_factory=set)

    @property
    def node_count(self) -> int:
        all_nodes = {p.url for p in self.pages}
        all_nodes |= {t for _, t in self.edges}
        return len(all_nodes)

    @property
    def fetched_count(self) -> int:
        return sum(1 for p in self.pages if p.fetched)

    @property
    def failed_count(self) -> int:
        return sum(1 for p in self.pages if not p.fetched)


ProgressCallback = Callable[[int, int, str, int], None]


def crawl(
    seeds: list[str],
    max_pages: int = MAX_PAGES,
    max_depth: int = MAX_DEPTH,
    delay: float = REQUEST_DELAY_SECONDS,
    progress_callback: Optional[ProgressCallback] = None,
) -> CrawlResult:
    """
    Run BFS crawl from seed URLs.

    Depth rules:
    - seed at depth 0
    - links found on depth 0 -> depth 1
    - pages at depth 3 are fetched, but their links are NOT scheduled

    Page limit:
    - at most `max_pages` unique URLs get fetched (counted at actual fetch attempt)

    progress_callback(current_count, max_pages, url, depth) is called per page.
    """
    # Validate all seeds first
    valid_seeds: list[str] = []
    for seed in seeds:
        ok, err = validate_seed_url(seed)
        if not ok:
            logger.warning(f"Rejected seed {seed}: {err}")
            continue
        normalized = normalize_url(seed)
        if normalized:
            valid_seeds.append(normalized)

    result = CrawlResult()

    if not valid_seeds:
        logger.error("No valid seed URLs; aborting crawl")
        return result

    queue: deque[tuple[str, int]] = deque()
    for seed in valid_seeds:
        if seed not in result.scheduled:
            queue.append((seed, 0))
            result.scheduled.add(seed)

    while queue and len(result.visited) < max_pages:
        current_url, depth = queue.popleft()

        if current_url in result.visited:
            continue

        result.visited.add(current_url)

        fetch_start = time.time()
        page = PageResult(url=current_url, depth=depth, fetched=False)

        try:
            html = fetch_html(current_url)
            page.fetch_time = time.time() - fetch_start

            if html is None:
                page.error = "Blocked by robots.txt or empty response"
                result.failed.add(current_url)
                result.pages.append(page)
                logger.info(f"[{len(result.visited)}/{max_pages}] SKIP d={depth} {current_url}")
                _emit_progress(progress_callback, len(result.visited), max_pages, current_url, depth)
                continue

            page.fetched = True
            page.status_code = 200
            page.final_url = current_url
            page.title = extract_title(html)

            links = extract_links(html, current_url)
            page.out_links = len(links)

            for link in links:
                # Edge always recorded for internal links
                result.edges.add((current_url, link))

                if link != current_url and link not in result.visited:
                    result.edge_targets_only.add(link)

                # Schedule only if depth allows and caps permit
                if depth < max_depth and link not in result.scheduled:
                    if len(result.scheduled) < max_pages:
                        queue.append((link, depth + 1))
                        result.scheduled.add(link)

            result.pages.append(page)
            logger.info(
                f"[{len(result.visited)}/{max_pages}] OK d={depth} {current_url} -> {len(links)} links"
            )
            _emit_progress(progress_callback, len(result.visited), max_pages, current_url, depth)

        except FetchError as e:
            page.fetch_time = time.time() - fetch_start
            page.error = str(e)
            result.failed.add(current_url)
            result.pages.append(page)
            logger.warning(f"[{len(result.visited)}/{max_pages}] FAIL d={depth} {current_url}: {e}")
            _emit_progress(progress_callback, len(result.visited), max_pages, current_url, depth)

        except Exception as e:  # unexpected
            page.fetch_time = time.time() - fetch_start
            page.error = f"{type(e).__name__}: {e}"
            result.failed.add(current_url)
            result.pages.append(page)
            logger.exception(f"Unexpected error crawling {current_url}")

        finally:
            if delay > 0:
                time.sleep(delay)

    # Remove targets that were actually fetched from edge_targets_only
    result.edge_targets_only.difference_update(result.visited)

    logger.info(
        f"Crawl done: visited={len(result.visited)} pages, "
        f"edges={len(result.edges)}, failed={len(result.failed)}"
    )
    return result


def _emit_progress(cb: Optional[ProgressCallback], count: int, total: int, url: str, depth: int) -> None:
    if cb is None:
        return
    try:
        cb(count, total, url, depth)
    except Exception:
        logger.debug("progress_callback raised; ignoring")
