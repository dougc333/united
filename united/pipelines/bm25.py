"""BM25 inverted index + post-stitch chunk/table deduplicator (mirrors CS329Z `bm25.py`).

Deduplicating chunks by `chunk_hash` BEFORE building `BM25Index` prevents duplicate boilerplate
clones from hijacking Top-K slots or crushing Lucene IDF (`log((N - df + 0.5)/(df + 0.5) + 1)`),
while preserving full document provenance in `chunk["doc_ids"]`.
"""
from __future__ import annotations

from collections import Counter, defaultdict
import heapq
import math

from united.tokenizer import tokenize
from united.types import ChunkRecord

K1 = 1.5
B = 0.75


def deduplicate_chunks(chunks: list[ChunkRecord]) -> list[ChunkRecord]:
    """Collapse duplicate chunks/tables by `chunk_hash`, merging unique `doc_ids` in order."""
    by_hash: dict[str, ChunkRecord] = {}
    for ch in chunks:
        h = ch["chunk_hash"]
        existing = by_hash.get(h)
        if existing is None:
            by_hash[h] = {
                "chunk_hash": h,
                "kind": ch["kind"],
                "text": ch["text"],
                "html": ch["html"],
                "doc_ids": list(dict.fromkeys(ch.get("doc_ids") or [])),
                "page_num": ch["page_num"],
            }
        else:
            seen = set(existing["doc_ids"])
            for did in ch.get("doc_ids") or []:
                if did not in seen:
                    existing["doc_ids"].append(did)
                    seen.add(did)
    return list(by_hash.values())


class BM25Index:
    def __init__(self, docs: list[str]) -> None:
        self.n_docs = len(docs)
        self.postings: dict[str, list[tuple[int, int]]] = defaultdict(list)
        doc_lengths = [0] * self.n_docs
        total_len = 0

        for idx, text in enumerate(docs):
            toks = tokenize(text)
            dl = len(toks)
            doc_lengths[idx] = dl
            total_len += dl
            if dl:
                for term, tf in Counter(toks).items():
                    self.postings[term].append((idx, tf))

        self.avgdl = (total_len / self.n_docs) if self.n_docs > 0 else 0.0
        if self.avgdl > 0.0:
            inv_avgdl = B / self.avgdl
            base = 1.0 - B
            self.doc_norm = [K1 * (base + inv_avgdl * dl) for dl in doc_lengths]
        else:
            self.doc_norm = [0.0] * self.n_docs

        n = self.n_docs
        self.idf: dict[str, float] = {
            term: math.log((n - len(plist) + 0.5) / (len(plist) + 0.5) + 1.0)
            for term, plist in self.postings.items()
        }

    def search(self, query: str, k: int = 5) -> list[tuple[int, float]]:
        if k <= 0 or self.n_docs == 0 or self.avgdl == 0.0:
            return []
        terms = set(tokenize(query))
        if not terms:
            return []

        scores: dict[int, float] = defaultdict(float)
        k1_plus_1 = K1 + 1.0
        for term in terms:
            plist = self.postings.get(term)
            if not plist:
                continue
            term_idf = self.idf[term]
            for doc_idx, tf in plist:
                scores[doc_idx] += term_idf * (tf * k1_plus_1) / (tf + self.doc_norm[doc_idx])

        if not scores:
            return []
        top = heapq.nsmallest(k, scores.items(), key=lambda pair: (-pair[1], pair[0]))
        return [(int(doc_idx), float(score)) for doc_idx, score in top]


def build_bm25(docs: list[str]) -> BM25Index:
    return BM25Index(docs)


def search_bm25(index: BM25Index, query: str, k: int = 5) -> list[tuple[int, float]]:
    return index.search(query, k)
