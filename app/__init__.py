"""Flask application factory: multi-page app (SLR citation analysis + web PageRank)."""
from __future__ import annotations

import os

from flask import Flask, jsonify, render_template

import config


def create_app() -> Flask:
    base_dir = config.BASE_DIR
    app = Flask(
        __name__,
        template_folder=os.path.join(base_dir, "templates"),
        static_folder=os.path.join(base_dir, "static"),
    )
    app.config.update(
        SECRET_KEY=config.SECRET_KEY,
        JSON_SORT_KEYS=False,
        MAX_CONTENT_LENGTH=2 * 1024 * 1024,
        TEMPLATES_AUTO_RELOAD=False,
    )

    from app.routes.slr import bp as slr_bp
    from app.routes.pagerank import bp as pagerank_bp

    app.register_blueprint(slr_bp)
    app.register_blueprint(pagerank_bp)

    @app.template_filter("shorten")
    def shorten(value, length: int = 80):
        text = str(value or "")
        return text if len(text) <= length else text[: length - 1] + "…"

    @app.template_filter("thousands")
    def thousands(value):
        try:
            return f"{int(value):,}".replace(",", ".")
        except (TypeError, ValueError):
            return value

    @app.errorhandler(404)
    def not_found(_error):
        return render_template("error.html", code=404,
                               message="Halaman tidak ditemukan."), 404

    @app.errorhandler(500)
    def server_error(_error):
        return render_template("error.html", code=500,
                               message="Terjadi kesalahan pada server."), 500

    @app.route("/health")
    def health():
        return jsonify(status="ok", app="slr-pagerank")

    return app
