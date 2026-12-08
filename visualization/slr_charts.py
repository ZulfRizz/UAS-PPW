"""Matplotlib figures for the SLR citation / co-citation page (server-side PNG)."""
from __future__ import annotations

import logging

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import networkx as nx  # noqa: E402
import pandas as pd  # noqa: E402

logger = logging.getLogger(__name__)

INK = "#0f172a"
ACCENT = "#2563eb"
MUTED = "#94a3b8"


def _empty(message: str = "No data") -> plt.Figure:
    fig, ax = plt.subplots(figsize=(8, 4.5))
    ax.text(0.5, 0.5, message, ha="center", va="center", color=MUTED, fontsize=12)
    ax.axis("off")
    fig.tight_layout()
    return fig


def plot_citation_network(
    G: nx.DiGraph,
    scores: dict[str, float],
    top_n: int = 60,
    max_labels: int = 15,
) -> plt.Figure:
    """Citation network of the corpus papers, sized/coloured by PageRank."""
    if G is None or G.number_of_nodes() == 0:
        return _empty("Citation graph is empty")

    ranked = sorted(G.nodes, key=lambda n: scores.get(n, 0.0), reverse=True)
    keep = [n for n in ranked if G.degree(n) > 0][:top_n] or ranked[:top_n]
    H = G.subgraph(keep).copy()
    if H.number_of_nodes() == 0:
        return _empty("Citation graph is empty")

    pos = nx.spring_layout(H, k=1.1, seed=42, iterations=80)
    values = [scores.get(n, 0.0) for n in H.nodes]
    lo, hi = (min(values), max(values)) if values else (0.0, 1.0)
    span = (hi - lo) or 1.0
    sizes = [120 + 2200 * ((v - lo) / span) for v in values]

    fig, ax = plt.subplots(figsize=(13, 9))
    nodes = nx.draw_networkx_nodes(
        H, pos, node_size=sizes, node_color=values, cmap="viridis", alpha=0.92, ax=ax,
        linewidths=0.6, edgecolors="white",
    )
    nx.draw_networkx_edges(
        H, pos, alpha=0.25, arrows=True, arrowsize=7, width=0.8, ax=ax,
        connectionstyle="arc3,rad=0.08",
    )
    labels = {n: f"{n} · {(H.nodes[n].get('title') or '')[:38]}" for n in ranked[:max_labels] if n in H}
    nx.draw_networkx_labels(H, pos, labels, font_size=6.5, ax=ax)
    ax.set_title(
        f"Citation network — top {H.number_of_nodes()} papers by PageRank "
        f"({G.number_of_nodes()} nodes / {G.number_of_edges()} edges)",
        fontsize=12, color=INK,
    )
    ax.axis("off")
    fig.colorbar(nodes, ax=ax, shrink=0.55, label="PageRank")
    fig.tight_layout()
    return fig


def plot_journal_cocitation_bar(df: pd.DataFrame, top_n: int = 15) -> plt.Figure:
    """Ranking of journals by total co-citation weight (the headline metric)."""
    if df is None or df.empty:
        return _empty("No co-citation data")
    data = df.head(top_n).iloc[::-1]
    labels = [str(j)[:48] for j in data["journal"]]
    values = data["cocitation_weight"].astype(float)

    fig, ax = plt.subplots(figsize=(10, 0.45 * len(data) + 2))
    bars = ax.barh(range(len(data)), values, color=ACCENT, alpha=0.85)
    ax.set_yticks(range(len(data)))
    ax.set_yticklabels(labels, fontsize=8)
    ax.set_xlabel("Total co-citation weight", color=INK)
    ax.set_title(f"Top {len(data)} journals by co-citation weight", fontsize=12, color=INK)
    ax.grid(axis="x", alpha=0.2, linestyle=":")
    for bar, value in zip(bars, values):
        ax.text(value, bar.get_y() + bar.get_height() / 2, f" {int(value):,}",
                va="center", fontsize=7, color=INK)
    fig.tight_layout()
    return fig


def plot_journal_cocitation_heatmap(
    pairs_df: pd.DataFrame,
    journals: list[str],
    max_journals: int = 12,
) -> plt.Figure:
    """Co-citation matrix between the strongest journals."""
    if pairs_df is None or pairs_df.empty or not journals:
        return _empty("No co-citation matrix")
    names = journals[:max_journals]
    index = {name: i for i, name in enumerate(names)}
    matrix = [[0] * len(names) for _ in names]

    for row in pairs_df.to_dict("records"):
        ja = row.get("ref_a_journal", "")
        jb = row.get("ref_b_journal", "")
        if ja in index and jb in index:
            weight = int(float(row.get("count", 0)))
            matrix[index[ja]][index[jb]] += weight
            if ja != jb:
                matrix[index[jb]][index[ja]] += weight

    fig, ax = plt.subplots(figsize=(9, 8))
    im = ax.imshow(matrix, cmap="Blues")
    ax.set_xticks(range(len(names)))
    ax.set_yticks(range(len(names)))
    short = [n[:26] + ("…" if len(n) > 26 else "") for n in names]
    ax.set_xticklabels(short, rotation=45, ha="right", fontsize=7)
    ax.set_yticklabels(short, fontsize=7)
    ax.set_title("Journal co-citation matrix (top pairs)", fontsize=12, color=INK)
    fig.colorbar(im, ax=ax, shrink=0.7, label="co-citation weight")
    fig.tight_layout()
    return fig


def plot_year_distribution(papers_df: pd.DataFrame) -> plt.Figure:
    if papers_df is None or papers_df.empty or "year" not in papers_df.columns:
        return _empty("No corpus data")
    counts = papers_df["year"].astype(str).value_counts().sort_index()
    fig, ax = plt.subplots(figsize=(8, 4))
    ax.bar(counts.index, counts.values, color=ACCENT, alpha=0.85)
    ax.set_xlabel("Publication year")
    ax.set_ylabel("Corpus papers")
    ax.set_title("Corpus distribution by year", fontsize=12, color=INK)
    ax.grid(axis="y", alpha=0.2, linestyle=":")
    fig.tight_layout()
    return fig


def plot_top_papers_bar(papers_df: pd.DataFrame, top_n: int = 15) -> plt.Figure:
    """Top corpus papers by PageRank on the citation graph."""
    if papers_df is None or papers_df.empty or "pagerank" not in papers_df.columns:
        return _empty("No PageRank data")
    data = papers_df.sort_values("pagerank", ascending=False).head(top_n).iloc[::-1]
    labels = [f"{row.pid} · {str(row.title)[:44]}" for row in data.itertuples()]
    fig, ax = plt.subplots(figsize=(10, 0.45 * len(data) + 2))
    ax.barh(range(len(data)), data["pagerank"].astype(float), color="#0ea5e9", alpha=0.85)
    ax.set_yticks(range(len(data)))
    ax.set_yticklabels(labels, fontsize=7.5)
    ax.set_xlabel("PageRank on citation graph")
    ax.set_title(f"Top {len(data)} corpus papers by PageRank", fontsize=12, color=INK)
    ax.grid(axis="x", alpha=0.2, linestyle=":")
    fig.tight_layout()
    return fig
