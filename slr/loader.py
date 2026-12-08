"""
Read-side loader for the derived SLR dataset.

The Flask pages never touch OpenAlex: they read data/derived/*.csv produced by
scripts/build_dataset.py. Missing files degrade to an empty dataset with a
clear "dataset not built" flag instead of crashing.
"""
from __future__ import annotations

import json
import os
import threading
from dataclasses import dataclass, field
from typing import Optional

import networkx as nx
import pandas as pd

from config import (
    DERIVED_COCITATION_CORPUS_CSV,
    DERIVED_COCITATION_JOURNALS_CSV,
    DERIVED_COCITATION_PAIRS_CSV,
    DERIVED_EDGES_CSV,
    DERIVED_PAPERS_CSV,
    DERIVED_REFERENCES_CSV,
    DERIVED_SUMMARY_JSON,
    RAW_PAPERS_CSV,
)
from slr import graph as slr_graph

_LOCK = threading.Lock()


@dataclass
class Dataset:
    ready: bool = False
    papers: pd.DataFrame = field(default_factory=pd.DataFrame)
    references: pd.DataFrame = field(default_factory=pd.DataFrame)
    edges: pd.DataFrame = field(default_factory=pd.DataFrame)
    cocitation_pairs: pd.DataFrame = field(default_factory=pd.DataFrame)
    cocitation_journals: pd.DataFrame = field(default_factory=pd.DataFrame)
    cocitation_corpus: pd.DataFrame = field(default_factory=pd.DataFrame)
    summary: dict = field(default_factory=dict)
    graph: Optional[nx.DiGraph] = None
    scores: dict = field(default_factory=dict)

    # -- convenience -------------------------------------------------------
    @property
    def paper_count(self) -> int:
        return len(self.papers)

    @property
    def reference_count(self) -> int:
        return len(self.references)

    @property
    def top_journal(self) -> dict:
        if self.cocitation_journals.empty:
            return {}
        return self.cocitation_journals.iloc[0].to_dict()

    def paper(self, pid: str) -> Optional[dict]:
        if self.papers.empty:
            return None
        hit = self.papers[self.papers["pid"] == pid]
        if hit.empty:
            return None
        row = hit.iloc[0].to_dict()
        row["pagerank"] = self.scores.get(pid, 0.0)
        if self.graph is not None and pid in self.graph:
            row["in_citations"] = self.graph.in_degree(pid)
            row["out_citations"] = self.graph.out_degree(pid)
            row["cited_by"] = sorted(self.graph.predecessors(pid))
            row["cites"] = sorted(self.graph.successors(pid))
        return row

    def paper_references(self, pid: str) -> pd.DataFrame:
        if self.references.empty:
            return self.references
        return self.references[self.references["pid"] == pid].sort_values(
            by=["ref_year", "ref_title"], ascending=[False, True]
        )

    def filter_papers(
        self,
        query: str = "",
        year: str = "",
        journal: str = "",
        min_refs: int = 0,
    ) -> pd.DataFrame:
        df = self.papers
        if df.empty:
            return df
        if query:
            needle = query.lower().strip()
            mask = (
                df["title"].fillna("").str.lower().str.contains(needle, regex=False)
                | df["authors"].fillna("").str.lower().str.contains(needle, regex=False)
                | df["journal"].fillna("").str.lower().str.contains(needle, regex=False)
                | df["keywords"].fillna("").str.lower().str.contains(needle, regex=False)
                | df["doi"].fillna("").str.lower().str.contains(needle, regex=False)
            )
            df = df[mask]
        if year:
            df = df[df["year"].astype(str) == str(year)]
        if journal:
            df = df[df["journal"] == journal]
        if min_refs:
            df = df[pd.to_numeric(df["ref_count"], errors="coerce").fillna(0) >= min_refs]
        return df


def _read_csv(path: str) -> pd.DataFrame:
    if not os.path.exists(path):
        return pd.DataFrame()
    try:
        return pd.read_csv(path, dtype=str, keep_default_na=False, encoding="utf-8-sig")
    except (OSError, pd.errors.ParserError):
        return pd.DataFrame()


