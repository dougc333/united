"""The policy state machine: walks a document's pages in order and writes one rule for every benefit cell, with everything it depends on.

State:   plan, year   from the first pages
         path         the headings above
         section      the title printed over a table ("Medical benefits")
         benefit      the first label column, or a label row that stands over other rows
         service      the second label
         heads        what each column holds: a network tier, a yes/no question, limits, or the amount
Moves:   heading           -> new path; the benefit and service end
         title row         -> new section
         label row         -> new benefit; its notes and prior authorization start empty
         blank or merged   -> the benefit goes on, also over a page break
         table without its own headings right after a table of the same width -> it goes on: same heads, same benefit
         "Prior Authorization Requirement ..." across the table -> kept with the benefit it stands under
         footnote mark     -> the footnote's text is added to the rule

A rule keeps the printed wording, page, block and row, so it can be checked against the PDF.
Nothing is dropped in silence: `unread` lists every table word that is in no rule and no state, and load() refuses a document that has any,
or that lacks what its kind must have (REQUIRED). The idea of refusing is from geha/table_reviewer/chatbot/load/rules.py.
"""
import json
import re
import sqlite3
from collections import Counter

from page_html import LEFT, UP

_TIER = re.compile(r"in-network|out-of-network|\bnetwork\b|non-network|designated|dentro de la red|fuera de la red|with(?:out)? medicaid|con (?:la )?|sin (?:la )?protecci|medicaid|medicare|dual complete|tier \d|preferred|retail|mail.?order|plan [a-z]\b|proveedor|participating|participante|\bproviders?\b", re.I)
_NOTES = re.compile(r"limitation|limitaciones|exception|excepciones|important information|why this matters|por qu[eé] es importante|instructions|comment|notes?$|rules about", re.I)
_ASKS = re.compile(r"^(?:does|do|is|are|se aplica)\b.*(?:apply|limit|deductible|deducible|l[ií]mite)", re.I)
_LABEL = re.compile(r"service|benefit|event|question|concern|description|need|term|categor|provider$|resource|servicio|beneficio|problema|pregunta|necesi", re.I)
_VALUE = re.compile(r"\$\s?\d|\d\s?%|\bno charge\b|\bnot covered\b|^covered|\bcopay|coinsurance|^(?:yes|no|none|not applicable|n/a|s[ií]|ninguno)\b\.?|sin cobertura|con cobertura|coseguro|copago|allowance|\bunlimited\b", re.I)
_PRIOR = re.compile(r"prior authoriz|pre-?authoriz|prior approval|preautorizaci|autorizaci[oó]n previa|referral (?:needed|required|is required)", re.I)
_LIMIT = re.compile(r"\blimit(?:ed|s)?\b|\bup to \d|\bper (?:year|calendar year|policy year|month|week|day|lifetime|tooth)|\bevery \d+|\d+ (?:visits?|days?|trips?|exams?|units?|hours?|months?)\b|\bhasta \d|\bpor a[nñ]o|cada \d+|l[ií]mite", re.I)
_OUT = re.compile(r"\bnot covered\b|\bdoes not cover\b|\bdo(?:es)? not (?:pay|cover)|\bno coverage\b|exclu(?:ded|sion)|sin cobertura|no (?:est[aá] )?cubiert|no cubre", re.I)
_INLINE = re.compile(r"(?<![\w-])((?:Designated (?:Virtual )?Network(?: Providers?)?(?: and Network)?|Non-Preferred Network|Out-of-Network|Network|Retail|Mail-Order|Free ?-?Standing(?: Lab| Facility| X-ray| Office)?|Office(?: Lab| Visit)?|Hospital(?: Lab| X-ray)?|Ambulatory Surgery (?:Ctr|Center)|Ground Ambulance|Air Ambulance|Individual|Family|Inpatient|Outpatient)):? (?=\$|\d|None|No |Not |Yes|0%)")
_MARK = re.compile(r"(?<=[A-Za-zÀ-ÿ)])((?:\d(?:,\d)*)|[¹²³⁴⁵⁶⁷⁸⁹]+(?:,[¹²³⁴⁵⁶⁷⁸⁹]+)*|\*{1,3}|[†‡Ω¥])(?=$|\s|[.,;])")
_NOTE_TEXT = re.compile(r"^\s*([¹²³⁴⁵⁶⁷⁸⁹]|\d(?= ?[A-ZÁÉ])|\*{1,3}|[†‡Ω¥])\s*(\S.{12,})", re.S)
_SUPER = str.maketrans("¹²³⁴⁵⁶⁷⁸⁹", "123456789")


