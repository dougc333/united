from __future__ import annotations

import importlib.util
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("table_review_merged_server", ROOT / "table-review" / "server.py")
assert SPEC and SPEC.loader
server = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = server
SPEC.loader.exec_module(server)


def test_merged_boxes_are_returned_for_the_current_page_only():
    tables = [
        {
            "kind": "merged", "file": "m0003-0004-0", "pages": [3, 4], "rows": 12, "cols": 2,
            "boxes": [
                {"page": 3, "bbox": [10, 600, 590, 780], "page_w": 612, "page_h": 792},
                {"page": 4, "bbox": [10, 20, 590, 300], "page_w": 612, "page_h": 792},
            ],
        },
        {"kind": "page", "file": "p0003-t1", "pages": [3, 3], "boxes": []},
    ]

    boxes = server._merged_boxes_on_page("docling", tables, 4)

    assert boxes == [{
        "id": "docling:m0003-0004-0", "engine": "docling", "file": "m0003-0004-0",
        "pages": [3, 4], "rows": 12, "cols": 2, "bbox": [10, 20, 590, 300],
        "page_w": 612, "page_h": 792, "part": 2, "parts": 2,
    }]
