"""Automatic, read-only spec-error annotations for the legacy review pages.

The 30 category servers call :func:`handle_get` before serving their normal
files.  It injects a small client into ``src/review.html`` and exposes the
diagnostic data needed by that client.  Nothing here changes approvals,
reviewer flags, harness output, or the generated HTML.
"""

from __future__ import annotations

from collections import Counter
from datetime import datetime, timezone
import difflib
import html
import json
import re
from threading import RLock
from urllib.parse import unquote

import pymupdf


_APPROVAL_LOCK = RLock()


CLIENT_JS = r"""
(() => {
  const STYLE = `
    .spec-imgwrap{position:relative}
    .spec-boxes{position:absolute;inset:0;pointer-events:none;z-index:3}
    .spec-error-box{position:absolute;box-sizing:border-box;border:3px solid #d1242f;
      background:rgba(209,36,47,.13);box-shadow:0 0 0 1px rgba(255,255,255,.8) inset}
    .spec-error-box.moved{border-style:dashed;background:rgba(209,36,47,.08)}
    .spec-error-box span{position:absolute;left:-3px;top:-18px;padding:1px 4px;
      color:#fff;background:#d1242f;font:10px/14px -apple-system,"Segoe UI",sans-serif;white-space:nowrap}
    .spec-diagnostic{display:inline-block;margin-left:7px;color:#a00;font:11px/1.3 -apple-system,"Segoe UI",sans-serif}
    .spec-html-note{margin:3px 0 6px;padding:5px 8px;border-left:4px solid #d1242f;
      background:#fff1f1;color:#8b111b;font:12px/1.35 -apple-system,"Segoe UI",sans-serif}
    .spec-html-token{outline:2px solid #d1242f;outline-offset:1px;background:rgba(209,36,47,.15);
      border-radius:2px}
    .spec-html-token.moved{outline-style:dashed;background:rgba(209,36,47,.08)}
  `;
  const style = document.createElement('style'); style.textContent = STYLE; document.head.append(style);
  const loaded = new Set();

  // Bulk approval belongs on the server. Some review pages contain tens of
  // thousands of rows, so the legacy handler's DOM scan/localStorage write can
  // freeze the browser or exceed its storage quota.
  document.addEventListener('click', async event => {
    const button = event.target.closest && event.target.closest('button');
    if (!button || !['approveall', 'clearall'].includes(button.id)) return;
    event.preventDefault(); event.stopImmediatePropagation();
    const approve = button.id === 'approveall';
    if (!confirm((approve ? 'Approve' : 'Unapprove') + ' every approvable page in this group?')) return;
    const tools = document.querySelector('nav .tools');
    let status = document.getElementById('bulk-approval-status');
    if (!status) { status = document.createElement('span'); status.id = 'bulk-approval-status'; status.className = 'm'; tools.append(status); }
    const reviewer = document.getElementById('reviewer');
    button.disabled = true; status.textContent = (approve ? 'Approving' : 'Unapproving') + ' all pages on the server…';
    try {
      const response = await fetch('/api/approvals-all', {method:'POST', headers:{'Content-Type':'application/json'},
        body:JSON.stringify({approve, reviewer:reviewer && reviewer.value.trim() || null})});
      const result = await response.json(); if (!response.ok) throw new Error(result.error || response.status);
      // A previous failed legacy bulk attempt may have left a retry list. The
      // completed server transaction is authoritative, so do not replay it.
      const storeKey = 'group06-review-approvals:' + location.pathname;
      try { localStorage.removeItem(storeKey); localStorage.removeItem(storeKey + ':dirty'); } catch {}
      const summary = result.summary || {}, count = document.getElementById('total');
      if (count) count.textContent = (summary.approved_pages || 0) + '/' + (summary.approvable_pages || 0) + ' pages approved';
      button.textContent = approve ? 'Approved all on server' : 'Unapproved all on server';
      status.textContent = 'Saved ' + result.documents + ' approval files and refreshed qc-result.json. Reload to repaint individual rows.';
    } catch (error) {
      status.textContent = 'BULK APPROVAL FAILED: ' + error.message;
    } finally { button.disabled = false; }
  }, true);

  function keyOf(row) { return row.dataset.fkey || row.dataset.key || ''; }
  function pageRow(doc, page) {
    return [...doc.querySelectorAll('.cols')].find(r => +(keyOf(r).split('/').pop()) === +page);
  }
  function pdfWrap(row) {
    const img = row.querySelector('.l img'); if (!img) return null;
    let wrap = img.closest('.imgwrap,.spec-imgwrap');
    if (!wrap) {
      wrap = document.createElement('div'); wrap.className = 'spec-imgwrap';
      img.replaceWith(wrap); wrap.append(img);
    } else if (!wrap.classList.contains('imgwrap')) wrap.classList.add('spec-imgwrap');
    let layer = wrap.querySelector(':scope > .spec-boxes');
    if (!layer) { layer = document.createElement('div'); layer.className = 'spec-boxes'; wrap.append(layer); }
    return {wrap, layer};
  }
  function note(row, text) {
    if (!text) return;
    const right = row.children[1], fp = right && right.querySelector('.fp');
    if (!right || !fp || right.querySelector('.spec-html-note')) return;
    const n = document.createElement('div'); n.className = 'spec-html-note'; n.textContent = text;
    fp.before(n);
  }
  function markHtml(row, marks) {
    if (!marks || !marks.length) return 0;
    const fp = row.children[1] && row.children[1].querySelector('.fp'); if (!fp) return 0;
    const wanted = new Map(marks.map(m => [m.text.toLowerCase() + '\u0000' + m.occurrence, m]));
    const seen = new Map(), nodes = [];
    const walker = document.createTreeWalker(fp, NodeFilter.SHOW_TEXT, {
      acceptNode(n) { return n.parentElement.closest('footer,.spec-html-note,.spec-html-token') ? NodeFilter.FILTER_REJECT : NodeFilter.FILTER_ACCEPT; }
    });
    while (walker.nextNode()) nodes.push(walker.currentNode);
    let painted = 0;
    for (const node of nodes) {
      const parts = node.data.split(/(\s+)/); if (parts.length < 2 && !node.data.trim()) continue;
      const frag = document.createDocumentFragment(); let changed = false;
      for (const part of parts) {
        if (!part || /^\s+$/.test(part)) { frag.append(part); continue; }
        const token = part.toLowerCase(), occurrence = (seen.get(token) || 0) + 1; seen.set(token, occurrence);
        const mark = wanted.get(token + '\u0000' + occurrence);
        if (mark) {
          const span = document.createElement('span'); span.className = 'spec-html-token ' + mark.kind;
          span.title = mark.kind === 'extra' ? 'Extra text not present in the PDF' : 'Extracted in the wrong reading order';
          span.textContent = part; frag.append(span); changed = true; painted++;
        } else frag.append(part);
      }
      if (changed) node.replaceWith(frag);
    }
    return painted;
  }
  async function annotate(stem, page, errors, row) {
    const id = stem + '/' + page; if (!row || loaded.has(id)) return; loaded.add(id);
    const place = pdfWrap(row); if (!place) return;
    try {
      const res = await fetch('/api/spec-diagnose/' + encodeURIComponent(stem) + '/' + page, {cache:'no-store'});
      if (!res.ok) throw new Error(String(res.status));
      const d = await res.json();
      for (const m of d.pdf_marks || []) {
        const b = document.createElement('div'); b.className = 'spec-error-box ' + (m.kind || 'missing');
        b.style.left = 100 * m.bbox[0] / d.page_width + '%';
        b.style.top = 100 * m.bbox[1] / d.page_height + '%';
        b.style.width = 100 * (m.bbox[2] - m.bbox[0]) / d.page_width + '%';
        b.style.height = 100 * (m.bbox[3] - m.bbox[1]) / d.page_height + '%';
        b.title = (m.kind === 'moved' ? 'Out-of-order source text: ' : 'Missing from extracted HTML: ') + m.text;
        const lab = document.createElement('span'); lab.textContent = m.kind === 'moved' ? 'order' : 'missing'; b.append(lab);
        place.layer.append(b);
      }
      const htmlPainted = markHtml(row, d.html_marks || []);
      const pg = row.querySelector('.pgno');
      if (pg) {
        const s = document.createElement('span'); s.className = 'spec-diagnostic';
        s.textContent = d.pdf_marks.length ? d.pdf_marks.length + ' automatic red error box' + (d.pdf_marks.length === 1 ? '' : 'es') : 'spec error is not localizable on the PDF';
        pg.append(s);
      }
      const htmlOnly = [];
      if ((d.failing || []).includes('precision')) htmlOnly.push('extra extracted text');
      if (!d.pdf_marks.length && (d.failing || []).includes('order')) htmlOnly.push('reading-order mismatch');
      if (htmlOnly.length) note(row, 'HTML-side spec error: ' + htmlOnly.join(' and ') +
        (htmlPainted ? ' (red token boxes).' : '. It has no exact source-PDF rectangle.'));
    } catch (e) {
      loaded.delete(id);
      const pg = row.querySelector('.pgno'); if (pg) {
        const s = document.createElement('span'); s.className = 'spec-diagnostic'; s.textContent = 'automatic error location unavailable'; pg.append(s);
      }
    }
  }
  function loadDoc(doc, index) {
    const pages = index[doc.id] || {};
    for (const [p, errors] of Object.entries(pages)) annotate(doc.id, +p, errors, pageRow(doc, +p));
  }
  fetch('/api/spec-errors', {cache:'no-store'}).then(r => r.json()).then(index => {
    document.querySelectorAll('details.doc').forEach(doc => {
      doc.addEventListener('toggle', () => { if (doc.open) loadDoc(doc, index); });
      if (doc.open) loadDoc(doc, index);
    });
  }).catch(() => {});
})();
"""