def amounts(text):
    """The numbers of a cell, by what they are."""
    v = {}
    for key, rx in (("copay", r"\$\s?([\d,]+(?:\.\d+)?)\s*(?:copay|co-pay|de copago|per |por )"), ("coinsurance", r"(\d+(?:\.\d+)?)\s?%"), ("dollars", r"\$\s?([\d,]+(?:\.\d+)?)")):
        got = [float(x.replace(",", "")) for x in re.findall(rx, text, re.I) if x.strip(",")]
        if got and not (key == "dollars" and "copay" in v and len(v["copay"]) == len(got)):
            v[key] = got
    if re.search(r"deductible does not apply|deductible waived|no se aplica (?:el )?deducible", text, re.I):
        v["deductible_applies"] = False
    if m := re.findall(r"(\d+)\s+(?:one-way )?(visits?|days?|trips?|exams?|hours?|visitas?|d[ií]as?)\b", text, re.I):
        v["count"] = [[int(a), b.lower()] for a, b in m]
    return v


def kind_of(text, role=""):
    t = text.strip()
    if role == "asks":
        return "yes or no"
    if re.match(r"(?:not covered|no (?:est[aá] )?cubiert|sin cobertura|not applicable)", t, re.I):
        return "not covered"
    if role == "notes":
        return "prior authorization" if _PRIOR.search(t) else "limit" if _LIMIT.search(t) else "exclusion" if _OUT.search(t) else "none" if re.fullmatch(r"(?:none|ninguna|ninguno|n/a)\.?", t, re.I) else "note"
    if re.search(r"\$\s?\d|\d\s?%|no charge|sin costo", t, re.I) or re.search(r"\bnone\.?$", t, re.I) or re.match(r"none\b", t, re.I):
        return "cost"
    if re.match(r"(?:covered|con cobertura|cubierto|yes|s[ií]\b)", t, re.I):
        return "covered"
    return "prior authorization" if _PRIOR.search(t) else "limit" if _LIMIT.search(t) else "text"


def _full(row):
    """The text of a row that has one cell with text, or None."""
    own = [c for c in row if c not in ("", LEFT, UP)]
    return own[0] if len(own) == 1 and row[0] == own[0] and UP not in row else None


def _roles(heads, rows):
    """label, tier, asks, notes or value for each column."""
    n, out = len(heads), []
    for c, h in enumerate(heads):
        cells = [r[c] for r in rows if r[c] not in ("", LEFT, UP)]
        worth = sum(bool(_VALUE.search(x)) for x in cells) / max(1, len(cells))
        if c and _ASKS.search(h):
            role = "asks"
        elif c and _NOTES.search(h):
            role = "notes"
        elif c and h and _TIER.search(h):
            role = "tier"
        elif c == 0 or c < n - 1 and worth < 0.4 and (not h or _LABEL.search(h)) and all(x == "label" for x in out):
            role = "label"
        else:
            role = "value"
        out.append(role)
    return out


