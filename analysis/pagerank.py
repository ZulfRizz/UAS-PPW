"""
PageRank computation and ranking
"""
import networkx as nx
import pandas as pd
from typing import Optional

from config import PAGERANK_ALPHA, PAGERANK_MAX_ITER, PAGERANK_TOL


def compute_pagerank(
    G: nx.DiGraph,
    alpha: float = PAGERANK_ALPHA,
    max_iter: int = PAGERANK_MAX_ITER,
    tol: float = PAGERANK_TOL,
) -> dict[str, float]:
    """
    Compute PageRank scores for all nodes in graph.
    
    Handles empty graph and single-node graph safely.
    Returns dict mapping URL -> score (normalized as NetworkX output).
    """
    if G.number_of_nodes() == 0:
        return {}

    return nx.pagerank(
        G,
        alpha=alpha,
        max_iter=max_iter,
        tol=tol
    )


def build_ranking(
    G: nx.DiGraph,
    pagerank_scores: dict[str, float],
    top_n: Optional[int] = None,
) -> pd.DataFrame:
    """
    Build ranking DataFrame from PageRank scores.
    
    Columns: rank, url, pagerank, depth, status, in_degree, out_degree
    """
    if not pagerank_scores:
        return pd.DataFrame(columns=[
            "rank", "url", "pagerank", "depth", "status",
            "in_degree", "out_degree"
        ])

    rows = []
    for url, score in pagerank_scores.items():
        node_data = G.nodes[url]
        rows.append({
            "url": url,
            "pagerank": score,
            "depth": node_data.get("depth", -1),
            "status": "fetched" if node_data.get("fetched") else "target_only",
            "in_degree": G.in_degree(url),
            "out_degree": G.out_degree(url),
        })

    df = pd.DataFrame(rows)
    df = df.sort_values("pagerank", ascending=False).reset_index(drop=True)
    df.insert(0, "rank", range(1, len(df) + 1))

    if top_n is not None and top_n > 0:
        df = df.head(top_n).copy()

    return df


def aggregate_by_subdomain(
    ranking_df: pd.DataFrame,
) -> pd.DataFrame:
    """
    Optional: aggregate PageRank scores per subdomain.
    
    IMPORTANT: This is SUM of page-level PageRank, NOT PageRank recomputed
    on a subdomain graph. It is only a summary view.
    """
    from urllib.parse import urlparse
    
    df = ranking_df.copy()
    df["subdomain"] = df["url"].apply(lambda u: urlparse(u).hostname or "")
    
    agg = (
        df.groupby("subdomain")
        .agg(
            pagerank_sum=("pagerank", "sum"),
            page_count=("url", "count"),
            max_page_pagerank=("pagerank", "max"),
        )
        .sort_values("pagerank_sum", ascending=False)
        .reset_index()
    )
    agg.insert(0, "rank", range(1, len(agg) + 1))
    return agg