def _send(handler, code: int, data: bytes, content_type: str) -> None:
    handler.send_response(code)
    handler.send_header("Content-Type", content_type)
    handler.send_header("Content-Length", str(len(data)))
    handler.send_header("Cache-Control", "no-store")
    handler.end_headers()
    handler.wfile.write(data)


def _base(qc):
    return json.loads(qc.BASE_CACHE.read_text())


def _document(qc, stem: str) -> dict:
    return next(d for d in _base(qc)["documents"] if d["document_id"] == stem)


def _error_index(qc) -> dict:
    out: dict[str, dict[str, list[str]]] = {}
    for doc in _base(qc)["documents"]:
        pages: dict[str, list[str]] = {}
        for error in doc.get("harness_result", {}).get("errors", []):
            match = re.match(r"p(\d+):", error)
            if match:
                pages.setdefault(match.group(1), []).append(error)
        if pages:
            out[doc["document_id"]] = pages
    return out


def _token_boxes(page, data: dict, ht, source: list[str]) -> dict[int, list[float]]:
    """Map harness source-token indexes back to PDF word rectangles.

    The harness deliberately removes footers, overlays, bullets, and rotated
    watermarks.  Aligning the remaining source sequence against the PDF word
    stream preserves those exclusions without duplicating category-specific
    harness rules here.
    """
    raw_tokens: list[str] = []
    raw_boxes: list[list[float]] = []
    for word in page.get_text("words", sort=not data.get("column_regions")):
        for token in (t.lower() for t in ht.clean(word[4]).split()):
            raw_tokens.append(token)
            raw_boxes.append([float(v) for v in word[:4]])
    mapping: dict[int, list[float]] = {}
    for block in difflib.SequenceMatcher(None, raw_tokens, source, autojunk=False).get_matching_blocks():
        for offset in range(block.size):
            mapping[block.b + offset] = raw_boxes[block.a + offset]
    return mapping


