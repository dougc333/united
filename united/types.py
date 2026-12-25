"""Shared data types crossing `united/adapters.py` into `united/pipelines/`."""
from __future__ import annotations

from typing import Callable, Literal, Optional, TypedDict

Message = dict  # {"role": "system" | "user" | "assistant", "content": str | list[dict]}
LMCallable = Callable[[list[Message]], str]

RouteCategory = Literal[
    "provider_directory",
    "native_tables",
    "prose",
    "kff_ey_figures",
    "raster_scans",
    "ignore",
]


class PageFeatures(TypedDict, total=False):
    rel_path: str
    page_num: int
    kind: str               # "text" | "image_only" | "blank" | "boilerplate_blank"
    width: float
    height: float
    rotation: int
    word_count: int
    num_count: int
    widget_count: int
    img_count: int
    img_ratio: float
    geha_img_count: int
    cdrawings: int
    is_vector_bomb: int
    n_rect: int
    n_hlines: int
    n_curve: int
    n_fills: int
    draw_frac: float
    aligned_table_rows: int
    col_peaks: int
    form_cue: int
    caption_cue: int


class RouteResult(TypedDict):
    category: RouteCategory
    is_blank_form: bool
    has_kff_ey_figure: bool
    reason: str


class WordBox(TypedDict):
    x0: float
    y0: float
    x1: float
    y1: float
    text: str


class PageData(TypedDict, total=False):
    doc_id: str
    rel_path: str
    page_num: int
    width: float
    height: float
    words: list[WordBox]
    png_bytes: Optional[bytes]


class DoclingTable(TypedDict, total=False):
    table_id: str
    bbox: list[float]       # [x0, y0, x1, y1] in TOPLEFT PDF points
    html: str
    heading: str
    caption: str


DoclingCallable = Callable[[PageData], list[DoclingTable]]
RenderPngCallable = Callable[[str], bytes]


class ProviderRow(TypedDict):
    provider_name: str
    npi: str
    specialty: str
    phone: str
    address: str
    city: str
    state: str
    zip_code: str
    accepting_new: Optional[bool]
    languages: str
    rel_path: str
    page_num: int


class ChunkRecord(TypedDict):
    chunk_hash: str
    kind: Literal["prose", "table", "figure", "scan"]
    text: str
    html: str
    doc_ids: list[str]
    page_num: int


class TableResult(TypedDict):
    html: str
    tables: list[ChunkRecord]
    qa_passed: bool
    qa_issues: list[str]
    used_lm_fallback: bool


class FigureResult(TypedDict):
    html: str
    passed: bool
    attempts: int
    missing_tokens: list[str]
