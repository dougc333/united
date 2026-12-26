"""Lines in reading order -> one row per provider and address. A state machine, no language model.

A row is born at a name: a bold line in the 3 and 4 column designs, an 8 point line in the 5 column design.
A further address printed under the same name makes a further row with the same name and NPI.
Lines flow on from column to column and from page to page, so a provider cut by a page end stays whole.
"""
from __future__ import annotations

import re

import layouts

MISPRINT = re.compile(r"^(?:\(\d{3}\)\s*[\d\- ]{4,10}\d|\d{8,9})(?=\s*,|\s*$)")          # phones printed wrong in the PDF: "(888) -42-2-79", "316339007"
PHONE = re.compile(r"\(?\b\d{3}(?:\)|\)?[ .\-]\s?)\d{3}[ .\-]\d{4}\b")
CSZ = re.compile(r"^(.*?),?\s+([A-Z]{2})\s+(\d{5}(?:-?\d{4})?)$")
CITY = re.compile(r"^[A-Z][A-Za-z.' \-]+, [A-Z]{2} \d{5}")
NPI = re.compile(r"^NPI\s*[:#]\s*(\d{7,10})?$")                                   # some are printed with 8 digits; the check digit test reports them
PID = re.compile(r"^Provider (?:ID\s*:?|#)\s*([A-Z0-9][A-Z0-9\-]*)?$")            # 008007197001, WILL25-7, 001180023AAY
CODES = re.compile(r"^[,\s]*([A-Z]{1,3}|\d{1,2})(\s*,\s*([A-Z]{1,3}|\d{1,2}))*\s*,?$")
SEX = re.compile(r"\((?:M|F|X|U|N|NB)\)(\s*,\s*B)?$")
TAIL = re.compile(r"(?:^|[\s,])\((?:M|F|X|U|N|NB)\)\s*,?(?:\s*B)?$|^B$")            # the end of a name: "(M),", "MD, (F), B" or "B"
HOURS = re.compile(r"^(?:Mo|Tu|We|Th|Fr|Sa|Su|M|T|W|F|SA|SU|TH)\b[A-Za-z,\- ]*\d{1,2}:\d{2}|^(?:Open )?24 Hours", re.I)
ACCEPT = re.compile(r"^(?:(?:Does )?Not )?Accept(?:s|ing)?\b.*(?:Patients?|New|Existing|Male|Female)|^No New Patients", re.I)
LABELS = layouts.SHARED["labels"]                          # printed label -> field
LABEL = re.compile(r"^([A-Z][A-Za-z/&()\- ]{2,40}?)\s*:\s*(.*)$")
STREET = re.compile(r"^(?:\d|P\.?\s?O\.? |Ste |Suite |Unit |Bldg |One )", re.I)


WEB = re.compile(r"^(?:https?:/|www\.)\S*$|^(?:https?://)?[\w\-]+(?:\.[\w\-]+)+(?:/\S*)?$")
MAIL = re.compile(r"^[^\s@]+@[^\s@]+$")
SMALL = {"of", "and", "the", "for", "in", "at", "to", "by", "on", "with", "or", "a", "an", "de", "la", "las", "los", "el", "del", "y", "e", "en", "van", "von", "da", "di", "dba", "as", "from", "per"}
PHRASES = {"prefernottodisplay": "prefer not to display", "nowebsiteaddress": "no website address", "nowebsite": "no website", "notavailable": "Not Available", "notavailable/unknown": "Not Available/Unknown"}


def join_words(parts):
    """Lines of capitalized words. A line that starts small goes on with a word broken at the line end: Derma / tology."""
    out = ""
    for p in parts:
        broken = p[:1].islower() and out[-1:].isalpha() and re.match(r"\w+", p).group() not in SMALL
        out += p if broken or not out else " " + p
    return out


def join_heading(a, b):
    """Headings are printed in Title Case, so a line that starts small goes on with a broken word: Facilit / y, Enferm / ería."""
    return (a + b if b[:1].islower() and a[-1:].isalpha() else a + " " + b).strip()