def _is_head(row, below):
    """Names of columns, not a row of the table."""
    own = [c for c in row if c not in (LEFT, UP)]
    words = [c for c in own if c]
    if any(re.match(r"[•·▪]", c) or len(c) > 60 and c.endswith(".") and not re.search(r"pay|amount", c, re.I) for c in words):
        return False
    if len(words) < 2 and not (row[0] == "" and words) or any(re.search(r"\$\s?\d|\d\s?%", c) for c in words):
        return False
    rest = [c for c in row[1:] if c not in ("", LEFT, UP)]
    if len(row) >= 3 and row[0] and len(rest) == len(row) - 1 and all(len(c) < 90 and not re.match(r"(?:yes|no|s[ií]|none)\b", c, re.I) for c in rest) and not any(_VALUE.search(c) and not re.fullmatch(r"covered|cubierto|copay(?:ment)?|coinsurance", c, re.I) for c in rest):
        under = [c for r in below for c in r[1:] if c not in ("", LEFT, UP)]
        if len(below) >= 2 and sum(bool(_VALUE.search(c) or _LIMIT.search(c)) for c in under) >= 0.4 * max(1, len(under)):
            return True  # names over columns of amounts, yes and no, or limits
    if any(re.fullmatch(r"(?:yes|no|none|covered\.?|not covered|n/a|con cobertura)", c, re.I) for c in words[1:] if len(words) > 1 and row[0]):
        return len(words) > 2 and _LABEL.search(row[0] or "") is not None and re.fullmatch(r"covered", words[1], re.I) is not None
    named = sum(bool(_TIER.search(c) or _NOTES.search(c) or _ASKS.search(c) or re.search(r"pay\b|amounts?$|answers?|coverage|covered|cost|pag[ao]|respuesta|definition|limits?$", c, re.I)) and len(c) < 140 for c in rest)
    return bool(rest) and (named >= 0.6 * len(rest)) and (row[0] == "" or bool(_LABEL.search(row[0])) or named == len(rest) and len(row[0]) < 60)


