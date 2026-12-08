"""Smoke tests for the Flask app (pages render, JSON endpoints respond)."""
from __future__ import annotations

import os
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from app import create_app  # noqa: E402
from slr import loader  # noqa: E402


@pytest.fixture()
def client():
    app = create_app()
    app.config.update(TESTING=True)
    with app.test_client() as test_client:
        yield test_client


def test_health(client):
    resp = client.get("/health")
    assert resp.status_code == 200
    assert resp.get_json()["status"] == "ok"


def test_page_one_renders_without_dataset(client):
    resp = client.get("/")
    assert resp.status_code == 200
    body = resp.get_data(as_text=True)
    assert "Ko-sitasi" in body
    # either the dataset warning or the stats grid must be present
    assert ("belum dibangun" in body) or ("Paper korpus" in body)


def test_page_two_renders(client):
    resp = client.get("/pagerank/")
    assert resp.status_code == 200
    body = resp.get_data(as_text=True)
    assert "PageRank" in body
    assert "Mulai crawling" in body


def test_papers_and_method(client):
    assert client.get("/papers").status_code == 200
    assert client.get("/method").status_code == 200


def test_summary_endpoint(client):
    resp = client.get("/api/summary")
    assert resp.status_code == 200
    payload = resp.get_json()
    assert "ready" in payload
    assert "papers" in payload


def test_unknown_paper_is_404(client):
    assert client.get("/paper/P999").status_code == 404


def test_crawl_rejects_empty_seed(client):
    resp = client.post("/pagerank/api/crawl", json={"seeds": ""})
    assert resp.status_code == 400
    assert "error" in resp.get_json()


def test_crawl_rejects_out_of_domain_seed(client):
    resp = client.post("/pagerank/api/crawl", json={"seeds": "https://example.com/"})
    assert resp.status_code == 400


def test_chart_404_when_dataset_missing(client):
    loader.reset_cache()
    if not loader.load_dataset().ready:
        assert client.get("/chart/journal-cocitation.png").status_code == 404
