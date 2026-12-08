"""
Graph metrics and statistics
"""
import networkx as nx


def compute_metrics(G: nx.DiGraph) -> dict:
    """Compute summary metrics for a directed graph."""
    n = G.number_of_nodes()
    e = G.number_of_edges()
    
    metrics = {
        "nodes": n,
        "edges": e,
        "density": nx.density(G) if n > 0 else 0.0,
    }
    
    if n > 0:
        degrees = dict(G.degree())
        in_degs = dict(G.in_degree())
        out_degs = dict(G.out_degree())
        
        metrics["avg_degree"] = sum(degrees.values()) / n
        metrics["max_in_degree"] = max(in_degs.values()) if in_degs else 0
        metrics["max_out_degree"] = max(out_degs.values()) if out_degs else 0
        
        weakly = list(nx.weakly_connected_components(G))
        strongly = list(nx.strongly_connected_components(G))
        metrics["weakly_connected_components"] = len(weakly)
        metrics["strongly_connected_components"] = len(strongly)
        metrics["largest_wcc_size"] = max((len(c) for c in weakly), default=0)
        metrics["largest_scc_size"] = max((len(c) for c in strongly), default=0)
    else:
        metrics.update({
            "avg_degree": 0.0,
            "max_in_degree": 0,
            "max_out_degree": 0,
            "weakly_connected_components": 0,
            "strongly_connected_components": 0,
            "largest_wcc_size": 0,
            "largest_scc_size": 0,
        })
    
    return metrics


def count_fetched_vs_targets(G: nx.DiGraph) -> dict:
    """Count fetched pages vs target-only nodes."""
    fetched = 0
    target_only = 0
    
    for _, data in G.nodes(data=True):
        if data.get("fetched"):
            fetched += 1
        elif data.get("is_target_only"):
            target_only += 1
        else:
            target_only += 1  # failed fetch, non-fetched
    
    return {
        "fetched_nodes": fetched,
        "target_or_failed_nodes": target_only,
    }