def _read_json(path: str) -> dict:
    if not os.path.exists(path):
        return {}
    try:
        with open(path, "r", encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, json.JSONDecodeError):
        return {}


def _signature() -> tuple:
    paths = [
        DERIVED_PAPERS_CSV,
        DERIVED_REFERENCES_CSV,
        DERIVED_EDGES_CSV,
        DERIVED_COCITATION_JOURNALS_CSV,
        DERIVED_SUMMARY_JSON,
        RAW_PAPERS_CSV,
    ]
    sig = []
    for path in paths:
        try:
            stat = os.stat(path)
            sig.append((os.path.basename(path), int(stat.st_mtime), stat.st_size))
        except OSError:
            sig.append((os.path.basename(path), 0, 0))
    return tuple(sig)


_CACHE: dict = {"signature": None, "dataset": None}


def load_dataset(force: bool = False) -> Dataset:
    """Load (and memoise) the derived dataset."""
    signature = _signature()
    with _LOCK:
        if not force and _CACHE["dataset"] is not None and _CACHE["signature"] == signature:
            return _CACHE["dataset"]

        ds = Dataset()
        ds.papers = _read_csv(DERIVED_PAPERS_CSV)
        ds.references = _read_csv(DERIVED_REFERENCES_CSV)
        ds.edges = _read_csv(DERIVED_EDGES_CSV)
        ds.cocitation_pairs = _read_csv(DERIVED_COCITATION_PAIRS_CSV)
        ds.cocitation_journals = _read_csv(DERIVED_COCITATION_JOURNALS_CSV)
        ds.cocitation_corpus = _read_csv(DERIVED_COCITATION_CORPUS_CSV)
        ds.summary = _read_json(DERIVED_SUMMARY_JSON)

        if not ds.papers.empty:
            for col in ("ref_count", "cited_by_count", "in_citations", "out_citations"):
                if col in ds.papers.columns:
                    ds.papers[col] = pd.to_numeric(ds.papers[col], errors="coerce").fillna(0).astype(int)
            if "pagerank" in ds.papers.columns:
                ds.papers["pagerank"] = pd.to_numeric(ds.papers["pagerank"], errors="coerce").fillna(0.0)

        if not ds.cocitation_journals.empty:
            for col in ("cocitation_weight", "journal_pairs", "unique_cited_works", "within_journal_weight"):
                if col in ds.cocitation_journals.columns:
                    ds.cocitation_journals[col] = pd.to_numeric(
                        ds.cocitation_journals[col], errors="coerce"
                    ).fillna(0).astype(int)

        # rebuild the graph from the edge list (cheap, always consistent)
        G = nx.DiGraph()
        if not ds.papers.empty:
            for row in ds.papers.to_dict("records"):
                G.add_node(
                    row["pid"],
                    title=row.get("title", ""),
                    year=row.get("year", ""),
                    journal=row.get("journal", ""),
                    doi=row.get("doi", ""),
                    ref_count=row.get("ref_count", 0),
                )
        if not ds.edges.empty:
            for row in ds.edges.to_dict("records"):
                if row["src_pid"] in G and row["dst_pid"] in G:
                    G.add_edge(row["src_pid"], row["dst_pid"])
        ds.graph = G
        ds.scores = slr_graph.pagerank_scores(G) if G.number_of_nodes() else {}
        if not ds.papers.empty:
            ds.papers["pagerank"] = ds.papers["pid"].map(lambda pid: round(ds.scores.get(pid, 0.0), 8))
            ds.papers["in_citations"] = ds.papers["pid"].map(lambda pid: G.in_degree(pid))
            ds.papers["out_citations"] = ds.papers["pid"].map(lambda pid: G.out_degree(pid))

        ds.ready = not ds.papers.empty and not ds.references.empty
        _CACHE["dataset"] = ds
        _CACHE["signature"] = signature
        return ds


def reset_cache() -> None:
    with _LOCK:
        _CACHE["dataset"] = None
        _CACHE["signature"] = None