class Machine:
    def __init__(self, document, pages, waiting=()):
        self.waiting = {int(p) for p in waiting}  # pages with a table that still needs the model
        self.document, self.pages = document, {int(p): b for p, b in pages.items()}
        self.rules, self.unread, self.last = [], [], None
        self.plan, self.year = self._plan()
        self.path, self.section, self.benefit, self.service, self.about, self.place, self.used = [], "", "", "", False, "", True

    def _plan(self):
        first = [b["text"] for p in sorted(self.pages)[:6] for b in self.pages[p] if b["type"] != "table" and b["text"]]
        years = Counter(re.findall(r"(?<!\d)(20[2-3]\d)(?!\d)", self.document.rsplit("/", 1)[-1])) or Counter(y for t in first for y in re.findall(r"(?<!\d)(20[2-3]\d)(?!\d)", t))
        named = [t for p in sorted(self.pages)[:6] for b in self.pages[p] if b["type"] == "heading" for t in [b["text"]]]
        plan = next((t for t in named if re.search(r"\((?:HMO|PPO)[^)]*\)|\b(?:EPO|HMO|PPO|POS)\b.*\d|Essential Plan", t) and not t.startswith(("|", "Coverage"))), "")
        return plan, max(years, key=lambda y: (years[y], y)) if years else ""

    def rule(self, page, block, row, kind, wording, **more):
        r = {"id": len(self.rules) + 1, "document": self.document, "plan": self.plan, "year": self.year, "path": [t for _, t in self.path], "section": self.section,
             "benefit": self.benefit, "service": self.service, "tier": "", "setting": "", "kind": kind, "wording": wording, "values": amounts(wording), "page": page, "block": block, "row": row, **more}
        if self.place and row and not r["setting"]:
            r["setting"] = self.place
        self.used = True
        self.rules.append(r)
        return r

    def label(self, page, block, row, benefit, service=""):
        """A new benefit. A label that no row used is a rule of its own, so that it isn't lost."""
        self.flush()
        self.benefit, self.service, self.place, self.used, self.at = benefit, service, "", False, (page, block, row)

    def flush(self):
        if not self.used and self.benefit:
            place, self.place = self.place, ""
            self.rule(*self.at, "text", self.benefit)
            self.place = place
        self.used = True

    # --- tables
    def table(self, page, b):
        rows, n = [list(r) for r in b["rows"]], len(b["rows"][0])
        indent = b.get("indent") or [None] * len(rows)
        indent = indent if len(indent) == len(rows) else [None] * len(rows)
        printed = []
        i, title, over, before = 0, [], [], self.last
        while i < len(rows) - 1 and _full(rows[i]) and not re.match(r"[•·▪]", rows[i + 1][0]) and (LEFT in rows[i] or not (indent[i + 1] and not indent[i] and not _full(rows[i + 1]))):
            title.append(_full(rows[i]))
            i += 1
            if n == 2 and not _is_head(rows[i], rows[i + 1:]) and i:
                break
        heads = None
        for k in range(i, min(i + 1, len(rows))):  # the row after the title
            if _is_head(rows[k], rows[k + 1:]):
                heads, i = [("" if c in (LEFT, UP) else c) for c in rows[k]], k + 1
                over = [c for c in rows[k] if c not in ("", LEFT, UP)]
                printed = [k]
                for c in range(1, n):
                    if rows[k][c] == LEFT and heads[c - 1]:
                        heads[c] = heads[c - 1]
                if i < len(rows) and UP in rows[i] and (rows[i][0] == UP) and not any(_VALUE.search(c) and len(c) < 20 for c in rows[i]):  # second line of headings
                    for c in range(n):
                        low = rows[i][c]
                        heads[c] = low if low not in ("", UP, LEFT) else heads[c]
                    i += 1
                elif i < len(rows) - 1 and rows[i][0] in ("", UP) and sum(bool(c) and c not in (LEFT, UP) for c in rows[i]) >= 2 and all(len(c) < 45 and not re.search(r"\$|\d\s?%", c) and not re.match(r"(?:yes|no|none|not |covered)", c, re.I) for c in rows[i]):
                    heads = [" ".join(x for x in (h, c if c not in (LEFT, UP) else "") if x) for h, c in zip(heads, rows[i])]
                    i += 1
                heads = [re.sub(r"\s*\((?:You will pay|usted pagar)[^)]*\)", "", h, flags=re.I) for h in heads]
                break
        printed = [c for r in rows[printed[0]:i] for c in r if c not in ("", LEFT, UP)] if printed else []
        goes_on = before and before["n"] == n and (before["page"] in (page, page - 1)) and not before["ended"]
        if heads is None and goes_on and title and not any(rows[k][0] == t and LEFT in rows[k] and n == 2 for k, t in enumerate(title)):
            i, title = 0, []  # no headings of its own: its first lines are rows of the table before
        if heads is None and goes_on:
            heads, roles = before["heads"], before["roles"]
        else:
            same = heads is not None and goes_on and before["heads"] == heads
            goes_on = same
            heads = heads or [""] * n
            roles = _roles(heads, rows[i:])
        short = [t for t in title if len(t) < 90 and not t.rstrip().endswith((".", ":"))]
        if not goes_on:
            self.flush()
            self.section, self.benefit, self.service, self.about, self.place = " > ".join(short), "", "", False, ""
        elif short:
            self.section = " > ".join(short)
        for t in title:
            if t not in short:
                self.rule(page, b["id"], 0, kind_of(t, "notes"), t, benefit="", service="", scope="whole table")
        labels = [c for c, r in enumerate(roles) if r == "label"]
        group = self.about and goes_on
        stepped = any(indent)  # this table sets the rows in under their label
        open_start = not goes_on and rows[i:] and rows[i][0] == "" or goes_on and page - 1 in self.waiting and rows[i:] and rows[i][0] == "" or not goes_on and page - 1 in self.waiting and _full(rows[i] if i < len(rows) else [""]) is None
        first_rule = len(self.rules)
        for k in range(i, len(rows)):
            row = rows[k]
            one = _full(row)
            if one is None and row[0] not in ("", LEFT, UP) and all(c in ("", LEFT, UP) for c in row[1:]):
                one = row[0]
            if _is_head(row, rows[k + 1:]) and k > i and sum(_TIER.search(c) is not None for c in row[1:]) >= 1 and not row[0]:  # headings printed again further down
                heads = ["" if c in (LEFT, UP) else c for c in row]
                roles = _roles(heads, rows[k + 1:])
                labels = [c for c, r in enumerate(roles) if r == "label"]
                continue
            if one is not None:
                if k + 1 < len(rows) and re.match(r"[•·▪]", rows[k + 1][0]) and not re.match(r"[•·▪]", one):
                    self.label(page, b["id"], k + 1, one)
                    group = True
                elif _NOTE_TEXT.match(one):
                    self.rule(page, b["id"], k + 1, "footnote", one, benefit="", service="")
                elif _PRIOR.search(one) and len(one) > 60 or len(one) > 130 or one.rstrip().endswith(".") and len(one) > 60:
                    self.rule(page, b["id"], k + 1, kind_of(one, "notes"), one, scope="benefit" if self.benefit else "whole table")
                elif k + 1 < len(rows) and (tables_next := _full(rows[k + 1])) is None and _is_head(rows[k + 1], []) and not rows[k + 1][0]:
                    self.flush()
                    self.section, self.benefit, self.service, self.place, group = one, "", "", "", False  # a new title inside the table
                else:
                    self.label(page, b["id"], k + 1, one)
                    group = True
                continue
            if group and stepped and not indent[k] and row[0] not in ("", UP, LEFT):
                group = False
            listed = [c for c in row if c not in ("", LEFT, UP)]
            if listed and all(re.match(r"[•·▪]", c) for c in listed):  # a list set in columns, under its label
                kind = "exclusion" if _OUT.search(self.benefit) or re.search(r"not cover", self.benefit, re.I) else "covered" if re.search(r"covered services", self.benefit, re.I) else "text"
                for c in listed:
                    for item in filter(None, (x.strip() for x in re.split(r"[•·▪]", c))):
                        self.rule(page, b["id"], k + 1, kind, item)
                continue
            texts = [row[c] for c in labels]
            if texts and texts[0] not in ("", UP, LEFT):
                if group and len(labels) == 1:
                    self.service, self.place = texts[0], ""
                else:
                    self.label(page, b["id"], k + 1, texts[0])
                    group = False
            for t in texts[1:]:
                if t not in ("", UP, LEFT):
                    self.service = t
                elif t == LEFT:
                    self.service = ""
            made, notes = [], []
            alone = [row[c] for c in range(n) if roles[c] != "label" and row[c] not in ("", LEFT, UP)]
            if "asks" in roles and len(alone) == 1 and len(alone[0]) < 80 and not _VALUE.search(alone[0]) and not alone[0].endswith(".") and not any(t not in ("", UP, LEFT) for t in texts):
                self.flush()
                self.place = alone[0]  # "Outpatient" on a line of its own: the amounts below are for that
                continue
            for c in range(n):
                if roles[c] == "label":
                    continue
                text, r = row[c], k
                while text == UP and r > 0:
                    r -= 1
                    text = rows[r][c]
                if text in ("", LEFT, UP):
                    if text == "" and roles[c] == "tier" and any(t not in ("", LEFT) for t in texts):
                        made.append(self.rule(page, b["id"], k + 1, "left blank in the PDF", "", tier=heads[c]))
                    continue
                span = [heads[c]]
                for d in range(c + 1, n):
                    if row[d] != LEFT:
                        break
                    if roles[d] in ("tier", "value"):
                        span.append(heads[d])
                if roles[c] in ("notes", "asks"):
                    notes.append((roles[c], heads[c], text))
                    continue
                tier = " / ".join(dict.fromkeys(h for h in span if h)) if roles[c] == "tier" or _TIER.search(heads[c] or "") else ""
                column = "" if tier else heads[c]
                for setting, part in _parts(text):
                    inside = bool(re.search(r"network", setting, re.I))
                    made.append(self.rule(page, b["id"], k + 1, kind_of(part), part, tier=setting if inside else tier, setting="" if inside else setting, column=column))
            for role, head, text in notes:
                kind = kind_of(text, role)
                if role == "asks":
                    name = "counts toward the out-of-pocket limit" if re.search(r"out-of-pocket|bolsillo", head, re.I) else "deductible applies"
                    for m in made:
                        m.setdefault("answers", {})[name] = text
                    if made:
                        continue
                if kind != "none":
                    for m in made:
                        m.setdefault("conditions", []).append({"kind": kind, "wording": text})
                    if not made:
                        self.rule(page, b["id"], k + 1, kind, text, column=head)
                else:
                    for m in made:
                        m.setdefault("conditions", []).append({"kind": "none", "wording": text})
            said = set(_words(" ".join([self.section, self.benefit, self.service, self.place, *(" ".join([r["tier"], r["setting"], r["wording"], r["service"], *(c["wording"] for c in r.get("conditions", [])), *r.get("answers", {}).values()]) for r in made), *([] if made else [x[2] for x in notes])])))
            if any(w not in said for c in row if c not in (LEFT, UP) for w in _words(c)):  # nothing may be dropped: keep the row as it is printed
                made.append(self.rule(page, b["id"], k + 1, "row as printed", " | ".join(c for c in row if c not in ("", LEFT, UP))))
            if not made and not notes and any(t not in ("", UP, LEFT) for t in texts):
                self.rule(page, b["id"], k + 1, "text", " ".join(t for t in texts if t not in ("", UP, LEFT)))
        self.flush()
        self.about = group
        if open_start:
            for r in self.rules[first_rule:]:
                if not r["benefit"] and r["row"]:
                    r["open"] = "the label is on an earlier page that is not read yet" if page - 1 in self.waiting else "no label printed"
        self.last = {"page": page, "n": n, "heads": heads, "roles": roles, "ended": False}
        self._check(page, b, [*heads, *printed], [self.section, *(t for t in title if t in self.section)])

    def _check(self, page, b, heads, title):
        """Every word of the table is in a rule or in the state it was read in."""
        have = Counter()
        text = " ".join([*heads, *title, self.section, self.benefit, self.service, self.place, *(" ".join([r["section"], r["benefit"], r["service"], r["tier"], r["setting"], r.get("column", ""), r["wording"], *(c["wording"] for c in r.get("conditions", [])), *r.get("answers", {}).values()]) for r in self.rules if r["block"] == b["id"] and r["page"] == page)])
        have = set(_words(text))
        lost = [w for r in b["rows"] for c in r if c not in (LEFT, UP) for w in _words(c) if w not in have]
        if lost:
            self.unread.append({"page": page, "block": b["id"], "words": lost[:30]})

    # --- text outside tables
    def sentence(self, page, b, lead=""):
        text = b["text"]
        under = " ".join(t for _, t in self.path)
        out = bool(re.search(r"exclusion|not cover|don.t cover|no cubr", under, re.I))
        for s in re.split(r"(?<=[.!?;])\s+(?=[A-ZÁÉÍÓÚÑ“\"])", text):
            kind = "prior authorization" if _PRIOR.search(s) else "exclusion" if out and len(s) > 15 or _OUT.search(s) else "limit" if _LIMIT.search(s) and re.search(r"\d", s) else "cost" if re.search(r"\$\s?\d|\d\s?%", s) else None
            if kind:
                self.rule(page, b["id"], 0, kind, s, benefit="", service="", section="", **({"lead": lead} if lead else {}))

    def run(self):
        notes, lead, sizes = {}, "", Counter(round(b.get("size") or 0) for bs in self.pages.values() for b in bs if b["type"] == "heading")
        order = sorted(sizes, reverse=True)
        for p in sorted(self.pages):
            for b in self.pages[p]:
                if b["type"] == "watermark" or b["type"] == "figure":
                    continue
                if b["type"] == "table":
                    self.table(p, b)
                    lead = ""
                    continue
                if m := _NOTE_TEXT.match(b["text"]):
                    if b["type"] in ("paragraph", "footer") and self.last and p - self.last["page"] <= 3:
                        notes.setdefault(m[1].translate(_SUPER), []).append((p, m[2].strip()))
                if b["type"] == "footer":
                    continue
                if b["type"] == "heading":
                    r = order.index(round(b.get("size") or 0))
                    text = re.sub(r"\s*\((?:continued|cont\.?|continuaci[oó]n)\)\s*$", "", b["text"], flags=re.I)
                    self.path = [x for x in self.path if x[0] < r] + [(r, text)]
                    if self.last and self.last["page"] == p:
                        self.last["ended"] = True
                    lead = ""
                    continue
                self.sentence(p, b, lead if b["type"] == "item" else "")
                if b["type"] == "paragraph":
                    lead = b["text"][-300:] if b["text"].rstrip().endswith(":") else ""
        for r in self.rules:
            if r["kind"] == "footnote" and (m := _NOTE_TEXT.match(r["wording"])):
                notes.setdefault(m[1].translate(_SUPER), []).append((r["page"], m[2].strip()))
        for r in self.rules:
            if not r["row"]:
                continue
            for m in _MARK.findall(" ".join((r["benefit"] + " |", r["service"] + " |", r["wording"]))):
                for mark in m.translate(_SUPER).split(","):
                    near = [(q - r["page"], t) for q, t in notes.get(mark, []) if 0 <= q - r["page"] <= 8]
                    if near and min(near)[1] not in r.setdefault("footnotes", []):
                        r["footnotes"].append(min(near)[1])
        return self


