"""
Service orchestrator: crawl -> graph -> PageRank -> export results
"""
import json
import logging
import os
from datetime import datetime, timezone
from typing import Callable, Optional

import pandas as pd
import networkx as nx

from config import (
    MAX_PAGES, MAX_DEPTH, PAGERANK_ALPHA, DATA_DIR,
    OUTPUT_PAGES_CSV, OUTPUT_EDGES_CSV, OUTPUT_PAGERANK_CSV, OUTPUT_METADATA_JSON,
)
from crawler.engine import crawl, CrawlResult
from analysis.graph_builder import build_graph
from analysis.pagerank import compute_pagerank, build_ranking
from analysis.metrics import compute_metrics, count_fetched_vs_targets
from utils.validators import validate_seed_url, validate_crawl_params

logger = logging.getLogger(__name__)


class CrawlRunResult:
    """Full result of one crawl+analysis run."""
    def __init__(self):
        self.crawl_result: Optional[CrawlResult] = None
        self.graph: Optional[nx.DiGraph] = None
        self.pagerank_scores: dict[str, float] = {}
        self.ranking_df: pd.DataFrame = pd.DataFrame()
        self.metrics: dict = {}
        self.metadata: dict = {}


def run_crawl(
    seeds: list[str],
    max_pages: int = MAX_PAGES,
    max_depth: int = MAX_DEPTH,
    progress_callback: Optional[Callable] = None,
) -> CrawlRunResult:
    """
    Orchestrate full pipeline: validate -> crawl -> graph -> PageRank -> metrics.
    """
    result = CrawlRunResult()

    # Validate inputs
    valid, err = validate_crawl_params(max_pages, max_depth)
    if not valid:
        raise ValueError(err)

    cleaned_seeds = []
    for s in seeds:
        ok, msg = validate_seed_url(s)
        if ok:
            cleaned_seeds.append(s)
        else:
            logger.warning(f"Seed rejected: {s} ({msg})")

    if not cleaned_seeds:
        raise ValueError("No valid seed URLs provided")

    # Crawl
    logger.info(f"Starting crawl with {len(cleaned_seeds)} seed(s), max_pages={max_pages}, max_depth={max_depth}")
    crawl_result = crawl(
        seeds=cleaned_seeds,
        max_pages=max_pages,
        max_depth=max_depth,
        progress_callback=progress_callback,
    )
    result.crawl_result = crawl_result

    # Build graph
    graph = build_graph(crawl_result)
    result.graph = graph

    # PageRank
    scores = compute_pagerank(graph)
    result.pagerank_scores = scores
    result.ranking_df = build_ranking(graph, scores)

    # Metrics
    result.metrics = compute_metrics(graph)
    result.metrics.update(count_fetched_vs_targets(graph))

    # Metadata
    result.metadata = {
        "run_time_utc": datetime.now(timezone.utc).isoformat(),
        "seeds": cleaned_seeds,
        "max_pages": max_pages,
        "max_depth": max_depth,
        "fetched_pages": crawl_result.fetched_count,
        "failed_pages": crawl_result.failed_count,
        "total_visited": len(crawl_result.visited),
        "graph_nodes": graph.number_of_nodes(),
        "graph_edges": graph.number_of_edges(),
        "pagerank_alpha": PAGERANK_ALPHA,
        "user_agent": "UTM-PageRank-Crawler/1.0",
        "error_note": None,
    }

    return result


def export_results(result: CrawlRunResult, output_dir: str = DATA_DIR) -> dict[str, str]:
    """Export pages, edges, ranking, and metadata to CSV/JSON."""
    os.makedirs(output_dir, exist_ok=True)
    files = {}

    # Pages CSV
    if result.crawl_result and result.crawl_result.pages:
        pages_data = [
            {
                "url": p.url,
                "depth": p.depth,
                "fetched": p.fetched,
                "status_code": p.status_code,
                "final_url": p.final_url,
                "title": p.title,
                "out_links": p.out_links,
                "fetch_time": round(p.fetch_time, 3),
                "error": p.error,
            }
            for p in result.crawl_result.pages
        ]
        pages_df = pd.DataFrame(pages_data)
        path = os.path.join(output_dir, OUTPUT_PAGES_CSV)
        pages_df.to_csv(path, index=False, encoding="utf-8")
        files["pages"] = path

    # Edges CSV
    if result.crawl_result and result.crawl_result.edges:
        edges_df = pd.DataFrame(
            sorted(result.crawl_result.edges), columns=["source", "target"]
        )
        path = os.path.join(output_dir, OUTPUT_EDGES_CSV)
        edges_df.to_csv(path, index=False, encoding="utf-8")
        files["edges"] = path

    # Ranking CSV
    if not result.ranking_df.empty:
        path = os.path.join(output_dir, OUTPUT_PAGERANK_CSV)
        result.ranking_df.to_csv(path, index=False, encoding="utf-8")
        files["ranking"] = path

    # Metadata JSON
    path = os.path.join(output_dir, OUTPUT_METADATA_JSON)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(result.metadata, f, indent=2, ensure_ascii=False)
    files["metadata"] = path

    logger.info(f"Exported {len(files)} files to {output_dir}")
    return files
