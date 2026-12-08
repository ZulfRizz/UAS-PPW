#!/usr/bin/env python
"""
Build the derived SLR dataset used by page 1.

Pipeline
--------
1. read data/raw/papers.csv          (crawl result, 116 records)
2. OpenAlex: referenced_works per DOI (reference list of every paper)
3. citation graph among the corpus papers (+ PageRank)
4. co-citation pairs of cited works, aggregated per journal
5. write data/derived/*.csv + summary.json

Usage
-----
    python scripts/build_dataset.py                 # full build (network, cached)
    python scripts/build_dataset.py --limit 10      # quick smoke test
    python scripts/build_dataset.py --no-cache      # ignore cache, refetch
    python scripts/build_dataset.py --allow-fail    # keep existing data on error
"""
from __future__ import annotations

import argparse
import json
import logging
import os
import sys
from datetime import datetime, timezone

import pandas as pd

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if BASE_DIR not in sys.path:
    sys.path.insert(0, BASE_DIR)

from config import (  # noqa: E402
    DERIVED_COCITATION_CORPUS_CSV,
    DERIVED_COCITATION_JOURNALS_CSV,
    DERIVED_COCITATION_PAIRS_CSV,
    DERIVED_DIR,
    DERIVED_EDGES_CSV,
    DERIVED_PAPERS_CSV,
    DERIVED_REFERENCES_CSV,
    DERIVED_SUMMARY_JSON,
    RAW_DIR,
    RAW_QUERY_JSON,
    RAW_SEARCH_LOG_CSV,
)
from slr import graph as slr_graph  # noqa: E402
from slr.references import extract_references, load_raw_papers  # noqa: E402

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
logger = logging.getLogger("build_dataset")


def _write_csv(df: pd.DataFrame, path: str) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    df.to_csv(path, index=False, encoding="utf-8")


def _search_log() -> list[dict]:
    if not os.path.exists(RAW_SEARCH_LOG_CSV):
        return []
    try:
        return pd.read_csv(RAW_SEARCH_LOG_CSV, encoding="utf-8-sig").fillna("").to_dict("records")
    except (OSError, pd.errors.ParserError):
        return []


def _query() -> dict:
    if not os.path.exists(RAW_QUERY_JSON):
        return {}
    try:
        with open(RAW_QUERY_JSON, "r", encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, json.JSONDecodeError):
        return {}


def build(limit: int | None = None, use_cache: bool = True) -> dict:
    raw = load_raw_papers()
    logger.info("corpus: %d records from %s", len(raw), os.path.relpath(RAW_DIR, BASE_DIR))

    def progress(done: int, total: int, label: str) -> None:
        if done % 10 == 0 or done == total:
            logger.info("resolving references %d/%d  %s", done, total, label)

    extraction = extract_references(papers=raw, use_cache=use_cache, limit=limit, progress=progress)
    papers = extraction["papers"]
    references = extraction["references"]
    stats = extraction["stats"]

    if not papers:
        raise RuntimeError("no corpus papers found in data/raw/papers.csv")

    # --- citation graph ---------------------------------------------------
    G = slr_graph.build_citation_graph(papers, references)
    scores = slr_graph.pagerank_scores(G)
    metrics = slr_graph.graph_metrics(G)

    for paper in papers:
        pid = paper["pid"]
        paper["pagerank"] = round(scores.get(pid, 0.0), 8)
        paper["in_citations"] = G.in_degree(pid)
        paper["out_citations"] = G.out_degree(pid)

    papers_df = pd.DataFrame(papers).drop(columns=["refs"], errors="ignore")
    references_df = pd.DataFrame(references)
    edges_df = pd.DataFrame(
        [
            {
                "src_pid": u,
                "src_title": G.nodes[u].get("title", ""),
                "dst_pid": v,
                "dst_title": G.nodes[v].get("title", ""),
                "dst_year": G.nodes[v].get("year", ""),
            }
            for u, v in sorted(G.edges)
        ],
        columns=["src_pid", "src_title", "dst_pid", "dst_title", "dst_year"],
    )

    # --- co-citation ------------------------------------------------------
    counts, citer_map = slr_graph.co_citation_pairs(references)
    pairs_df = slr_graph.co_citation_pair_table(counts, references, citer_map, limit=2000)
    journals_df = slr_graph.journal_co_citation(counts, references)
    corpus_pairs_df = slr_graph.corpus_co_citation(G)

    _write_csv(papers_df, DERIVED_PAPERS_CSV)
    _write_csv(references_df, DERIVED_REFERENCES_CSV)
    _write_csv(edges_df, DERIVED_EDGES_CSV)
    _write_csv(pairs_df, DERIVED_COCITATION_PAIRS_CSV)
    _write_csv(journals_df, DERIVED_COCITATION_JOURNALS_CSV)
    _write_csv(corpus_pairs_df, DERIVED_COCITATION_CORPUS_CSV)

    top_journals = journals_df.head(15).to_dict("records")
    top_pairs = pairs_df.head(15).to_dict("records")
    top_papers = slr_graph.top_papers(papers, G, scores, limit=15)
    top_cited_works = (
        references_df.groupby(["ref_openalex_id", "ref_title", "ref_journal"], dropna=False)
        .size()
        .reset_index(name="times_cited_in_corpus")
        .sort_values("times_cited_in_corpus", ascending=False)
        .head(15)
        .to_dict("records")
        if not references_df.empty
        else []
    )

    summary = {
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "dataset": {
            "title": "SLR: deteksi stres / kesehatan mental pada media sosial (2021-2026)",
            "query": _query(),
            "search_log": _search_log(),
        },
        "stats": {
            **stats,
            "corpus_papers": len(papers_df),
            "references_rows": len(references_df),
            "citation_edges": len(edges_df),
            "cocitation_pairs": len(pairs_df),
            "cocitation_journal_rows": len(journals_df),
            "corpus_cocitation_pairs": len(corpus_pairs_df),
        },
        "graph_metrics": metrics,
        "top_journals_by_cocitation": top_journals,
        "top_cocitation_pairs": top_pairs,
        "top_papers_by_pagerank": top_papers,
        "top_cited_works": top_cited_works,
        "errors": extraction["errors"][:50],
    }
    os.makedirs(DERIVED_DIR, exist_ok=True)
    with open(DERIVED_SUMMARY_JSON, "w", encoding="utf-8") as fh:
        json.dump(summary, fh, indent=2, ensure_ascii=False)

    logger.info("wrote %d papers, %d reference rows, %d citation edges, %d co-citation pairs",
                len(papers_df), len(references_df), len(edges_df), len(pairs_df))
    if not journals_df.empty:
        top = journals_df.iloc[0]
        logger.info("highest co-citation journal: %s (weight %s)", top["journal"], top["cocitation_weight"])
    return summary


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--limit", type=int, default=None, help="only process first N corpus papers")
    parser.add_argument("--no-cache", action="store_true", help="ignore the OpenAlex cache")
    parser.add_argument("--allow-fail", action="store_true",
                        help="exit 0 with a warning if the build fails and derived data already exists")
    args = parser.parse_args()

    try:
        build(limit=args.limit, use_cache=not args.no_cache)
        return 0
    except Exception as exc:  # noqa: BLE001
        logger.error("dataset build failed: %s", exc)
        if args.allow_fail and os.path.exists(DERIVED_PAPERS_CSV):
            logger.warning("keeping existing derived data in %s", DERIVED_DIR)
            return 0
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