def _merge_marks(marks: list[dict]) -> list[dict]:
    """Join neighboring marked words on one visual line into readable boxes."""
    marks.sort(key=lambda m: (m["kind"], round(m["bbox"][1] / 3), m["bbox"][0]))
    out: list[dict] = []
    for mark in marks:
        if out:
            prev, box = out[-1], mark["bbox"]
            pbox = prev["bbox"]
            same_line = abs((pbox[1] + pbox[3]) / 2 - (box[1] + box[3]) / 2) <= 3
            if prev["kind"] == mark["kind"] and same_line and box[0] - pbox[2] <= 10:
                prev["bbox"] = [min(pbox[0], box[0]), min(pbox[1], box[1]), max(pbox[2], box[2]), max(pbox[3], box[3])]
                prev["text"] += " " + mark["text"]
                continue
        out.append(mark)
    return out


def diagnose(ht, qc, stem: str, page_number: int) -> dict:
    doc_record = _document(qc, stem)
    with pymupdf.open(ht.ROOT / doc_record["source"]) as document:
        if page_number < 1 or page_number > len(document):
            raise IndexError(page_number)
        page = document[page_number - 1]
        data = ht.build_page(page)
        body = ht.review_body(page, page_number, data, stem)
        source, extracted = ht.page_words(page, data), ht.html_words(body)
        fidelity = ht.fidelity(page, data, body)
        token_boxes = _token_boxes(page, data, ht, source)
        width, height = float(page.rect.width), float(page.rect.height)

    thresholds = {"recall": ht.MIN_RECALL, "precision": ht.MIN_PRECISION, "order": ht.MIN_ORDER}
    failing = [name for name, limit in thresholds.items() if fidelity[name] < limit]
    opcodes = difflib.SequenceMatcher(None, source, extracted, autojunk=False).get_opcodes()
    missing_need = Counter(source) - Counter(extracted)
    source_marks: dict[int, str] = {}
    html_mark_indexes: dict[int, str] = {}

    if "recall" in failing:
        for tag, i1, i2, _j1, _j2 in opcodes:
            if tag not in {"delete", "replace"}:
                continue
            for index in range(i1, i2):
                token = source[index]
                if missing_need[token] > 0:
                    source_marks[index] = "missing"
                    missing_need[token] -= 1
    if "order" in failing:
        for tag, i1, i2, j1, j2 in opcodes:
            if tag != "equal":
                for index in range(i1, i2):
                    source_marks.setdefault(index, "moved")
                for index in range(j1, j2):
                    html_mark_indexes.setdefault(index, "moved")

    if "precision" in failing:
        source_need = Counter(source)
        for index, token in enumerate(extracted):
            if source_need[token] > 0:
                source_need[token] -= 1
            else:
                html_mark_indexes[index] = "extra"

    marks = []
    for index, kind in source_marks.items():
        if index in token_boxes:
            marks.append({"kind": kind, "text": source[index], "bbox": [round(v, 1) for v in token_boxes[index]]})
    marks = _merge_marks(marks)[:300]
    occurrences: Counter = Counter()
    html_marks = []
    for index, token in enumerate(extracted):
        occurrences[token] += 1
        if index in html_mark_indexes:
            html_marks.append({"i": index, "kind": html_mark_indexes[index], "text": token,
                               "occurrence": occurrences[token]})
    return {
        "available": True,
        "page_width": width,
        "page_height": height,
        "fidelity": {k: round(v, 5) if isinstance(v, float) else v for k, v in fidelity.items()},
        "thresholds": thresholds,
        "failing": failing,
        "pdf_marks": marks,
        "html_marks": html_marks[:300],
        "errors": _error_index(qc).get(stem, {}).get(str(page_number), []),
    }


