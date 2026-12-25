"""Single typed adapter boundary connecting tests, `united/show.py`, and Temporal to `united/pipelines/`."""
from __future__ import annotations

from united.pipelines.bm25 import BM25Index, build_bm25, deduplicate_chunks, search_bm25
from united.pipelines.figures import extract_figure
from united.pipelines.prose import extract_prose
from united.pipelines.providers import extract_providers
from united.pipelines.route_page import classify_page
from united.pipelines.scans import extract_scan
from united.pipelines.tables import extract_tables
from united.types import (
    ChunkRecord,
    DoclingCallable,
    FigureResult,
    LMCallable,
    PageData,
    PageFeatures,
    ProviderRow,
    RenderPngCallable,
    RouteResult,
    TableResult,
)


def run_route_page(features: PageFeatures) -> RouteResult:
    return classify_page(features)


def run_extract_providers(page: PageData) -> list[ProviderRow]:
    return extract_providers(page)


def run_extract_prose(page: PageData, max_words: int = 260) -> list[ChunkRecord]:
    return extract_prose(page, max_words=max_words)


def run_extract_tables(
    page: PageData,
    docling: DoclingCallable,
    lm: LMCallable | None = None,
) -> TableResult:
    return extract_tables(page, docling=docling, lm=lm)


def run_extract_scan(page_png: bytes, lm: LMCallable) -> str:
    return extract_scan(page_png, lm=lm)


def run_extract_figure(
    crop_png: bytes,
    expected_tokens: list[str],
    render_png: RenderPngCallable | None,
    lm: LMCallable,
) -> FigureResult:
    return extract_figure(crop_png, expected_tokens=expected_tokens, render_png=render_png, lm=lm)


def run_deduplicate_chunks(chunks: list[ChunkRecord]) -> list[ChunkRecord]:
    return deduplicate_chunks(chunks)


def run_bm25_build(docs: list[str]) -> BM25Index:
    return build_bm25(docs)


def run_bm25_search(index: BM25Index, query: str, k: int = 5) -> list[tuple[int, float]]:
    return search_bm25(index, query=query, k=k)
