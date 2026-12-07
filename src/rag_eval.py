"""PDF chunking, source-checked page eval generation, and retrieval grading."""
from __future__ import annotations

import base64
import hashlib
import json
import math
import os
import tempfile
from dataclasses import dataclass
from pathlib import Path

import pymupdf
from langchain_core.documents import Document
from langchain_text_splitters import RecursiveCharacterTextSplitter

EMBEDDING_MODEL_NAME = "BAAI/bge-small-en-v1.5"


@dataclass(frozen=True)
class ChunkPolicy:
    label: str
    chunk_size: int
    chunk_overlap: int
    unit: str = "tokens"


POLICIES = (
    ChunkPolicy("Token-aware · 128 tokens · 10% overlap", 128, 13),
    ChunkPolicy("Token-aware · 256 tokens · 10% overlap", 256, 26),
    ChunkPolicy("Token-aware · 384 tokens · 10% overlap", 384, 38),
    ChunkPolicy("Token-aware · 480 tokens · 10% overlap", 480, 48),
    ChunkPolicy("Token-aware · 512 tokens · 10% overlap", 512, 51),
    ChunkPolicy("Character baseline · 2,500 chars · 100 overlap", 2500, 100, "characters"),
)


# ---------------------------------------------------------------- chunking
def find_pdfs(root: Path) -> list[Path]:
    return sorted(
        (p for p in root.rglob("*") if p.is_file() and p.suffix.lower() == ".pdf" and p.relative_to(root).parts[:1] != ("quarantine",)),
        key=lambda p: str(p.relative_to(root)).casefold(),
    )


def clean_extra_whitespace(text: str) -> str:
    return " ".join(text.split())


def extract_pages(pdf_path: Path) -> list[tuple[int, str]]:
    with pymupdf.open(pdf_path) as pdf:
        return [(i, clean_extra_whitespace(pg.get_text("text"))) for i, pg in enumerate(pdf, start=1)]


def count_tokens(text: str, tokenizer) -> int:
    return len(tokenizer.encode(text, add_special_tokens=True, truncation=False)) if text else 0


def split_pdf(pages: list[tuple[int, str]], source: str, policy: ChunkPolicy, tokenizer) -> list[Document]:
    if policy.unit == "tokens":
        splitter = RecursiveCharacterTextSplitter.from_huggingface_tokenizer(
            tokenizer, chunk_size=policy.chunk_size, chunk_overlap=policy.chunk_overlap,
            add_start_index=True, strip_whitespace=True,
        )
    else:
        splitter = RecursiveCharacterTextSplitter(
            chunk_size=policy.chunk_size, chunk_overlap=policy.chunk_overlap,
            add_start_index=True, strip_whitespace=True,
        )
    full_text = clean_extra_whitespace(" ".join(t for _, t in pages if t))
    if not full_text:
        return []
    chunks = splitter.split_documents([Document(page_content=full_text, metadata={"source": source})])
    prev = -1
    for chunk in chunks:
        start = full_text.find(chunk.page_content, prev + 1)
        if start < 0:
            start = full_text.find(chunk.page_content)
        chunk.metadata["start_index"] = start
        if start >= 0:
            prev = start
    return chunks


