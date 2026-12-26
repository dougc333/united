"""Directories printed as a ruled table: one row of the table -> one row per provider."""
from __future__ import annotations

import re

import layouts

HEAD = layouts.SPECS["table"]["columns"]                  # field, and the headings that stand for it
VENDORS = layouts.SPECS["vendors"]
PHONE = re.compile(r"\(?\b\d{3}\)?[ .\-]*\d{3}[ .\-]*\d{4}\b")


def clean(c):
    return re.sub(r"\s+", " ", c or "").strip()


def header(cells):
    """Column number -> field, when the row is a heading row."""
    found, used = {}, set()
    for i, c in enumerate(cells):
        for f, rx in HEAD:
            if f not in used and re.search(rx, c, re.I):
                found[i] = f
                used.add(f)
                break
    return found if set(layouts.SPECS["table"]["recognize"]["headings"]) <= used else {}


def tables(doc, num):
    """All tables of a page as clean rows; columns empty in every row are dropped."""
    for t in doc[num - 1].find_tables().tables:
        rows = [[clean(c) for c in r] for r in t.extract()]
        keep = [i for i in range(t.col_count) if any(r[i] for r in rows)]
        yield [[r[i] for i in keep] for r in rows]


def find_header(doc):
    """The heading row, printed on the first pages only in some lists. A heading over two or three lines is joined."""
    for n in range(1, min(len(doc), 4) + 1):
        for rows in tables(doc, n):
            for k in (1, 2, 3):
                h = header([" ".join(c for c in col if c) for col in zip(*rows[:k])])
                if h and (k == 1 or not PHONE.search(" ".join(rows[k - 1]))):
                    return h, len(rows[0])
    return {}, 0


def read(doc, num, head, width):
    out, phones = [], []
    for rows in tables(doc, num):
        for r in rows:
            here = header(r)
            if here:
                head, width = here, len(r)
                continue
            if len(r) != width or not PHONE.search(" ".join(r)):
                continue
            d = {f: r[i] for i, f in head.items()}
            for f, rx in (("phone", PHONE.pattern), ("zip", r"^\d{5}(-\d{4})?$"), ("state", r"^[A-Z]{2}$")):     # a cell can slip into the next column
                if f in head.values() and not re.search(rx, d.get(f, "")):
                    d[f] = next((c for c in r if re.search(rx, c)), d.get(f, ""))
            if not d.get("name"):
                d["name"] = next((c for c in r[:3] if re.search(r"[A-Za-z]{3}", c)), "")
            m = re.match(r"^(.*?)\s+([A-Z][A-Za-z .'\-]+), ([A-Z]{2})\s+(\d{5})", d.get("address", ""))
            if not d.get("city") and m:                       # street and city share a cell: split at the last street word later
                d["address_full"] = d["address"]
                d["state"], d["zip"] = m.group(3), m.group(4)
            z = re.match(r"^(\d{5})\s+(\S.*)$", d.get("zip", ""))
            if z:
                d["zip"], d["county"] = z.group(1), z.group(2)
            ph = PHONE.findall(d.get("phone", ""))
            phones += [re.sub(r"\D", "", p)[-10:] for p in ph]
            out.append({"page": num, "col": 1, "y": 0, "layout": "table", "section": "", "print_state": "", "county": d.get("county", ""),
                        "specialty": d.get("specialty", ""), "name": d.get("name", ""), "group": "", "provider_id": "", "npi": "", "license": "",
                        "address": d.get("address", ""), "city": d.get("city", ""), "state": d.get("state", ""), "zip": d.get("zip", ""),
                        "phone": ph[0] if ph else "", "codes": "", "notes": "", "accepting": d.get("accepting", ""), "more_address": False,
                        "fields": {k: d[k] for k in ("email", "web", "languages", "ages", "text") if d.get(k)},
                        "seen": [("phone", re.sub(r"\D", "", p)[-10:], num) for p in ph]})
    return out


def vendors(doc, num):
    """The page "National Vendors": Provider(s), Phone Number, WebSite. A service is printed over its vendors; a name can take several lines."""
    cells = []
    for b in doc[num - 1].get_text("dict")["blocks"]:
        for l in b.get("lines", []):
            for s in l["spans"]:
                if s["text"].strip():
                    cells.append((s["bbox"][0], s["origin"][1], clean(s["text"])))
    head = [(x, y) for x, y, t in cells if t == VENDORS["recognize"]["phone_heading"]]
    web = [(x, y) for x, y, t in cells if re.fullmatch(VENDORS["recognize"]["web_heading"], t)]
    if not head or not web:
        return []
    px, wx, top = head[0][0], web[0][0], head[0][1]
    under = sorted((c for c in cells if c[1] > top + 3), key=lambda c: (c[1], c[0]))
    left = [c for c in under if c[0] < px - 5]
    keys = [c for c in under if abs(c[0] - px) < 5 and (PHONE.search(c[2]) or c[2].lower().startswith("see web"))]
    out, service = [], ""
    for i, (_, y, phone) in enumerate(keys):
        before = keys[i - 1][1] if i else top
        after = keys[i + 1][1] if i + 1 < len(keys) else 9999
        mine = [c for c in left if y - 2 <= c[1] < after - 2]
        name, last = [], y
        for c in mine:                                     # the name goes on while the lines are close
            if c[1] - last > 17:
                break
            name.append(c[2])
            last = c[1]
        over = [c[2] for c in left if before + 2 < c[1] < y - 2]
        gap = [c[2] for c in left if before + 2 < c[1] < y - 2 and c[1] > ends]  if i else over
        service = " ".join(gap) or service
        ends = last
        site = "".join(c[2] for c in under if abs(c[0] - wx) < 5 and y - 2 <= c[1] < after - 2)
        ph = PHONE.findall(phone)
        out.append({"page": num, "col": 1, "y": round(y, 1), "layout": "vendors", "section": VENDORS["section"], "print_state": "", "county": "", "specialty": service,
                    "name": " ".join(name), "group": "", "provider_id": "", "npi": "", "license": "", "address": "", "city": "", "state": "", "zip": "",
                    "phone": ph[0] if ph else "", "codes": "", "notes": "", "accepting": "", "more_address": False, "fields": {"web": site} if site else {},
                    "seen": [("phone", re.sub(r"\D", "", p)[-10:], num) for p in ph]})
    return out
