"""Discover the document categories (group-NN-* folders) that have a runnable harness."""
import importlib.util
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ADDRESS, QUEUE = "127.0.0.1:7243", "united-categories"


def review_port(d: Path) -> int | None:
    """Port the group's own serve_review.py listens on by default (8770 + group number - 1)."""
    m = re.search(r"else (\d{4})", (d / "src" / "serve_review.py").read_text()) if (d / "src" / "serve_review.py").exists() else None
    return int(m.group(1)) if m else None


def categories() -> list[dict]:
    out = []
    for d in sorted(ROOT.glob("group-*")):
        m = re.match(r"group-(\d+)-(.*)", d.name)
        if m and (d / "src" / "harness_text.py").exists() and (d / "files.txt").exists():
            n = sum(1 for l in (d / "files.txt").read_text().splitlines() if l.strip())
            out.append({"id": d.name, "review_port": review_port(d), "rank": int(m.group(1)), "name": m.group(2).replace("-", " "), "pdfs": n})
    return out


def read_qc(group: str) -> dict:
    p = ROOT / group / "qc-result.json"
    return json.loads(p.read_text())["summary"] if p.exists() else {}


_MODS: dict = {}


def harness(group: str):
    """Import the group's own src/harness_text.py under a unique module name (each group ships its own copy)."""
    if group not in _MODS:
        spec = importlib.util.spec_from_file_location("ht_" + group.replace("-", "_"), ROOT / group / "src" / "harness_text.py")
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        _MODS[group] = mod
    return _MODS[group]


_G: dict = {}


def load_group(group: str):
    """Import the group's own qc.py and build_review.py (they share one harness_text module); returns (qc, build_review, ht)."""
    import sys
    if group not in _G:
        src, names = str(ROOT / group / "src"), ("harness_text", "qc", "build_review")
        saved = {k: sys.modules.pop(k) for k in names if k in sys.modules}
        sys.path.insert(0, src)
        try:
            import build_review
            import qc
            _G[group] = (qc, build_review, qc.ht)
        finally:
            sys.path.remove(src)
            for k in names:
                sys.modules.pop(k, None)
            sys.modules.update(saved)
    return _G[group]