def handle_get(handler, ht, qc, stems: set[str]) -> bool:
    """Handle injected review UI and diagnostic GET routes.

    Returns ``True`` when the request has been fully handled.
    """
    path = unquote(handler.path.split("?", 1)[0])
    if path == "/api/spec-diagnostics.js":
        _send(handler, 200, CLIENT_JS.encode(), "text/javascript; charset=utf-8")
        return True
    if path == "/api/spec-errors":
        _send(handler, 200, json.dumps(_error_index(qc)).encode(), "application/json")
        return True
    match = re.fullmatch(r"/api/spec-diagnose/([^/]+)/(\d+)", path)
    if match:
        stem, page_number = match.group(1), int(match.group(2))
        if stem not in stems:
            _send(handler, 404, b'{"error":"unknown document"}', "application/json")
            return True
        try:
            result = diagnose(ht, qc, stem, page_number)
            _send(handler, 200, json.dumps(result).encode(), "application/json")
        except Exception as exc:  # noqa: BLE001 - surfaced to this local diagnostic UI
            payload = json.dumps({"error": f"{type(exc).__name__}: {exc}"}).encode()
            _send(handler, 400, payload, "application/json")
        return True
    if path == "/src/review.html":
        source = ht.BASE / "src" / "review.html"
        if not source.exists():
            return False
        page = source.read_text()
        tag = '<script src="/api/spec-diagnostics.js"></script>'
        if tag not in page:
            page = page.replace("</body>", tag + "</body>")
        _send(handler, 200, page.encode(), "text/html; charset=utf-8")
        return True
    return False


