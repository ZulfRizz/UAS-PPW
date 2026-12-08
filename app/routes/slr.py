"""Page 1 — SLR citation graph, co-citation ranking and corpus explorer."""
from __future__ import annotations

import io
import os

import pandas as pd
from flask import (
    Blueprint,
    Response,
    abort,
    jsonify,
    render_template,
    request,
    send_file,
)

from config import (
    DERIVED_COCITATION_JOURNALS_CSV,
    DERIVED_COCITATION_PAIRS_CSV,
    DERIVED_EDGES_CSV,
    DERIVED_PAPERS_CSV,
    DERIVED_REFERENCES_CSV,
    RAW_PAPERS_CSV,
)
from slr import graph as slr_graph
from slr.loader import load_dataset
from visualization import slr_charts

bp = Blueprint("slr", __name__)

CHART_NAMES = {
    "citation-network",
    "journal-cocitation",
    "journal-heatmap",
    "year-distribution",
    "top-papers",
}

EXPORTS = {
    "papers": DERIVED_PAPERS_CSV,
    "references": DERIVED_REFERENCES_CSV,
    "citation-edges": DERIVED_EDGES_CSV,
    "cocitation-pairs": DERIVED_COCITATION_PAIRS_CSV,
    "cocitation-journals": DERIVED_COCITATION_JOURNALS_CSV,
}


def _int_arg(name: str, default: int, low: int, high: int) -> int:
    try:
        value = int(request.args.get(name, default))
    except (TypeError, ValueError):
        value = default
    return max(low, min(high, value))


def _png(fig) -> Response:
    buffer = io.BytesIO()
    fig.savefig(buffer, format="png", dpi=140, bbox_inches="tight")
    import matplotlib.pyplot as plt

    plt.close(fig)
    buffer.seek(0)
    return Response(buffer.getvalue(), mimetype="image/png",
                    headers={"Cache-Control": "public, max-age=300"})


@bp.route("/")
def index():
    ds = load_dataset()
    if not ds.ready:
        return render_template("index.html", ds=ds, missing=True)

    summary = ds.summary or {}
    stats = summary.get("stats", {})
    top_journals = ds.cocitation_journals.head(15).to_dict("records") if not ds.cocitation_journals.empty else []
    top_pairs = ds.cocitation_pairs.head(15).to_dict("records") if not ds.cocitation_pairs.empty else []
    top_papers = (
        ds.papers.sort_values("pagerank", ascending=False).head(12).to_dict("records")
        if not ds.papers.empty
        else []
    )
    top_cited = summary.get("top_cited_works", [])
    metrics = summary.get("graph_metrics", {})
    dataset_info = summary.get("dataset", {})

    return render_template(
        "index.html",
        ds=ds,
        missing=False,
        stats=stats,
        metrics=metrics,
        top_journals=top_journals,
        top_pairs=top_pairs,
        top_papers=top_papers,
        top_cited=top_cited,
        dataset_info=dataset_info,
        highest=top_journals[0] if top_journals else None,
    )


@bp.route("/papers")
def papers():
    ds = load_dataset()
    query = request.args.get("q", "").strip()
    year = request.args.get("year", "").strip()
    journal = request.args.get("journal", "").strip()
    sort = request.args.get("sort", "pagerank")

    filtered = ds.filter_papers(query=query, year=year, journal=journal)
    if sort == "year":
        filtered = filtered.sort_values("year", ascending=False)
    elif sort == "refs":
        filtered = filtered.sort_values("ref_count", ascending=False)
    elif sort == "title":
        filtered = filtered.sort_values("title")
    else:
        filtered = filtered.sort_values("pagerank", ascending=False)

    years = sorted(ds.papers["year"].astype(str).unique().tolist(), reverse=True) if not ds.papers.empty else []
    journals = sorted(ds.papers["journal"].dropna().unique().tolist()) if not ds.papers.empty else []

    return render_template(
        "papers.html",
        ds=ds,
        rows=filtered.head(500).to_dict("records"),
        total=len(filtered),
        query=query,
        year=year,
        journal=journal,
        sort=sort,
        years=years,
        journals=journals,
    )


@bp.route("/paper/<pid>")
def paper(pid: str):
    ds = load_dataset()
    row = ds.paper(pid)
    if not row:
        abort(404)
    references = ds.paper_references(pid)
    cites = [ds.paper(r) for r in row.get("cites", [])] if row.get("cites") else []
    cited_by_rows = [ds.paper(p) for p in row.get("cited_by", [])] if row.get("cited_by") else []

    co_rows = pd.DataFrame()
    if not ds.cocitation_corpus.empty:
        co_rows = ds.cocitation_corpus[
            (ds.cocitation_corpus["pid_a"] == pid) | (ds.cocitation_corpus["pid_b"] == pid)
        ].head(20)

    return render_template(
        "paper.html",
        ds=ds,
        paper=row,
        references=references.to_dict("records"),
        cites=[c for c in [cites] if c],
        cited_by=[c for c in cited_by_rows if c],
        co_citations=co_rows.to_dict("records"),
    )


@bp.route("/method")
def method():
    ds = load_dataset()
    return render_template("method.html", ds=ds, summary=ds.summary or {})


@bp.route("/chart/<name>.png")
def chart(name: str):
    if name not in CHART_NAMES:
        abort(404)
    ds = load_dataset()
    if not ds.ready:
        abort(404)

    top_n = _int_arg("top_n", 15, 5, 40)

    if name == "citation-network":
        nodes = _int_arg("top_n", 60, 10, 150)
        fig = slr_charts.plot_citation_network(ds.graph, ds.scores, top_n=nodes,
                                               max_labels=min(20, nodes))
    elif name == "journal-cocitation":
        fig = slr_charts.plot_journal_cocitation_bar(ds.cocitation_journals, top_n=top_n)
    elif name == "journal-heatmap":
        journals = ds.cocitation_journals["journal"].head(12).tolist() if not ds.cocitation_journals.empty else []
        fig = slr_charts.plot_journal_cocitation_heatmap(ds.cocitation_pairs, journals)
    elif name == "year-distribution":
        fig = slr_charts.plot_year_distribution(ds.papers)
    else:
        fig = slr_charts.plot_top_papers_bar(ds.papers, top_n=top_n)

    return _png(fig)


@bp.route("/api/graph")
def api_graph():
    ds = load_dataset()
    max_nodes = _int_arg("max_nodes", 200, 10, 500)
    payload = slr_graph.graph_to_json(ds.graph, ds.scores, max_nodes=max_nodes) if ds.graph else {"nodes": [], "edges": []}
    payload["metrics"] = slr_graph.graph_metrics(ds.graph) if ds.graph else {}
    return jsonify(payload)


@bp.route("/api/summary")
def api_summary():
    ds = load_dataset()
    return jsonify(
        {
            "ready": ds.ready,
            "papers": ds.paper_count,
            "references": ds.reference_count,
            "top_journal": ds.top_journal,
            "summary": ds.summary,
        }
    )


@bp.route("/export/<name>.csv")
def export(name: str):
    path = EXPORTS.get(name)
    if not path or not os.path.exists(path):
        abort(404)
    return send_file(path, as_attachment=True, download_name=f"slr-{name}.csv")


@bp.route("/export/raw-papers.csv")
def export_raw():
    if not os.path.exists(RAW_PAPERS_CSV):
        abort(404)
    return send_file(RAW_PAPERS_CSV, as_attachment=True, download_name="slr-raw-papers.csv")
