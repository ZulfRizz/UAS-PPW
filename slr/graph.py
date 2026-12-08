"""
Citation graph + co-citation analysis for the SLR corpus.

Definitions used (keep them identical in the UI / report):

* Citation edge  A -> B : paper A's reference list contains corpus paper B.
* Co-citation   (X, Y)  : X and Y appear together in the reference list of at
  least one corpus paper. Weight = number of corpus papers citing both.
* Journal co-citation   : the same pairs aggregated by the journal/source of the
  cited works. Journal weight = sum of the weights of every co-citation pair
  that involves that journal (a within-journal pair counts once).
"""
from __future__ import annotations

import itertools
from collections import Counter, defaultdict
from typing import Iterable, Optional

import networkx as nx
import pandas as pd

from config import PAGERANK_ALPHA, PAGERANK_MAX_ITER, PAGERANK_TOL
from slr.references import normalize_doi, openalex_id

UNKNOWN_JOURNAL = "Unknown / other"


# ---------------------------------------------------------------------------
# citation graph among corpus papers
# ---------------------------------------------------------------------------
def build_citation_graph(papers: list[dict], references: list[dict]) -> nx.DiGraph:
    """Directed graph where nodes are corpus papers and edges are citations."""
    G = nx.DiGraph()
    by_openalex = {p.get("openalex_id"): p["pid"] for p in papers if p.get("openalex_id")}
    by_doi = {normalize_doi(p.get("doi")): p["pid"] for p in papers if p.get("doi")}

    for paper in papers:
        G.add_node(
            paper["pid"],
            title=paper.get("title", ""),
            year=paper.get("year", ""),
            journal=paper.get("journal", ""),
            doi=paper.get("doi", ""),
            ref_count=paper.get("ref_count", 0),
        )

    for ref in references:
        target = by_openalex.get(ref.get("ref_openalex_id", ""))
        if not target:
            target = by_doi.get(normalize_doi(ref.get("ref_doi", "")))
        source = ref["pid"]
        if target and target != source:
            G.add_edge(source, target)

    return G


def pagerank_scores(G: nx.DiGraph) -> dict[str, float]:
    """PageRank on the citation graph (influence by being cited)."""
    if G.number_of_nodes() == 0:
        return {}
    if G.number_of_edges() == 0:
        return {node: 1.0 / G.number_of_nodes() for node in G.nodes}
    return nx.pagerank(G, alpha=PAGERANK_ALPHA, max_iter=PAGERANK_MAX_ITER, tol=PAGERANK_TOL)


# ---------------------------------------------------------------------------
# co-citation
# ---------------------------------------------------------------------------
def co_citation_pairs(references: list[dict]) -> tuple[Counter, dict[str, set[str]]]:
    """
    Count co-citation pairs of cited works.

    Returns (Counter[(id_a, id_b)] -> weight, {pair_key: set(citing pids)}).
    """
    per_paper: dict[str, set[str]] = defaultdict(set)
    for ref in references:
        rid = ref.get("ref_openalex_id") or normalize_doi(ref.get("ref_doi"))
        if rid:
            per_paper[ref["pid"]].add(rid)

    counts: Counter = Counter()
    citer_map: dict[tuple[str, str], set[str]] = defaultdict(set)
    for pid, ref_ids in per_paper.items():
        for a, b in itertools.combinations(sorted(ref_ids), 2):
            counts[(a, b)] += 1
            citer_map[(a, b)].add(pid)
    return counts, citer_map


def _reference_index(references: list[dict]) -> dict[str, dict]:
    index: dict[str, dict] = {}
    for ref in references:
        rid = ref.get("ref_openalex_id") or normalize_doi(ref.get("ref_doi"))
        if not rid:
            continue
        current = index.get(rid)
        if current is None or (not current.get("ref_title") and ref.get("ref_title")):
            index[rid] = {
                "ref_openalex_id": rid,
                "ref_title": ref.get("ref_title", ""),
                "ref_year": ref.get("ref_year", ""),
                "ref_journal": ref.get("ref_journal") or UNKNOWN_JOURNAL,
                "ref_doi": ref.get("ref_doi", ""),
                "ref_cited_by": ref.get("ref_cited_by", 0),
            }
    return index


def co_citation_pair_table(
    counts: Counter,
    references: list[dict],
    citer_map: Optional[dict[tuple[str, str], set[str]]] = None,
    limit: Optional[int] = None,
) -> pd.DataFrame:
    """DataFrame of co-citation pairs, strongest first."""
    index = _reference_index(references)
    rows = []
    for (a, b), weight in counts.most_common(limit):
        ref_a = index.get(a, {})
        ref_b = index.get(b, {})
        rows.append(
            {
                "ref_a_id": a,
                "ref_a_title": ref_a.get("ref_title", ""),
                "ref_a_journal": ref_a.get("ref_journal", UNKNOWN_JOURNAL),
                "ref_b_id": b,
                "ref_b_title": ref_b.get("ref_title", ""),
                "ref_b_journal": ref_b.get("ref_journal", UNKNOWN_JOURNAL),
                "count": weight,
                "citing_papers": len(citer_map.get((a, b), ())) if citer_map else "",
            }
        )
    return pd.DataFrame(rows)


