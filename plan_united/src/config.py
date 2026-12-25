"""Paths, limits and model names. The only file to edit for a different machine or model."""
import json
import os
import re
from pathlib import Path

HOME = Path(__file__).resolve().parent.parent
PDFS = Path(os.environ.get("PLAN_PDFS", "/Users/dc/united/pdfs"))  # read only
CORPUS_DB = Path("/Users/dc/united/rsi/data/corpus.db")    # read only: which pages are duplicates of others
SCAN_DB = HOME / "planning/scan.db"                        # made by planning/scan_pages.py
OUT = Path(os.environ.get("PLAN_OUT", HOME / "out"))
RUN_DB = OUT / "run.db"
START = Path(os.environ["PLAN_START"]) if os.environ.get("PLAN_START") else None  # pages read before by run_tables.py: <document>/page-001.pdf and .json

PICTURE_DPI = 110          # source.png and render.png; enough to read 7-point text

# Default: the Nous API. On Colab the same code talks to an open model on the same machine: see colab/.
LLM_URL = os.environ.get("PLAN_LLM_URL", "https://inference-api.nousresearch.com/v1/chat/completions")
LOCAL = "://localhost" in LLM_URL or "://127.0.0.1" in LLM_URL    # no key, no cost, one model for every role
LLM_KEY_ENV = "NOUS_API_KEY"
REVIEWER = os.environ.get("PLAN_MODEL", "anthropic/claude-haiku-5.5")
STRONGER = os.environ.get("PLAN_MODEL", "anthropic/claude-sonnet-5.6")  # the vision-only reader, and the audit of passed pages
PRICES = {"anthropic/claude-haiku-5.5": (0.10, 0.50), "anthropic/claude-sonnet-5.6": (2.00, 10.00)}  # dollars per million tokens in, out
LOCAL_MODEL = bool(re.search(r"//(localhost|127\.0\.0\.1)[:/]", LLM_URL))
MAX_ROUNDS = int(os.environ.get("PLAN_ROUNDS", 8 if LOCAL_MODEL else 3))  # AI review rounds per reader; rounds of a local model cost nothing
BUDGET_USD = float(os.environ.get("PLAN_BUDGET_USD", "3"))  # the run stops here
CALLS_AT_ONCE = 48 if LOCAL else 16

MARKED = Path("/Users/dc/united/colab_ui/reviews/leave_out.json")  # read only: pages the person marked in the review page
AGREED = HOME / "planning/leave_out_agreed.json"                   # similar pages; the person agreed on 2026-12-25: [{"rel_path", "document", "page", "kind"}]. Delete the file to undo


def left_out(rel_path=None, document=None):
    """A test for one document: left_out(...)(page) is True for pages that stay out of the results and out of the LLM's work. PDFs and pages stay on disk.
    With read=True (the page's text is there already) agreed covers and blank pages stay: they cost nothing and may hold a title or plan year."""
    same = lambda x: x["rel_path"] == rel_path if rel_path else x.get("document") == document  # noqa: E731
    marked = [x for x in json.loads(MARKED.read_text()) if same(x)] if MARKED.exists() else []
    pages = {p for x in marked for p in x["pages"]}
    covers = set()
    for x in json.loads(AGREED.read_text()) if AGREED.exists() else []:
        if same(x):
            (covers if x["kind"].startswith("cover") else pages).add(x["page"])
    whole = any(x["whole_document"] for x in marked)
    return lambda page, read=False: whole or page in pages or page in covers and not read
