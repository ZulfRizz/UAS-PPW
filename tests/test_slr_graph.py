"""Unit tests for the citation graph / co-citation pipeline (no network)."""
from __future__ import annotations

import os
import sys

import networkx as nx

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from slr import graph as slr_graph  # noqa: E402


def _papers():
    return [
        {"pid": "P001", "title": "Paper A", "year": 2022, "journal": "J1", "doi": "10.1/a",
         "openalex_id": "W1", "ref_count": 2},
        {"pid": "P002", "title": "Paper B", "year": 2023, "journal": "J2", "doi": "10.1/b",
         "openalex_id": "W2", "ref_count": 2},
        {"pid": "P003", "title": "Paper C", "year": 2024, "journal": "J3", "doi": "10.1/c",
         "openalex_id": "W3", "ref_count": 1},
    ]


def _references():
    # P001 cites W2 (=P002) and W9 ; P002 cites W3 (=P003) and W9 ; P003 cites W9
    return [
        {"pid": "P001", "ref_openalex_id": "W2", "ref_doi": "", "ref_title": "Paper B",
         "ref_year": 2023, "ref_journal": "J2", "ref_cited_by": 10},
        {"pid": "P001", "ref_openalex_id": "W9", "ref_doi": "", "ref_title": "Shared",
         "ref_year": 2019, "ref_journal": "J9", "ref_cited_by": 99},
        {"pid": "P002", "ref_openalex_id": "W3", "ref_doi": "", "ref_title": "Paper C",
         "ref_year": 2024, "ref_journal": "J3", "ref_cited_by": 5},
        {"pid": "P002", "ref_openalex_id": "W9", "ref_doi": "", "ref_title": "Shared",
         "ref_year": 2019, "ref_journal": "J9", "ref_cited_by": 99},
        {"pid": "P003", "ref_openalex_id": "W9", "ref_doi": "", "ref_title": "Shared",
         "ref_year": 2019, "ref_journal": "J9", "ref_cited_by": 99},
    ]


def test_citation_edges_only_inside_corpus():
    G = slr_graph.build_citation_graph(_papers(), _references())
    assert isinstance(G, nx.DiGraph)
    assert set(G.nodes) == {"P001", "P002", "P003"}
    assert set(G.edges) == {("P001", "P002"), ("P002", "P003")}
    assert G.in_degree("P002") == 1
    assert G.out_degree("P001") == 1


def test_pagerank_is_a_distribution():
    G = slr_graph.build_citation_graph(_papers(), _references())
    scores = slr_graph.pagerank_scores(G)
    assert set(scores) == {"P001", "P002", "P003"}
    assert abs(sum(scores.values()) - 1.0) < 1e-6
    assert all(score > 0 for score in scores.values())


def test_pagerank_prefers_most_cited_node():
    papers = _papers()
    refs = [
        {"pid": "P001", "ref_openalex_id": "W3", "ref_doi": "", "ref_title": "Paper C",
         "ref_year": 2024, "ref_journal": "J3", "ref_cited_by": 5},
        {"pid": "P002", "ref_openalex_id": "W3", "ref_doi": "", "ref_title": "Paper C",
         "ref_year": 2024, "ref_journal": "J3", "ref_cited_by": 5},
        {"pid": "P003", "ref_openalex_id": "W2", "ref_doi": "", "ref_title": "Paper B",
         "ref_year": 2023, "ref_journal": "J2", "ref_cited_by": 10},
    ]
    G = slr_graph.build_citation_graph(papers, refs)
    scores = slr_graph.pagerank_scores(G)
    assert scores["P003"] > scores["P002"] > scores["P001"]


def test_co_citation_counts_shared_references():
    counts, citer_map = slr_graph.co_citation_pairs(_references())
    # (W2, W9) cited together by P001 ; (W3, W9) by P002
    assert counts[("W2", "W9")] == 1
    assert counts[("W3", "W9")] == 1
    assert citer_map[("W2", "W9")] == {"P001"}


def test_journal_ranking_prefers_most_shared_journal():
    counts, _ = slr_graph.co_citation_pairs(_references())
    journals = slr_graph.journal_co_citation(counts, _references())
    top = journals.iloc[0]
    assert top["journal"] == "J9"
    assert int(top["cocitation_weight"]) == 2
    row_j2 = journals[journals["journal"] == "J2"].iloc[0]
    assert row_j2["top_partner"] == "J9"


def test_pair_table_has_titles_and_citing_papers():
    counts, citer_map = slr_graph.co_citation_pairs(_references())
    table = slr_graph.co_citation_pair_table(counts, _references(), citer_map, limit=10)
    assert {"ref_a_title", "ref_b_title", "count", "citing_papers"} <= set(table.columns)
    assert (table["count"] >= 1).all()


def test_corpus_co_citation_pairs():
    G = slr_graph.build_citation_graph(_papers(), _references())
    df = slr_graph.corpus_co_citation(G)
    # P001 cites only P002 -> no pair; no node cites two corpus papers
    assert df.empty


def test_graph_metrics_keys():
    G = slr_graph.build_citation_graph(_papers(), _references())
    metrics = slr_graph.graph_metrics(G)
    for key in ("nodes", "edges", "density", "isolated_nodes", "weak_components",
                "strong_components", "largest_weak_component"):
        assert key in metrics
    assert metrics["nodes"] == 3
    assert metrics["edges"] == 2
