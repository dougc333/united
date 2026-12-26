"""The footnotes of a directory page: what each code or number means, and the general notes. Free code, no model.

    read_legend("{1} Closed to new enrollment. {3} Board Certified. Unless noted, all providers ...")
    -> ({"1": "Closed to new enrollment", "3": "Board Certified"}, ["Unless noted, all providers ..."])

The text comes from the `feet` table of a run in providers/out: {3} is a small raised number. A code that isn't in the legend of
its own page or of the facing page gets no meaning. It is marked, never guessed."""
import re

CODES = "HTW|MMH|CPW|clock|PT|EB|IB|PL|RE|TH|W|B|P|R|E|T|G|S"
KEY = re.compile(rf"\{{(\d{{1,2}})\}}\s*|(?<![\w/({{])({CODES}|\d{{1,2}})\s*=\s*|(?<![\w/])(PL)(?= Portable)|(?:^|(?<=, ))(\d)\s*[-–]\s*(?=[A-Z])")
# where the legend ends and the general notes begin
GENERAL = re.compile(r"Unless noted|All providers |A menos que|Todos los proveedores|If required, call|For more information|For online search|This lab is a member|Call your doctor|HMO - |HMO -$|"
                     r"Llame a su|Los horarios|Please ")
RULES = {"accepts_new_patients_unless_noted": re.compile(r"Unless noted, all providers[^.]*?accept(?:ing)? new patients", re.I),
         "regular_office_hours_unless_noted": re.compile(r"Unless noted, all providers have regular office hours", re.I),
         "proficient_in_english_unless_noted": re.compile(r"(?:All providers are|and are|all providers are) proficient in English", re.I)}


def read_legend(text: str) -> tuple[dict, list]:
    text = re.sub(r"\s+", " ", text).strip()
    found, notes = {}, []
    keys = list(KEY.finditer(text))
    if keys and keys[0].start() > 3:
        notes.append(text[:keys[0].start()].strip())
    elif not keys and text:
        notes.append(text)
    for m, after in zip(keys, keys[1:] + [None]):
        what = text[m.end():after.start() if after else len(text)]
        g = GENERAL.search(what)
        if g:
            notes.append(what[g.start():].strip())
            what = what[:g.start()]
        code, what = next(x for x in m.groups() if x), what.strip(" .,;/")
        if not what:
            continue
        if code not in found:
            found[code] = what
        elif what not in found[code]:                    # the same legend again in a second language
            found[code] += " / " + what
    return found, [n for n in notes if len(n) > 3]


def rules(notes: list) -> list:
    t = " ".join(notes)
    return [k for k, r in RULES.items() if r.search(t)]


def split_codes(codes: str, notes: str) -> list:
    return [c for c in re.split(r"[,\s]+", f"{codes},{notes}") if c]


def new_patients(accepting: str, meanings: list) -> tuple[str, list]:
    """("yes" | "no" | "not stated", patient limits as printed). Only the provider's own words count, never the general note of the page."""
    says, limits = "not stated", []
    for part in [p.strip() for p in accepting.split(";") if p.strip()] + [m.split(" / ")[0] for m in meanings]:
        low = part.lower()
        if re.search(r"does not accept new|not accepting new|closed to new", low):
            says = "no"
        elif re.search(r"existing patients", low):
            says = "no"
            limits.append(part)
        elif low.startswith("accepting new patients"):
            says = "yes" if says != "no" else says
        elif low.startswith(("does not accept", "accepting", "accepts only")):
            limits.append(part)
    return says, list(dict.fromkeys(limits))