def join_web(parts):
    """Web and email addresses are cut anywhere at the line end, so the lines go together without a space."""
    out = [""]
    for p in parts:
        done = re.search(r"\w\.[A-Za-z]{2,}(?:/\S*)?$", out[-1])
        if done and (re.match(r"https?:|www\.", p) or "@" in p and "@" in out[-1]):
            out.append("")
        out[-1] += re.sub(r"\.\s+(?=(?:com|org|net|gov)\b)", ".", p)
    return " ".join(PHRASES.get(re.sub(r"\s", "", o).lower(), o) for o in out if o)


def find_csz(lines, i):
    """City, state and ZIP at line i, or broken over lines i and i+1. -> (match, lines used)."""
    m = CSZ.match(lines[i].text)
    if m and ("," in m.group(0) or not re.search(r"\d", m.group(1))):      # not "521 Parnassus Ave FL 40648"
        return m, 1
    if i + 1 < len(lines) and (not lines[i + 1].gap or (lines[i + 1].page, lines[i + 1].col) != (lines[i].page, lines[i].col)) and not re.search(r"\d", lines[i].text) and not CITY.match(lines[i + 1].text):
        m = CSZ.match(lines[i].text + " " + lines[i + 1].text)
        if m and "," in lines[i].text + lines[i + 1].text and not lines[i].text[:1].isdigit():
            return m, 2
    return None, 0


def web_starts(lines, i):
    """A web or email address without a label, whole or going on in the next line."""
    t = re.sub(r"\.\s+(?=(?:com|org|net|gov)\b)", ".", lines[i].text)
    if WEB.match(t) or MAIL.match(t):
        return True
    after = lines[i + 1] if i + 1 < len(lines) else None
    return bool(re.fullmatch(r"[a-z0-9\-]{12,}", t) and after and not after.gap and re.fullmatch(r"[a-z0-9\-]*\.(?:com|org|net|gov)", after.text))


def next_address(lines, i):
    """Does an address start at line i? It must reach its city line within four lines, with no gap or label between."""
    if LABEL.match(lines[i].text) or PHONE.search(lines[i].text):
        return False
    for j in range(i, min(i + 4, len(lines))):
        l = lines[j]
        if j > i and (l.gap or l.bold or l.heading or LABEL.match(l.text)):
            return False
        if find_csz(lines, j)[0]:
            return j > i or bool(l.gap)
    return False


def split_names(bold):
    """The bold lines above a provider's details -> name, group, provider ID."""
    name, group, pid, where = [], [], "", "name"
    for t in bold:
        m = PID.match(t)
        if m:
            pid, where = m.group(1) or "", "id"
        elif where == "id":
            if re.fullmatch(r"\d+|(?=\S*\d)[A-Z0-9\-]+", t):
                pid += t
        elif t.lower().startswith("group name"):
            where = "group"
            group.append(t.split(":", 1)[-1].strip())
        elif where == "group":
            group.append(t)
        else:
            name.append(t)
            if SEX.search(" ".join(name)) and not t.endswith(","):       # "Rori, DO, (F)," goes on with "B" on the next line
                where = "group"
    return join_words(name), join_words([g for g in group if g]), pid


NO_HEADING = {"specialty": "", "county": "", "state": ""}


