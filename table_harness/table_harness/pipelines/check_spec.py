"""Check tables against spec files. No model, and nothing is changed: a finding says where a table breaks a rule of its kind.

A spec (specs/tables/*.json) holds structure and rules, never the values of one document:
  recognise     "headers": the printed names of the columns, a list of spellings for each; or "titles": a pattern for a heading row inside a table;
                or "header_patterns": a pattern for each column; or "first_row": the same for a table that has no heading
  columns       for tables with fixed columns: name, pattern, required, unique, order ("rising")
  sequence      for tables whose first column always has the same labels in the same order, from one page to the next
  cells         for tables where given columns are filled in every row: names, required, patterns, together (all of them or none), one_amount (a cell that holds one amount), heading_rows, ignore
  values        for tables of labels and amounts: what an amount looks like, and how its cell starts
  labels        for the same tables: labels that always have an amount. Two of them in one cell are two rows run together
  continued_row the columns that are empty when a row goes on from the page before; allowed only in the first row of a page
  not_data, headings, notes   rows that are no data
  waivers       findings a person has seen and accepted: match (text in the finding), document (optional: only there), reason
A cell holding "<<" is merged with the one on its left, "^^" with the one above.
"""
import json
import re
from collections import Counter
from functools import lru_cache
from pathlib import Path

LEFT, UP = "<<", "^^"
SPECS = Path(__file__).resolve().parents[2] / "specs/tables"
rx = lru_cache(None)(lambda p: re.compile(p, re.I | re.S))
flat = lambda s: " ".join(s.split())  # noqa: E731


def load(folder=SPECS):
    return [json.loads(f.read_text()) for f in sorted(Path(folder).glob("*.json"))]


def sections(rows, specs):
    """[(spec, number of its first row, its rows)]: a table is one section, or several where heading rows of a known kind stand inside it."""
    for s in specs:
        want = s["recognise"].get("headers")
        if want and len(rows[0]) == len(want) and all(flat(c).casefold() in [w.casefold() for w in ws] for c, ws in zip(rows[0], want)):
            return [(s, 1, rows[1:])]
    for s in specs:  # headers written as patterns; they may stand below a title or a sentence
        want = s["recognise"].get("header_patterns")
        for i, r in enumerate(rows[:4] if want else []):
            if len(r) == len(want) and all(rx(w).fullmatch(flat(c)) for w, c in zip(want, r)):
                return [(s, i + 1, rows[i + 1:])]
        first = s["recognise"].get("first_row")
        if first and len(rows[0]) == len(first) and all(rx(w).fullmatch(flat(c)) for w, c in zip(first, rows[0])):
            return [(s, 0, rows)]
    out, now = [], None
    for i, r in enumerate(rows):
        if r[0] and all(c in ("", LEFT) for c in r[1:]):
            hit = [s for s in specs if s["recognise"].get("titles") and rx(s["recognise"]["titles"]).fullmatch(flat(r[0]))]
            if hit:
                now = (hit[0], i + 1, [])
                out.append(now)
                continue
        if now:
            now[2].append(r)
    return out


def check_document(tables, specs, document=""):
    """tables: [(page, block id, rows)] in reading order. Returns (findings, seen): seen lists (page, block, spec) of every section that was checked."""
    found, seen, memory = [], [], {}
    for page, block, rows in tables:
        first_on_page = not any(p == page for p, _, _ in seen)
        parts = sections(rows, specs)
        if not parts:  # a table without its heading, going on from the page before
            for s in specs:
                last = memory.get(s["table"], {})
                if s.get("sequence") and last.get("page") in (page, page - 1) and flat(rows[0][0]) in s["sequence"]:
                    parts = [(s, 0, rows)]
        for s, start, body in parts:
            seen.append((page, block, s["table"]))
            state = memory.setdefault(s["table"], {"codes": set()})

            def say(rule, row, col, what, level="error"):
                text = f"{rule}: {what}"
                if not any(rx(w["match"]).search(text) and rx(w.get("document", "")).match(document) for w in s.get("waivers", [])):
                    found.append({"page": page, "block": block, "row": row, "col": col, "spec": s["table"], "version": s["version"], "rule": rule, "level": level, "found": what[:300]})

            data = [(start + i, r) for i, r in enumerate(body) if not (s.get("not_data") and rx(s["not_data"]).fullmatch(flat(" ".join(c for c in r if c not in (LEFT, UP)))))]
            if s.get("sequence"):
                _labels(s, data, state, first_on_page, say, page)
            elif s.get("cells"):
                _cells(s, data, state, first_on_page, say, page)
            else:
                (_fixed if s.get("columns") else _amounts)(s, data, state, first_on_page, say)
            state["page"] = page
            first_on_page = False
    return found, seen


