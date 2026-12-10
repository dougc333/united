from __future__ import annotations

import importlib.util
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("table_review_server", ROOT / "table-review" / "server.py")
assert SPEC and SPEC.loader
server = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = server
SPEC.loader.exec_module(server)


ONE_ROW_TABLE = """\
| Benefit names collapsed into one large cell with enough meaningful text to identify this table exactly | Values collapsed into another large cell including $50,000 maximum and several other benefit limits |
| --- | --- |
"""


def item(group: str, source: str, page: int = 3) -> dict:
    return {"key": f"{source}#{page}", "group": group, "source": source, "page": page}


def test_substantial_one_row_table_has_signature():
    assert server._table_sig(ONE_ROW_TABLE)


def test_duplicates_cross_documents_only_within_same_group():
    pages = [
        item("group-a", "one.pdf"),
        item("group-a", "two.pdf"),
        item("group-b", "three.pdf"),
    ]
    groups = server._tp_duplicate_groups(pages, lambda _: ONE_ROW_TABLE)
    assert list(groups.values()) == [["one.pdf#3", "two.pdf#3"]]


def test_repetition_inside_one_document_is_not_a_cross_document_duplicate():
    pages = [item("group-a", "one.pdf", 3), item("group-a", "one.pdf", 8)]
    assert server._tp_duplicate_groups(pages, lambda _: ONE_ROW_TABLE) == {}


def test_changed_value_is_not_merged():
    pages = [item("group-a", "one.pdf"), item("group-a", "two.pdf")]
    markdown = {
        "one.pdf": ONE_ROW_TABLE,
        "two.pdf": ONE_ROW_TABLE.replace("$50,000", "$25,000"),
    }
    assert server._tp_duplicate_groups(pages, lambda it: markdown[it["source"]]) == {}
