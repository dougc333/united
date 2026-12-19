"""Tokenizer & content-hash helpers shared across BM25, table QA, and chunk dedup."""
from __future__ import annotations

import hashlib
import re

_TOKEN = re.compile(r"[a-z0-9]+")
_DIGIT = re.compile(r"\d")
_UNICODE_DASHES = str.maketrans({"\u2013": "-", "\u2014": "-", "\u2212": "-", "\u00ad": ""})


def tokenize(text: str) -> list[str]:
    """Lowercase `text` (normalizing Unicode dashes) and return maximal [a-z0-9]+ runs."""
    return _TOKEN.findall((text or "").translate(_UNICODE_DASHES).lower())


def numeric_tokens(text: str) -> list[str]:
    """Return tokens from `text` that contain at least one digit."""
    return [tok for tok in tokenize(text) if _DIGIT.search(tok)]


def content_hash(text: str, prefix: str = "") -> str:
    """Deterministic 96-bit BLAKE2b hash over normalized tokens (reflow-safe)."""
    norm = " ".join(tokenize(text))
    digest = hashlib.blake2b(norm.encode("utf-8"), digest_size=12).hexdigest()
    return f"{prefix}{digest}" if prefix else digest