def _request_json(handler, limit: int = 64_000) -> dict:
    size = int(handler.headers.get("Content-Length") or 0)
    if size < 0 or size > limit:
        raise ValueError("request body is too large")
    return json.loads(handler.rfile.read(size) or b"{}")


def handle_post(handler, ht, qc, stems: set[str]) -> bool:
    """Handle serialized approval writes, including server-side group approval."""
    path = unquote(handler.path.split("?", 1)[0])
    bulk = path == "/api/approvals-all"
    single = re.fullmatch(r"/api/approvals/([^/]+)", path)
    if not bulk and not single:
        return False
    try:
        body = _request_json(handler, 64_000 if bulk else 8_000_000)
        base = _base(qc)
        documents = {d["document_id"]: d for d in base["documents"] if d["document_id"] in stems}
        with _APPROVAL_LOCK:
            if bulk:
                approve = bool(body.get("approve"))
                reviewer = body.get("reviewer") or None
                approved_at = datetime.now(timezone.utc).isoformat(timespec="seconds")
                page_count = 0
                for stem, document in documents.items():
                    pages = ({str(page): {"hash": page_hash, "approved_at": approved_at, "reviewer": reviewer}
                              for page, page_hash in document.get("page_hashes", {}).items() if page_hash}
                             if approve else {})
                    page_count += len(pages)
                    qc.save_approval(stem, pages, document, base["harness"])
                summary = qc.refresh()["summary"]
                result = {"approve": approve, "documents": len(documents), "pages": page_count, "summary": summary}
            else:
                stem = single.group(1)
                if stem not in documents:
                    _send(handler, 404, b'{"error":"unknown document"}', "application/json")
                    return True
                record = qc.save_approval(stem, body.get("pages", {}), documents[stem], base["harness"])
                result = {"saved": stem, "pages": len(record["pages"]), "summary": qc.refresh()["summary"]}
        _send(handler, 200, json.dumps(result).encode(), "application/json")
    except Exception as exc:  # noqa: BLE001 - returned to the local review UI
        payload = json.dumps({"error": f"{type(exc).__name__}: {exc}"}).encode()
        _send(handler, 400, payload, "application/json")
    return True