def _fixed(s, data, state, first_on_page, say):
    empty_ok = s.get("continued_row", {}).get("when_empty", [])
    for n, (i, r) in enumerate(data):
        goes_on = n == 0 and first_on_page and all(r[k] in ("", UP) for k, c in enumerate(s["columns"]) if c["name"] in empty_ok) and state.get("page")
        for k, c in enumerate(s["columns"]):
            v = flat(r[k])
            if goes_on or v == LEFT:
                continue
            if c.get("required") and v in ("", UP):
                say("row cut in two" if c["name"] in empty_ok else "empty cell", i, k, f"no {c['name']}: " + " | ".join(x[:40] for x in r))
                break
            if v and c.get("pattern") and not rx(c["pattern"]).fullmatch(v):
                say("value does not fit the column", i, k, f"{c['name']}: {v}")
            elif v and c.get("order") == "rising":
                if v in state["codes"]:
                    say("same key twice", i, k, v)
                elif state.get("last") and v < state["last"]:
                    say("order", i, k, f"{state['last']} -> {v}")
                state["codes"].add(v)
                state["last"] = v


def _cells(s, data, state, first_on_page, say, page):
    """Tables where some columns must be filled in every row. A row with only its first cell filled is a heading, if the spec allows headings."""
    rule, names = s["cells"], s["cells"]["names"]
    for n, (i, r) in enumerate(data):
        filled = [k for k, c in enumerate(r) if c not in ("", LEFT, UP)]
        text = flat(" ".join(r[k] for k in filled))
        if not filled or n == 0 and first_on_page:
            continue  # the first row may go on from the page before
        if rule.get("heading_rows") and filled == [0] or rule.get("ignore") and rx(rule["ignore"]).match(text):
            continue
        shown = " | ".join(x[:60] for x in r)
        need = rule.get("required", [])
        if len(need) > 1 and all(r[k] == "" for k in need):
            say("row cut in two", i, need[0], shown)
            continue
        for k in need:
            if r[k] == "":
                say("empty cell", i, k, f"no {names[k]}: {shown}")
        for k, pattern in rule.get("patterns", {}).items():
            v = flat(r[int(k)])
            if v and v not in (LEFT, UP) and not rx(pattern).match(v):
                say("value does not fit the column", i, int(k), f"{names[int(k)]}: {v}")
        for k, pattern in rule.get("one_amount", {}).items():
            many = rx(pattern).findall(r[int(k)])
            if len(many) > 1:
                say("several rows in one", i, int(k), f"{len(many)} amounts: {shown}")
        group = rule.get("together", [])
        gone = [k for k in group if r[k] == ""]
        if gone and any(r[k] not in ("", LEFT, UP) for k in group):
            say("part of a row is missing", i, gone[0], f"no {', '.join(names[k] for k in gone)}: {shown}")