def rows_from(pages, head=None) -> tuple[list[dict], list[tuple]]:
    """Read pages in order. -> rows, and the lines that belong to no provider. head: the headings that hold where the first page starts; it is kept up to date."""
    lines, meta = [], {}
    for p in pages:
        meta[p.num] = p
        if p.kind == "list":
            lines += p.lines
    rows, orphans = [], []
    cur = None
    head = NO_HEADING.copy() if head is None else head
    last_head = None

    def close():
        nonlocal cur
        if cur:
            r = cur
            if r["_bold"]:
                r["name"], r["group"], pid = split_names(r["_bold"])
                r["provider_id"] = pid or r["provider_id"]
            r["address"], r["codes"] = join_words(r.pop("_addr")), r["codes"].strip(" ,")
            if "symbols" in r["fields"]:
                r["fields"]["symbols"] = ["; ".join(dict.fromkeys(r["fields"]["symbols"]))]
            r["fields"] = {k: (join_web if k in ("web", "email") else " ".join)(v).strip() for k, v in r["fields"].items()}
            if r["fields"].get("county") and r["county_from"] != "heading":                  # printed with the provider itself in Ohio
                r["county"], r["county_from"] = r["fields"]["county"].title(), "entry"
            del r["_bold"], r["_state"], r["_field"]
            if r["npi"] or r["provider_id"] or r["city"] or (r["phone"] and r["name"]):
                rows.append(r)
            else:
                orphans.append((r["page"], r["name"]))
        cur = None

    def new(l, **keep):
        m = meta[l.page]
        return {"page": l.page, "col": l.col + 1, "y": l.y, "layout": m.layout, "section": m.section,
                "print_state": head["state"] or m.state, "county": head["county"] or m.county, "county_from": "heading" if head["county"] else "page head" if m.county else "", "specialty": head["specialty"],
                "name": "", "group": "", "provider_id": "", "npi": "", "license": "", "address": "", "city": "", "state": "", "zip": "",
                "phone": "", "codes": "", "notes": "", "accepting": "", "more_address": False, "fields": {}, "seen": [],
                "_bold": [], "_addr": [], "_state": "name", "_field": None, **keep}

    i = 0
    while i < len(lines):
        l = lines[i]
        t = l.text
        if l.marks and not t:                                   # the symbols alone, under a long name
            if cur:
                cur["fields"].setdefault("symbols", []).extend(l.marks)
            i += 1
            continue
        style = layouts.names(meta[l.page].layout)
        five = style["style"] == "size"                         # California: names are larger, not bold
        if l.heading:
            close()
            joined = last_head == (l.heading, l.page, l.col)
            if last_head and not joined and last_head[0] == l.heading and not t.startswith(head[l.heading]):
                joined = True                       # nothing stands between them: a heading cut by the end of a column or page, "Medicina" / "Interna"
            head[l.heading] = join_heading(head[l.heading], t) if joined else t
            last_head = (l.heading, l.page, l.col)
            i += 1
            continue
        last_head = None
        big = l.size >= style["at_least"] and not l.italic if five else l.bold
        top = i > 0 and (lines[i - 1].page, lines[i - 1].col) != (l.page, l.col)         # first in its column
        if cur and big and CODES.match(t) and top and cur["codes"].endswith(","):        # "W, EB, IB, / R, S, T" cut by a column end
            cur["codes"] += " " + t
            i += 1
            continue
        st = cur["_state"] if cur else ""
        if l.marks and cur and not big:
            cur["fields"].setdefault("symbols", []).extend(l.marks)
        # --- a name starts a new row
        if big and not (st == "phone" and not l.gap and CODES.match(t)) and not (cur and cur["_field"] and not l.gap and CODES.match(t)):
            if not cur or st != "name":
                close()
                cur = new(l)
            if five:
                cur["name"] = (cur["name"] + " " + t).strip()
            else:
                cur["_bold"].append(t)
                m = PID.match(t)
                if m and m.group(1):
                    cur["seen"].append(("pid", m.group(1), l.page))
            cur["notes"] = ",".join(x for x in (cur["notes"], l.notes) if x)
            if l.marks:
                cur["fields"].setdefault("symbols", []).extend(l.marks)
            i += 1
            continue
        if not cur:
            orphans.append((l.page, t))
            i += 1
            continue
        if st == "name" and not five and cur["_bold"] and not l.gap and TAIL.search(t) and split_names(cur["_bold"])[1:] == ("", ""):
            cur["_bold"].append(t)                                       # the end of the name, printed without bold in Indiana
            i += 1
            continue
        if st == "name" and not five and cur["_bold"] and not PID.match(t) and not NPI.match(t):
            # "AMH Tier: 3" or "FQHC: Cumberland Family / Medical Center" can stand between the name and the group or ID
            ahead = next((x for x in lines[i + 1:i + 4] if x.bold), None)
            if ahead and re.match(r"Group Name|Provider ID", ahead.text) and (cur["_field"] or LABEL.match(t)):
                m = LABEL.match(t)
                if m:
                    cur["_field"] = m.group(1).lower().replace(" ", "_")
                cur["fields"].setdefault(cur["_field"], []).append(m.group(2) if m else t)
                i += 1
                continue
        if cur["_field"] == "accepting" and re.match(r"Patients(?=[A-Z])", t):              # printed without a break: "PatientsAreas of Expertise:"
            cur["accepting"], t = cur["accepting"] + " Patients", t[8:]
        m = PID.match(t)
        if m and st in ("name", "id"):
            cur["provider_id"], cur["_state"], cur["_field"] = m.group(1) or "", "id", None
            if m.group(1):
                cur["seen"].append(("pid", m.group(1), l.page))
            i += 1
            continue
        if st == "id" and t.isdigit() and len(t) <= 12 and l.italic:
            cur["provider_id"] += t
            i += 1
            continue
        m = NPI.match(t)
        if m:
            num, used = m.group(1), 1
            if not num and i + 1 < len(lines) and re.fullmatch(r"\d{10}", lines[i + 1].text):
                num, used = lines[i + 1].text, 2
            if num:
                if len(num) == 10:
                    cur["seen"].append(("npi", num, l.page))
                cur["more_npis"] = cur.get("more_npis", 0) + bool(cur["npi"])
                cur["npi"] = cur["npi"] or num
            cur["_state"], cur["_field"] = "address", None
            i += used
            continue
        if t.startswith("State License"):
            cur["license"] = t.split("#", 1)[-1].strip()
            cur["_state"] = "address"
            i += 1
            continue
        # --- a further address of the same provider
        if cur["city"] and (l.gap or (not five and STREET.match(t))) and next_address(lines, i):
            was = cur
            close()
            cur = new(l, **{k: was[k] for k in ("name", "group", "provider_id", "npi", "license", "notes")}, more_address=True)
            cur["_state"] = "address"
            if "symbols" in was["fields"]:
                cur["fields"]["symbols"] = [was["fields"]["symbols"]]
        if not cur["city"]:
            m, used = find_csz(lines, i)
            if m:
                cur["city"], cur["state"], cur["zip"] = m.group(1).strip(" ,"), m.group(2), m.group(3)
                cur["seen"].append(("zip", m.group(3)[:5], lines[i + used - 1].page))
                cur["_state"], cur["_field"] = "phone", None
                i += used
                continue
        elif CITY.match(t):
            cur["extra_city"] = cur.get("extra_city", 0) + 1
            cur["seen"].append(("zip_extra", re.search(r"\d{5}", t).group(), l.page))
        if t.startswith("Phone:"):
            d = re.sub(r"\D", "", t)
            t = f"({d[:3]}) {d[3:6]}-{d[6:]}" if len(d) == 10 else t
        ph = PHONE.search(t)
        lab = LABEL.match(t)
        if ph and (ph.start() <= 1 or ph.start() == 2 and t.startswith("1-")):
            waits = cur["_field"] == "after_hours_phone" and not cur["fields"].get("after_hours_phone", [""])[-1]
            cur["seen"].append(("phone", re.sub(r"\D", "", ph.group()), l.page))
            rest = t[ph.end():].strip().lstrip(" ,")
            if waits:
                cur["fields"]["after_hours_phone"].append(ph.group())
            elif rest.lower().startswith("fax"):
                cur["fields"].setdefault("fax", []).append(ph.group())
            elif not cur["phone"]:
                cur["phone"], cur["codes"] = ph.group(), rest
                cur["_state"] = "phone"
            else:
                cur["fields"].setdefault("other_phones", []).append(ph.group())
            cur["_field"] = None if not waits else "after_hours_phone"
            i += 1
            continue
        m = MISPRINT.match(t)
        if m and cur["city"] and not cur["phone"] and cur["_state"] == "phone":
            cur["phone"], cur["codes"], cur["misprint"] = m.group(), t[m.end():].strip(" ,"), "phone"
            i += 1
            continue
        if t.startswith(",") and cur["city"] and not cur["phone"] and not cur["codes"] and CODES.match(t):       # codes without a phone
            cur["codes"] = t.strip(" ,")
            i += 1
            continue
        if cur["phone"] and not l.gap and CODES.match(t) and (cur["_state"] == "phone" or t.startswith(",")):
            cur["codes"] = (cur["codes"].rstrip(" ,") + ", " + t.lstrip(" ,")).lstrip(" ,")
            i += 1
            continue
        if cur["_field"] in ("web", "email") and not l.gap and " " not in t and not (lab and lab.group(1).lower() in LABELS):
            now = join_web(cur["fields"][cur["_field"]])
            if "@" in t and cur["_field"] == "web" and re.search(r"\.[a-z]{2,}(?:/\S*)?$", now):
                cur["_field"] = "email"
            elif re.search(r"\.[a-z]{2,}/?$", now) and re.match(r"[A-Z][a-z]", t):
                cur["_field"] = "unplaced"
            cur["fields"].setdefault(cur["_field"], []).append(t)
            i += 1
            continue
        if cur["phone"] and not re.search(r"[A-Za-z0-9]", t):        # a line of signs only, explained in the page foot
            cur["codes"] = (cur["codes"] + " " + t).strip()
        elif ACCEPT.match(t):
            cur["accepting"] += "; " * bool(cur["accepting"]) + t                # "Accepting New Patients" and "Does Not Accept Male Patients" can both be printed
            cur["_field"], cur["_state"] = "accepting", "tail"
        elif (cur["city"] or cur["phone"]) and web_starts(lines, i):              # printed without a label
            cur["_field"], cur["_state"] = "email" if "@" in t else "web", "tail"
            cur["fields"].setdefault(cur["_field"], []).append(t)
        elif HOURS.match(t):
            cur["fields"].setdefault("hours", []).append(t)
            cur["_field"], cur["_state"] = "hours", "tail"
        elif lab and (cur["city"] or lab.group(1).lower() in LABELS):
            key = LABELS.get(lab.group(1).lower())
            if not key and cur["_field"] in ("languages", "medical_group"):
                cur["fields"][cur["_field"]].append(t)
            else:
                key = key or lab.group(1).strip().lower().replace(" ", "_")
                cur["fields"].setdefault(key, []).append(lab.group(2))
                cur["_field"] = key
            if ph:
                cur["seen"].append(("phone", re.sub(r"\D", "", ph.group()), l.page))
            cur["_state"] = "tail"
        elif not cur["city"] and cur["_state"] in ("name", "id", "address"):
            cur["_addr"].append(t)
            cur["_state"] = "address"
        elif cur["_field"] == "accepting":
            if t.lower() in ("only", "patients", "patients only", "existing patients only"):
                cur["accepting"] += " " + t
            else:
                cur["fields"].setdefault("unplaced", []).append(t)
        elif cur["_field"]:
            if ph:
                cur["seen"].append(("phone", re.sub(r"\D", "", ph.group()), l.page))
            cur["fields"].setdefault(cur["_field"], []).append(t)
        elif layouts.SPECS.get(meta[l.page].layout, {}).get("text_after_phone") and cur["phone"] and not cur["fields"]:
            cur["specialty"] = (cur["specialty"] + " " + t).strip()
        else:
            cur["fields"].setdefault("unplaced", []).append(t)
        i += 1
    close()
    return rows, orphans
