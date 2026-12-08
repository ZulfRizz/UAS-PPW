"""
Visualization: network graph and PageRank charts.
Avoid drawing all 150 nodes; use top-N filtering.
"""
import logging
from typing import Optional

import matplotlib
matplotlib.use("Agg")  # non-interactive backend (Streamlit-safe)
import matplotlib.pyplot as plt
import networkx as nx
import pandas as pd

logger = logging.getLogger(__name__)


def plot_network(
    G: nx.DiGraph,
    pagerank_scores: dict[str, float],
    top_n: int = 40,
    seed: int = 42,
    max_labels: int = 10,
) -> plt.Figure:
    """
    Draw directed network for top-N nodes by PageRank.
    
    - Node size = PageRank score
    - Node color = PageRank score
    - Label only top `max_labels` nodes to avoid clutter
    """
    if not pagerank_scores or G.number_of_nodes() == 0:
        fig, ax = plt.subplots(figsize=(8, 5))
        ax.text(0.5, 0.5, "No graph data", ha="center", va="center")
        ax.axis("off")
        return fig

    top_nodes = sorted(pagerank_scores, key=pagerank_scores.get, reverse=True)[:top_n]
    top_nodes = [n for n in top_nodes if n in G]
    H = G.subgraph(top_nodes).copy()

    pos = nx.spring_layout(H, k=0.8, seed=seed, weight=None)
    scores = [pagerank_scores.get(n, 0.0) for n in H.nodes]
    min_s, max_s = (min(scores), max(scores)) if scores else (0.0, 1.0)
    denom = (max_s - min_s) or 1.0
    sizes = [300 + 20000 * ((s - min_s) / denom) for s in scores]

    fig, ax = plt.subplots(figsize=(14, 10))
    nodes = nx.draw_networkx_nodes(
        H, pos, node_size=sizes, node_color=scores, cmap="viridis", ax=ax, alpha=0.9
    )
    nx.draw_networkx_edges(H, pos, alpha=0.25, arrows=True, arrowsize=8, ax=ax)

    label_nodes = sorted(
        (n for n in H.nodes if n in pagerank_scores),
        key=lambda n: pagerank_scores[n],
        reverse=True,
    )[:max_labels]
    labels = {n: n.split("//", 1)[-1][:40] for n in label_nodes}
    nx.draw_networkx_labels(H, pos, labels, font_size=7, ax=ax)

    ax.set_title(f"Link Network of trunojoyo.ac.id (Top {len(H)} pages by PageRank)", fontsize=12)
    ax.axis("off")
    fig.colorbar(nodes, ax=ax, shrink=0.6, label="PageRank score")
    fig.tight_layout()
    return fig


def plot_pagerank_bar(
    ranking_df: pd.DataFrame,
    top_n: int = 20,
) -> plt.Figure:
    """Horizontal bar chart of top-N PageRank scores."""
    if ranking_df is None or ranking_df.empty:
        fig, ax = plt.subplots(figsize=(8, 5))
        ax.text(0.5, 0.5, "No ranking data", ha="center", va="center")
        ax.axis("off")
        return fig

    df = ranking_df.head(top_n).copy()
    df["label"] = df["url"].str.replace(r"^https?://", "", regex=True).str[:60]

    fig, ax = plt.subplots(figsize=(10, 6))
    ax.barh(
        range(len(df) - 1, -1, -1),
        df["pagerank"],
        color="steelblue",
    )
    ax.set_yticks(range(len(df) - 1, -1, -1))
    ax.set_yticklabels(df["label"], fontsize=8)
    ax.set_xlabel("PageRank score")
    ax.set_title(f"Top {len(df)} Pages by PageRank", fontsize=12)
    ax.invert_xaxis()
    fig.tight_layout()
    return fig


def plot_depth_distribution(pages_df: pd.DataFrame) -> plt.Figure:
    """Bar chart of pages per depth level."""
    fig, ax = plt.subplots(figsize=(8, 4))
    if pages_df is None or pages_df.empty or "depth" not in pages_df.columns:
        ax.text(0.5, 0.5, "No data", ha="center", va="center")
        ax.axis("off")
        return fig

    counts = pages_df["depth"].value_counts().sort_index()
    ax.bar(counts.index.astype(str), counts.values, color="teal")
    ax.set_xlabel("Depth")
    ax.set_ylabel("Pages")
    ax.set_title("Pages per Depth Level")
    fig.tight_layout()
    return fig
