"""
Reference extraction for the crawled SLR corpus.

Source of truth for the corpus: data/raw/papers.csv (output of the previous
Scopus/WoS/ScienceDirect crawl, 2021-2026, stress/mental-health + BERT topic).

For every corpus paper that has a DOI, OpenAlex is asked for its
``referenced_works`` list (the reference list of that journal article).
Metadata of every cited work (title, year, journal/source, authors) is then
fetched in batches so co-citation can be aggregated per journal.

Everything is cached under data/cache/openalex/ so the pipeline can be re-run
offline (and inside Docker without network) once the cache exists.
"""
from __future__ import annotations

import hashlib
import json
import logging
import os
import re
import time
from typing import Callable, Iterable, Optional

import requests

from config import (
    CACHE_DIR,
    OPENALEX_BASE,
    OPENALEX_BATCH_SIZE,
    OPENALEX_MAILTO,
    OPENALEX_SLEEP,
    RAW_PAPERS_CSV,
)

logger = logging.getLogger(__name__)

SESSION = requests.Session()
SESSION.headers.update(
    {
        "User-Agent": f"SLR-Citation-Pipeline/1.0 (mailto:{OPENALEX_MAILTO})",
        "Accept": "application/json",
    }
)

WORK_SELECT = (
    "id,doi,title,publication_year,referenced_works,cited_by_count,"
    "primary_location,authorships,type"
)


# ---------------------------------------------------------------------------
# small helpers
# ---------------------------------------------------------------------------
def normalize_doi(raw: Optional[str]) -> str:
    """Return a bare lowercase DOI (no https://doi.org/ prefix) or ''."""
    if not raw:
        return ""
    doi = str(raw).strip()
    doi = re.sub(r"^https?://(dx\.)?doi\.org/", "", doi, flags=re.I)
    doi = re.sub(r"^doi:\s*", "", doi, flags=re.I)
    return doi.strip().lower()


def openalex_id(value: Optional[str]) -> str:
    """Extract the short OpenAlex id (W123...) from a full URL."""
    if not value:
        return ""
    return str(value).rstrip("/").rsplit("/", 1)[-1]


def _cache_path(key: str) -> str:
    folder = os.path.join(CACHE_DIR, "openalex")
    os.makedirs(folder, exist_ok=True)
    digest = hashlib.sha1(key.encode("utf-8")).hexdigest()
    return os.path.join(folder, f"{digest}.json")


def _read_cache(key: str):
    path = _cache_path(key)
    if not os.path.exists(path):
        return None
    try:
        with open(path, "r", encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, json.JSONDecodeError):
        return None


def _write_cache(key: str, payload) -> None:
    try:
        with open(_cache_path(key), "w", encoding="utf-8") as fh:
            json.dump(payload, fh, ensure_ascii=False)
    except OSError as exc:  # cache is best-effort
        logger.warning("cannot write cache for %s: %s", key, exc)


def _get(path: str, params: dict, retries: int = 3) -> Optional[dict]:
    """GET against OpenAlex with polite delay, retry and error tolerance."""
    params = dict(params)
    params.setdefault("mailto", OPENALEX_MAILTO)
    url = f"{OPENALEX_BASE}{path}"
    last_error = None
    for attempt in range(retries):
        try:
            time.sleep(OPENALEX_SLEEP)
            resp = SESSION.get(url, params=params, timeout=30)
            if resp.status_code == 404:
                return None
            if resp.status_code in (429, 500, 502, 503, 504):
                last_error = f"HTTP {resp.status_code}"
                time.sleep(2 ** attempt)
                continue
            resp.raise_for_status()
            return resp.json()
        except (requests.RequestException, ValueError) as exc:
            last_error = str(exc)
            time.sleep(1 + attempt)
    logger.warning("OpenAlex request failed (%s): %s %s", last_error, path, params)
    return None


# ---------------------------------------------------------------------------
# corpus
# ---------------------------------------------------------------------------
def load_raw_papers(path: str = RAW_PAPERS_CSV) -> list[dict]:
    """Read the crawled corpus CSV into a list of dicts (BOM-safe)."""
    import csv

    with open(path, "r", encoding="utf-8-sig", newline="") as fh:
        rows = list(csv.DictReader(fh))
    for row in rows:
        row["doi"] = normalize_doi(row.get("doi"))
    return rows


# ---------------------------------------------------------------------------
# OpenAlex access
# ---------------------------------------------------------------------------
def fetch_work_by_doi(doi: str, use_cache: bool = True) -> Optional[dict]:
    """Full OpenAlex record for one DOI (with referenced_works)."""
    doi = normalize_doi(doi)
    if not doi:
        return None
    key = f"doi:{doi}"
    if use_cache:
        cached = _read_cache(key)
        if cached is not None:
            return cached or None
    data = _get(f"/works/doi:{doi}", {"select": WORK_SELECT})
    _write_cache(key, data or {})
    return data