def _labels(s, data, state, first_on_page, say, page):
    order = s["sequence"]
    for n, (i, r) in enumerate(data):
        label = flat(r[0])
        if not label or label == UP:
            if not (n == 0 and first_on_page):
                say("row cut in two", i, 0, " | ".join(x[:60] for x in r))
            continue
        if label not in order:
            say("unknown label", i, 0, label)
            continue
        k, last = order.index(label), state.get("last")
        if last is not None and k != (last + 1) % len(order):
            between = range(state["page"], page + 1)
            say("label missing or out of order", i, 0, f"{order[last]} -> {label}" + (f", look at pages {between[0]} to {page}" if len(between) > 1 else ""))
        state["last"] = k
        if all(c in ("", LEFT) for c in r[1:]):
            say("empty cell", i, 1, label)


def _main_and_sub(cell, two):
    """The reader writes an indented row as "main row: sub-row"; that is one row, not two in one."""
    main, colon, sub = cell.partition(": ")
    return bool(colon) and sorted([main, sub]) == sorted(two)


@lru_cache(None)
def two_labels(text, labels):
    """Two known labels that together are this text, one after the other or with their words mixed; or None."""
    if text in labels:
        return None
    words, bags = Counter(re.findall(r"\w+", text)), _bags(labels)
    inside = [(w, b) for w, b in bags if b and not b - words]
    return next(([x, y] for n, (x, a) in enumerate(inside) for y, b in inside[n + 1:] if a + b == words), None)


@lru_cache(None)
def _bags(labels):
    return [(w, Counter(re.findall(r"\w+", w))) for w in sorted(labels)]


def _amounts(s, data, state, first_on_page, say):
    if not data:
        return
    v, wide, labels = s["values"], len(data[0][1]), s["labels"]
    looks, starts, marks = rx(v["looks_like"]), rx(v["starts_like"]), ("", LEFT, UP)
    known, groups = {w.casefold() for w in labels}, frozenset(w.casefold() for w in s.get("group_labels", []))
    known = frozenset(known)
    bare = lambda c: re.sub(r"(?<=[^\W\d_)])[\d,¹²³*† ]+$|(?<=\))[\d,¹²³*†]+$", "", flat(c)).casefold()  # without its note marks  # noqa: E731
    share = lambda k: [bool(starts.match(flat(r[k]))) for _, r in data if r[k] not in marks]  # noqa: E731
    first = v.get("first_column") or next((k for k in range(1, wide) if share(k) and sum(share(k)) >= 0.5 * len(share(k))), wide - 1)  # where the amounts begin
    begun = False
    for i, r in data:
        filled = [c for c in r if c not in marks]
        text = flat(" ".join(filled))
        if not filled or rx(s["headings"]).fullmatch(text) or not begun and all(c in marks for c in r[:first]):
            continue  # names of the amount columns, or the end of a row from the page before
        begun = True
        name, values = flat(r[0]), r[first:]
        for k, c in enumerate(r[:first]):
            two = two_labels(bare(c), known | groups) if c not in marks else None
            if two and not _main_and_sub(bare(c), two):
                say("two labels in one cell", i, k, f"{' + '.join(two)}: {flat(c)}")
        goes_on = first_on_page and i == data[0][0] and state.get("page")  # the rest of a row from the page before
        if not goes_on and any(starts.match(flat(c)) for c in r[:first]) and not any(starts.match(flat(c)) for c in values) and not all(c == LEFT for c in values):
            say("amount in a label column", i, 0, " | ".join(x[:60] for x in r))
        elif all(c in marks for c in r[:first]) and UP not in r[:first] and not rx(s["notes"]).match(text):
            say("row without a label", i, 0, " | ".join(x[:60] for x in r))
        elif all(c in ("", LEFT) for c in r[1:]):
            if bare(name) in known:
                say("no amount", i, first, name)
        elif all(c == "" for c in values):
            say("no amount", i, first, " | ".join(x[:70] for x in r))
        elif "" in values and any(c not in marks for c in values):
            say("one amount missing", i, first + values.index(""), " | ".join(x[:60] for x in r))
        elif bare(name) in known and not rx(s.get("told_in_words", "(?!)")).match(name) and not any(looks.search(c) for c in r[1:] if c not in marks) and UP not in values:
            say("does not look like an amount", i, first, flat(" ".join(values)), "look")