def _words(t):
    return re.findall(r"[^\W_]+", t.lower())


def _parts(text):
    """'Retail: $10 copay Mail-Order: $25 copay' -> two values, each with its setting."""
    at = list(_INLINE.finditer(text))
    if not at:
        return [("", text)]
    out = [("", text[:at[0].start()].strip())] if text[:at[0].start()].strip() else []
    return out + [(m[1], text[m.end():(at[i + 1].start() if i + 1 < len(at) else len(text))].strip()) for i, m in enumerate(at)]


REQUIRED = {  # what a document of this kind always states; a document without it was read wrongly
    "SBC": {"overall deductible": r"overall deductible", "out-of-pocket limit": r"out-of-pocket\s+limit for this plan", "primary care": r"primary care visit", "specialist": r"specialist visit", "emergency room": r"emergency room care",
            "hospital stay": r"facility fee \(e\.g\., hospital room\)", "tier 1 or generic drugs": r"tier 1|generic drugs"},
    "enrollment guide": {"monthly premium": r"monthly plan premium|prima mensual", "out-of-pocket maximum": r"out-of-pocket maximum|m[aá]ximo anual de gastos", "specialist": r"specialist|especialista", "emergency care": r"emergency care|cuidado de emergencia"},
    "sample policy": {"out-of-pocket limit": r"out-of-pocket limit|maximum you pay per year", "ambulance": r"ambulance"},
}