def fetch_works_by_ids(ids: Iterable[str], use_cache: bool = True) -> dict[str, dict]:
    """Metadata for many OpenAlex work ids, batched (50 per request)."""
    wanted = sorted({openalex_id(i) for i in ids if i})
    found: dict[str, dict] = {}
    pending: list[str] = []

    for wid in wanted:
        if not use_cache:
            pending.append(wid)
            continue
        cached = _read_cache(f"work:{wid}")
        if cached is None:
            pending.append(wid)
        elif cached:
            found[wid] = cached

    for start in range(0, len(pending), OPENALEX_BATCH_SIZE):
        chunk = pending[start : start + OPENALEX_BATCH_SIZE]
        data = _get(
            "/works",
            {
                "filter": "openalex_id:" + "|".join(chunk),
                "per-page": OPENALEX_BATCH_SIZE,
                "select": WORK_SELECT,
            },
        )
        results = (data or {}).get("results", []) or []
        seen = set()
        for item in results:
            wid = openalex_id(item.get("id"))
            if not wid:
                continue
            seen.add(wid)
            found[wid] = item
            _write_cache(f"work:{wid}", item)
        for wid in chunk:
            if wid not in seen:
                _write_cache(f"work:{wid}", {})

    return found


def _source_name(work: dict) -> str:
    loc = work.get("primary_location") or {}
    source = loc.get("source") or {}
    name = source.get("display_name") or ""
    if not name:
        host = loc.get("landing_page_url") or ""
        name = host
    return name.strip() or "Unknown / other"


def _author_names(work: dict, limit: int = 3) -> str:
    names = []
    for authorship in work.get("authorships") or []:
        author = authorship.get("author") or {}
        name = author.get("display_name")
        if name:
            names.append(name)
    if not names:
        return ""
    if len(names) > limit:
        return ", ".join(names[:limit]) + " et al."
    return ", ".join(names)


# ---------------------------------------------------------------------------
# main extraction
# ---------------------------------------------------------------------------
def extract_references(
    papers: Optional[list[dict]] = None,
    use_cache: bool = True,
    limit: Optional[int] = None,
    progress: Optional[Callable[[int, int, str], None]] = None,
) -> dict:
    """
    Build (papers_enriched, references) from the corpus.

    Returns dict with keys: papers, references, errors, stats.
    """
    papers = papers if papers is not None else load_raw_papers()
    if limit:
        papers = papers[:limit]

    enriched: list[dict] = []
    errors: list[str] = []
    resolved = 0

    for idx, row in enumerate(papers, start=1):
        pid = f"P{idx:03d}"
        doi = normalize_doi(row.get("doi"))
        work = fetch_work_by_doi(doi, use_cache=use_cache) if doi else None
        if doi and work:
            resolved += 1
        elif doi:
            errors.append(f"{pid}: OpenAlex record not found for DOI {doi}")

        ref_ids = [openalex_id(w) for w in (work or {}).get("referenced_works") or []]
        enriched.append(
            {
                "pid": pid,
                "title": (row.get("title") or "").strip(),
                "year": row.get("year", ""),
                "journal": (row.get("journal") or "").strip(),
                "doi": doi,
                "authors": (row.get("authors") or "").strip(),
                "abstract": (row.get("abstract") or "").strip(),
                "keywords": (row.get("keywords") or "").strip(),
                "doc_type": (row.get("doc_type") or "").strip(),
                "source": (row.get("source") or "").strip(),
                "source_id": (row.get("source_id") or "").strip(),
                "openalex_id": openalex_id((work or {}).get("id")),
                "cited_by_count": int((work or {}).get("cited_by_count") or 0),
                "ref_count": len(ref_ids),
                "refs": ref_ids,
            }
        )
        if progress:
            progress(idx, len(papers), f"{pid} {row.get('title', '')[:60]}")

    all_ref_ids = {rid for paper in enriched for rid in paper["refs"]}
    logger.info("%d corpus papers, %d unique cited works", len(enriched), len(all_ref_ids))
    meta = fetch_works_by_ids(all_ref_ids, use_cache=use_cache)

    references: list[dict] = []
    for paper in enriched:
        for rid in paper["refs"]:
            work = meta.get(rid) or {}
            references.append(
                {
                    "pid": paper["pid"],
                    "ref_openalex_id": rid,
                    "ref_doi": normalize_doi(work.get("doi")),
                    "ref_title": (work.get("title") or "").strip(),
                    "ref_year": work.get("publication_year") or "",
                    "ref_journal": _source_name(work),
                    "ref_authors": _author_names(work),
                    "ref_cited_by": int(work.get("cited_by_count") or 0),
                }
            )

    stats = {
        "corpus_papers": len(enriched),
        "papers_with_doi": sum(1 for p in enriched if p["doi"]),
        "papers_resolved": resolved,
        "references_extracted": len(references),
        "unique_referenced_works": len(all_ref_ids),
        "reference_metadata_resolved": sum(1 for r in references if r["ref_title"]),
        "errors": len(errors),
    }
    return {
        "papers": enriched,
        "references": references,
        "errors": errors,
        "stats": stats,
    }