# ---------------------------------------------------------------- evals & grading
def pdf_digest(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for block in iter(lambda: fh.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def eval_path(pdf_root: Path, pdf_path: Path) -> Path:
    rel = pdf_path.relative_to(pdf_root)
    return pdf_root.parent / "evals" / rel.parent / f"{rel.stem}_eval.jsonl"


def error_path(eval_file: Path) -> Path:
    return eval_file.with_name(f"{eval_file.stem}_errors.json")


def result_path(path: Path, policy_label: str) -> Path:
    slug = hashlib.sha256(policy_label.encode()).hexdigest()[:12]
    return path.with_name(f"{path.stem.removesuffix('_eval')}_{slug}_results.jsonl")


def load_page_errors(path: Path, expected_digest: str) -> dict[int, str]:
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
        if payload.get("pdf_sha256") != expected_digest:
            return {}
        return {int(p): str(msg) for p, msg in payload.get("errors", {}).items()}
    except (OSError, ValueError, TypeError, AttributeError):
        return {}


def update_page_error(path: Path, pdf_sha256: str, page_num: int, message: str | None) -> None:
    errors = load_page_errors(path, pdf_sha256)
    if message:
        errors[int(page_num)] = " ".join(message.split())[:1200]
    else:
        errors.pop(int(page_num), None)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = None
    try:
        with tempfile.NamedTemporaryFile("w", encoding="utf-8", dir=path.parent, prefix=f".{path.stem}.", suffix=".tmp", delete=False) as fh:
            tmp = fh.name
            json.dump({"pdf_sha256": pdf_sha256, "errors": {str(k): v for k, v in errors.items()}}, fh, ensure_ascii=False, indent=2)
        os.replace(tmp, path)
    finally:
        if tmp and os.path.exists(tmp):
            os.unlink(tmp)


def render_page_png(pdf_path: Path, page_number: int, scale: float = 1.5) -> bytes:
    with pymupdf.open(pdf_path) as pdf:
        return pdf[page_number - 1].get_pixmap(matrix=pymupdf.Matrix(scale, scale), alpha=False).tobytes("png")


def generate_page_evals(client, model: str, png: bytes, page_text: str, page_number: int) -> list[dict]:
    if not page_text:
        return []
    data_url = "data:image/png;base64," + base64.b64encode(png).decode("ascii")
    schema = {
        "type": "object",
        "properties": {
            "evals": {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": {"query": {"type": "string"}, "answer": {"type": "string"}, "evidence_quote": {"type": "string"}},
                    "required": ["query", "answer", "evidence_quote"],
                    "additionalProperties": False,
                },
            }
        },
        "required": ["evals"],
        "additionalProperties": False,
    }
    resp = client.responses.create(
        model=model,
        store=False,
        input=[{
            "role": "user",
            "content": [
                {"type": "input_text", "text": (
                    "Create exactly three distinct, answerable retrieval questions for this PDF page. "
                    "Every evidence_quote MUST be a contiguous verbatim substring of EXTRACTED TEXT below. "
                    "Each answer must be short, copied verbatim from its evidence_quote. "
                    f"Page {page_number}. EXTRACTED TEXT:\n{page_text}"
                )},
                {"type": "input_image", "image_url": data_url, "detail": "high"},
            ],
        }],
        text={"format": {"type": "json_schema", "name": "page_retrieval_evals", "strict": True, "schema": schema}},
    )
    items = json.loads(resp.output_text).get("evals", [])
    if len(items) != 3:
        raise ValueError(f"Page {page_number}: model returned {len(items)} evals, expected 3")
    normalized = clean_extra_whitespace(page_text)
    out = []
    for item in items:
        q, a, quote = item["query"].strip(), item["answer"].strip(), clean_extra_whitespace(item["evidence_quote"])
        if not q or not a or not quote or quote not in normalized or a.casefold() not in quote.casefold():
            raise ValueError(f"Page {page_number}: missing or non-verbatim evidence")
        out.append({"query": q, "answer": a, "evidence_quote": quote, "page_num": page_number})
    if len({x["query"].casefold() for x in out}) != 3:
        raise ValueError(f"Page {page_number}: duplicate questions")
    return out


def load_evals(path: Path, expected_digest: str | None = None) -> list[dict]:
    if not path.exists():
        return []
    rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
    if expected_digest and any(row.get("pdf_sha256") != expected_digest for row in rows):
        raise ValueError("Saved evals refer to a different PDF version")
    return rows


def append_evals(path: Path, rows: list[dict]) -> None:
    if not rows:
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    incoming = {int(r["page_num"]) for r in rows if "page_num" in r}
    kept = [r for r in load_evals(path) if int(r.get("page_num", -1)) not in incoming]
    tmp = None
    try:
        with tempfile.NamedTemporaryFile("w", encoding="utf-8", dir=path.parent, prefix=f".{path.stem}.", suffix=".tmp", delete=False) as fh:
            tmp = fh.name
            for r in kept + rows:
                fh.write(json.dumps(r, ensure_ascii=False) + "\n")
        os.replace(tmp, path)
    finally:
        if tmp and os.path.exists(tmp):
            os.unlink(tmp)


def page_spans(pages: list[tuple[int, str]]) -> dict[int, tuple[int, int]]:
    spans, offset = {}, 0
    for number, text in pages:
        if not text:
            continue
        if offset:
            offset += 1
        spans[number] = (offset, offset + len(text))
        offset += len(text)
    return spans


def evidence_offsets(row: dict, pages: list[tuple[int, str]]) -> list[tuple[int, int]]:
    page_num = int(row["page_num"])
    page_text = dict(pages).get(page_num, "")
    page_start = page_spans(pages).get(page_num, (0, 0))[0]
    quote, offsets, start = row["evidence_quote"], [], 0
    while (found := page_text.find(quote, start)) >= 0:
        offsets.append((page_start + found, page_start + found + len(quote)))
        start = found + 1
    return offsets


def relevant_chunk_ids(row: dict, pages: list[tuple[int, str]], chunks: list) -> set[int]:
    targets = evidence_offsets(row, pages)
    out = set()
    for i, chunk in enumerate(chunks):
        start = chunk.metadata.get("start_index", -1)
        if start >= 0 and any(start <= lo and hi <= start + len(chunk.page_content) for lo, hi in targets):
            out.add(i)
    return out


def grade_ranked(ranked_ids: list[int], relevant_ids: set[int], k: int = 3) -> dict:
    hits = [1 if cid in relevant_ids else 0 for cid in ranked_ids[:k]]
    first = next((r for r, h in enumerate(hits, 1) if h), None)
    dcg = sum(h / math.log2(r + 1) for r, h in enumerate(hits, 1))
    ideal = sum(1 / math.log2(r + 1) for r in range(1, min(len(relevant_ids), k) + 1))
    return {
        "recall_at_1": int(any(hits[:1])),
        "recall_at_2": int(any(hits[:2])),
        "recall_at_3": int(any(hits[:3])),
        "mrr_at_3": 1 / first if first else 0.0,
        "ndcg_at_3": dcg / ideal if ideal else 0.0,
        "first_relevant_rank": first,
        "evidence_covered": bool(relevant_ids),
    }


def rank_queries(evals: list[dict], chunks: list, model) -> list[list[int]]:
    import numpy as np

    if not chunks:
        return [[] for _ in evals]
    docs = model.encode([c.page_content for c in chunks], normalize_embeddings=True, convert_to_numpy=True, show_progress_bar=False)
    qs = model.encode([r["query"] for r in evals], normalize_embeddings=True, convert_to_numpy=True, show_progress_bar=False)
    sims = np.asarray(qs) @ np.asarray(docs).T
    return [np.argsort(-scores, kind="stable").tolist() for scores in sims]
