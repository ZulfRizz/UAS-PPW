"""
Directed graph builder from crawl results.
Each URL is a node; each hyperlink is a directed edge.
"""
import networkx as nx

from crawler.engine import CrawlResult


def build_graph(crawl_result: CrawlResult) -> nx.DiGraph:
    """
    Build directed graph from crawl result.
    
    - Nodes: all URLs that were visited OR appear as link targets
    - Edges: (source_url, target_url) for each discovered hyperlink
    - Node attributes: depth, fetched, status_code, title, error, is_target_only
    """
    G = nx.DiGraph()

    # Add all pages as nodes with metadata
    for page in crawl_result.pages:
        G.add_node(
            page.url,
            url=page.url,
            depth=page.depth,
            fetched=page.fetched,
            status_code=page.status_code,
            title=page.title,
            error=page.error,
            fetch_time=page.fetch_time,
            out_links=page.out_links,
            is_target_only=False,
        )

    # Add target-only nodes (found as links but never fetched)
    for target in crawl_result.edge_targets_only:
        if target not in G:
            G.add_node(
                target,
                url=target,
                depth=-1,
                fetched=False,
                status_code=None,
                title="",
                error="Target only (not fetched)",
                fetch_time=0.0,
                out_links=0,
                is_target_only=True,
            )

    # Add directed edges (hyperlinks)
    for source, target in crawl_result.edges:
        if source in G and target in G:
            G.add_edge(source, target)

    return G