def journal_co_citation(
    counts: Counter,
    references: list[dict],
) -> pd.DataFrame:
    """Aggregate co-citation weights per journal/source of the cited works."""
    index = _reference_index(references)
    journal_of = {rid: (meta.get("ref_journal") or UNKNOWN_JOURNAL) for rid, meta in index.items()}

    # merge spelling variants case-insensitively
    canonical: dict[str, str] = {}
    for name in set(journal_of.values()):
        canonical.setdefault(name.lower().strip(), name)
    journal_of = {rid: canonical.get(j.lower().strip(), j) for rid, j in journal_of.items()}

    journal_pairs: Counter = Counter()
    unique_refs: dict[str, set[str]] = defaultdict(set)
    self_weight: Counter = Counter()
    partners: dict[str, Counter] = defaultdict(Counter)

    for (a, b), weight in counts.items():
        ja = journal_of.get(a, UNKNOWN_JOURNAL)
        jb = journal_of.get(b, UNKNOWN_JOURNAL)
        unique_refs[ja].add(a)
        unique_refs[jb].add(b)
        if ja == jb:
            journal_pairs[(ja, ja)] += weight
            self_weight[ja] += weight
            continue
        key = tuple(sorted((ja, jb)))
        journal_pairs[key] += weight
        partners[ja][jb] += weight
        partners[jb][ja] += weight

    total: Counter = Counter()
    pair_count: Counter = Counter()
    for (ja, jb), weight in journal_pairs.items():
        total[ja] += weight
        total[jb] += weight
        pair_count[ja] += 1
        pair_count[jb] += 1

    rows = []
    for journal, weight in total.most_common():
        top_partner, top_weight = ("", 0)
        if partners[journal]:
            top_partner, top_weight = partners[journal].most_common(1)[0]
        rows.append(
            {
                "journal": journal,
                "cocitation_weight": weight,
                "journal_pairs": pair_count[journal],
                "unique_cited_works": len(unique_refs[journal]),
                "within_journal_weight": self_weight[journal],
                "top_partner": top_partner,
                "top_partner_weight": top_weight,
            }
        )
    return pd.DataFrame(rows)


def corpus_co_citation(G: nx.DiGraph) -> pd.DataFrame:
    """Co-citation among corpus papers themselves (cited together by a 3rd paper)."""
    counts: Counter = Counter()
    for node in G.nodes:
        cited = sorted(G.successors(node))
        for a, b in itertools.combinations(cited, 2):
            counts[(a, b)] += 1
    rows = []
    for (a, b), weight in counts.most_common():
        rows.append(
            {
                "pid_a": a,
                "title_a": G.nodes[a].get("title", ""),
                "pid_b": b,
                "title_b": G.nodes[b].get("title", ""),
                "count": weight,
            }
        )
    return pd.DataFrame(rows)


# ---------------------------------------------------------------------------
# graph metrics for the UI
# ---------------------------------------------------------------------------
def graph_metrics(G: nx.DiGraph) -> dict:
    n = G.number_of_nodes()
    e = G.number_of_edges()
    metrics = {
        "nodes": n,
        "edges": e,
        "density": round(nx.density(G), 6) if n > 1 else 0.0,
        "avg_degree": round((2 * e / n), 4) if n else 0.0,
        "isolated_nodes": sum(1 for node in G.nodes if G.degree(node) == 0),
        "reciprocity": round(nx.reciprocity(G), 4) if e else 0.0,
        "weak_components": nx.number_weakly_connected_components(G) if n else 0,
        "strong_components": nx.number_strongly_connected_components(G) if n else 0,
    }
    if n:
        weak = list(nx.weakly_connected_components(G))
        strong = list(nx.strongly_connected_components(G))
        metrics["largest_weak_component"] = max((len(c) for c in weak), default=0)
        metrics["largest_strong_component"] = max((len(c) for c in strong), default=0)
        metrics["max_in_degree"] = max(dict(G.in_degree()).values())
        metrics["max_out_degree"] = max(dict(G.out_degree()).values())
    else:
        metrics.update(
            {
                "largest_weak_component": 0,
                "largest_strong_component": 0,
                "max_in_degree": 0,
                "max_out_degree": 0,
            }
        )
    return metrics


def graph_to_json(G: nx.DiGraph, scores: Optional[dict[str, float]] = None, max_nodes: int = 300) -> dict:
    """Compact node/edge payload for the browser (top nodes by PageRank)."""
    scores = scores or {}
    if G.number_of_nodes() > max_nodes:
        keep = sorted(G.nodes, key=lambda n: scores.get(n, 0.0), reverse=True)[:max_nodes]
    else:
        keep = list(G.nodes)
    keep_set = set(keep)
    nodes = [
        {
            "id": n,
            "label": (G.nodes[n].get("title") or n)[:90],
            "year": G.nodes[n].get("year", ""),
            "journal": G.nodes[n].get("journal", ""),
            "score": round(scores.get(n, 0.0), 8),
            "in_degree": G.in_degree(n),
            "out_degree": G.out_degree(n),
        }
        for n in keep
    ]
    edges = [
        {"source": u, "target": v}
        for u, v in G.edges
        if u in keep_set and v in keep_set
    ]
    return {"nodes": nodes, "edges": edges, "truncated": len(keep) < G.number_of_nodes()}


def top_papers(
    papers: Iterable[dict],
    G: nx.DiGraph,
    scores: dict[str, float],
    limit: int = 10,
) -> list[dict]:
    """Corpus papers ranked by PageRank on the citation graph."""
    paper_by_pid = {p["pid"]: p for p in papers}
    rows = []
    for pid, score in sorted(scores.items(), key=lambda item: item[1], reverse=True)[:limit]:
        paper = paper_by_pid.get(pid, {})
        rows.append(
            {
                "pid": pid,
                "title": paper.get("title", ""),
                "year": paper.get("year", ""),
                "journal": paper.get("journal", ""),
                "pagerank": round(score, 6),
                "in_degree": G.in_degree(pid),
                "out_degree": G.out_degree(pid),
                "ref_count": paper.get("ref_count", 0),
            }
        )
    return rows
