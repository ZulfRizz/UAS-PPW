"""Page 2 — website crawler (trunojoyo.ac.id) + PageRank, ported from the Streamlit app."""
from __future__ import annotations

import io
import os

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import pandas as pd  # noqa: E402
from flask import (
    Blueprint,
    Response,
    abort,
    jsonify,
    render_template,
    request,
    send_file,
)

from app.jobs import get_job, start_crawl
from config import (
    ALLOWED_DOMAIN,
    DATA_DIR,
    MAX_DEPTH,
    MAX_PAGES,
    OUTPUT_EDGES_CSV,
    OUTPUT_METADATA_JSON,
    OUTPUT_PAGES_CSV,
    OUTPUT_PAGERANK_CSV,
)
from services.crawl_service import export_results
from utils.validators import validate_crawl_params, validate_seed_url
from visualization.charts import plot_depth_distribution, plot_network, plot_pagerank_bar

bp = Blueprint("pagerank", __name__, url_prefix="/pagerank")


def _png(fig) -> Response:
    buffer = io.BytesIO()
    fig.savefig(buffer, format="png", dpi=140, bbox_inches="tight")
    plt.close(fig)
    buffer.seek(0)
    return Response(buffer.getvalue(), mimetype="image/png")


@bp.route("/")
def index():
    return render_template(
        "pagerank.html",
        allowed_domain=ALLOWED_DOMAIN,
        max_pages=MAX_PAGES,
        max_depth=MAX_DEPTH,
    )


@bp.route("/api/crawl", methods=["POST"])
def api_crawl():
    payload = request.get_json(silent=True) or {}
    raw_seeds = payload.get("seeds", "")
    if isinstance(raw_seeds, str):
        seeds = [s.strip() for s in raw_seeds.replace("\n", ",").split(",") if s.strip()]
    elif isinstance(raw_seeds, list):
        seeds = [str(s).strip() for s in raw_seeds if str(s).strip()]
    else:
        seeds = []

    if not seeds:
        return jsonify(error="Seed URL kosong."), 400

    valid, errors = [], []
    for seed in seeds:
        ok, message = validate_seed_url(seed)
        (valid if ok else errors).append(seed if ok else f"{seed} — {message}")

    if not valid:
        return jsonify(error="Tidak ada seed URL yang valid.", details=errors), 400

    try:
        max_pages = int(payload.get("max_pages", MAX_PAGES))
        max_depth = int(payload.get("max_depth", MAX_DEPTH))
    except (TypeError, ValueError):
        return jsonify(error="max_pages / max_depth harus berupa angka."), 400

    ok, message = validate_crawl_params(max_pages, max_depth)
    if not ok:
        return jsonify(error=message), 400

    try:
        job = start_crawl(valid, max_pages, max_depth)
    except RuntimeError as exc:
        return jsonify(error=str(exc)), 409

    return jsonify(job=job.snapshot(), rejected=errors), 202


@bp.route("/api/status/<job_id>")
def api_status(job_id: str):
    job = get_job(job_id)
    if not job:
        return jsonify(error="Job tidak ditemukan atau sudah kedaluwarsa."), 404
    return jsonify(job.snapshot())


@bp.route("/api/result/<job_id>")
def api_result(job_id: str):
    job = get_job(job_id)
    if not job:
        return jsonify(error="Job tidak ditemukan."), 404
    if job.status != "done" or job.result is None:
        return jsonify(job=job.snapshot()), 202

    result = job.result
    ranking = result.ranking_df.head(50).to_dict("records") if not result.ranking_df.empty else []
    pages = [
        {
            "url": p.url,
            "depth": p.depth,
            "fetched": p.fetched,
            "status_code": p.status_code,
            "title": p.title,
            "out_links": p.out_links,
            "fetch_time": round(p.fetch_time, 2),
            "error": p.error,
        }
        for p in (result.crawl_result.pages if result.crawl_result else [])
    ]
    edges = sorted(result.crawl_result.edges) if result.crawl_result else []

    return jsonify(
        job=job.snapshot(),
        metrics=result.metrics,
        metadata=result.metadata,
        ranking=ranking,
        pages=pages,
        edges=[{"source": s, "target": t} for s, t in edges],
    )


@bp.route("/chart/<job_id>/<kind>.png")
def chart(job_id: str, kind: str):
    job = get_job(job_id)
    if not job or job.status != "done" or job.result is None:
        abort(404)
    result = job.result

    if kind == "network":
        try:
            top_n = max(5, min(100, int(request.args.get("top_n", 40))))
        except (TypeError, ValueError):
            top_n = 40
        fig = plot_network(result.graph, result.pagerank_scores, top_n=top_n, max_labels=min(10, top_n))
    elif kind == "pagerank-bar":
        fig = plot_pagerank_bar(result.ranking_df, top_n=20)
    elif kind == "depth":
        pages_df = pd.DataFrame(
            [
                {"depth": p.depth, "fetched": p.fetched}
                for p in (result.crawl_result.pages if result.crawl_result else [])
            ]
        )
        fig = plot_depth_distribution(pages_df)
    else:
        abort(404)

    return _png(fig)


@bp.route("/download/<job_id>/<name>")
def download(job_id: str, name: str):
    job = get_job(job_id)
    if not job or job.status != "done" or job.result is None:
        abort(404)

    mapping = {
        "pages": OUTPUT_PAGES_CSV,
        "edges": OUTPUT_EDGES_CSV,
        "ranking": OUTPUT_PAGERANK_CSV,
        "metadata": OUTPUT_METADATA_JSON,
    }
    filename = mapping.get(name)
    if not filename:
        abort(404)

    export_results(job.result, output_dir=DATA_DIR)
    path = os.path.join(DATA_DIR, filename)
    if not os.path.exists(path):
        abort(404)
    return send_file(path, as_attachment=True, download_name=f"crawl-{filename}")