def kind_of_document(rel_path):
    return "SBC" if re.search(r"SBC|-(?:EPO|HMO|PPO|POS)-.*-(?:INN|NS)-", rel_path) else "enrollment guide" if "-EG-" in rel_path else "sample policy" if "Sample-Medical-Policy" in rel_path else ""


def missing(machine, rel_path):
    need = REQUIRED.get(kind_of_document(rel_path), {})
    return [k for k, rx in need.items() if not any(r["row"] and re.search(rx, f"{r['benefit']} {r['service']} {r['wording']}", re.I) for r in machine.rules)]


def load(db_path, rel_path, pages, waiting=()):
    """Reads one document and stores its rules. Raises instead of storing half a policy."""
    m = Machine(rel_path, pages, waiting).run()
    lack = missing(m, rel_path)
    if lack or m.unread or waiting:
        raise ValueError(f"{rel_path}: not loaded. Missing: {lack}. Table words in no rule: {m.unread[:5]}. Pages waiting for the model: {sorted(waiting)}")
    db = sqlite3.connect(db_path)
    store(db, rel_path, m.rules)
    db.commit()
    return len(m.rules)


def store(db, rel_path, rules):
    db.execute("create table if not exists rules(document, id, plan, year, page, block, row, path, section, benefit, service, tier, setting, kind, wording, vals, conditions, answers, footnotes, primary key(document, id))")
    db.execute("delete from rules where document=?", (rel_path,))
    j = lambda x: json.dumps(x, ensure_ascii=False)  # noqa: E731
    db.executemany(f"insert into rules values({','.join('?' * 19)})", [(rel_path, r["id"], r["plan"], r["year"], r["page"], r["block"], r["row"], j(r["path"]), r["section"], r["benefit"], r["service"], r["tier"], r["setting"], r["kind"], r["wording"],
                    j(r["values"]), j(r.get("conditions", [])), j(r.get("answers", {})), j(r.get("footnotes", []))) for r in rules])
