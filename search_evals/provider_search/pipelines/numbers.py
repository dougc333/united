"""Phone numbers and NPIs as people write them -> plain digits. By code only: a model never rewrites a number, so it can't change a digit.

'+1 (555) 555-0123 ext. 4', '555/555-0123' and '5 5 5 5 5 5 0 1 2 3' all become 5555550123. Nothing is guessed: a number with a digit too few or too many is left as it is."""
from __future__ import annotations

import re

SEP = r"[ \t()./\\\-\u2010-\u2015\u2212\u00a0+]"
CHUNK = re.compile(rf"(?<![\w]){SEP}*\d(?:{SEP}{{0,3}}\d)*(?!\w)")
EXTENSION = re.compile(r"(?<=\d)\)?[\s,;]*(?:x|ext\.?|extension|#)\s*\d{1,6}\b", re.I)
LABEL = re.compile(r"\bnpi\s*[#:]*\s*(?=\d)", re.I)


def ten(d: str) -> str | None:
    """10 digits, or 11 with the country code 1."""
    return d if len(d) == 10 else d[1:] if len(d) == 11 and d[0] == "1" else None


def find(text: str) -> tuple[list[str], list[str], str]:
    """-> (full numbers, last 7 digits of phone numbers, the text without them)."""
    full, seven, rest, at = [], [], [], 0
    text = LABEL.sub(" npi ", EXTENSION.sub(" ", text or ""))
    for m in CHUNK.finditer(text):
        groups = re.findall(r"\d+", m.group())
        used = [False] * len(groups)
        if n := ten("".join(groups)):
            full.append(n)
            used = [True] * len(groups)
        else:                                               # a ZIP code or house number next to it: groups in a row that make one number
            i = 0
            while i < len(groups):
                j = next((j for j in range(i + 1, len(groups) + 1) if ten("".join(groups[i:j])) and shaped(groups[i:j])), None)
                if j:
                    full.append(ten("".join(groups[i:j])))
                    used[i:j] = [True] * (j - i)
                i = j or i + 1
            if not any(used) and re.fullmatch(rf"{SEP}*(\d{{7}}|\d{{3}}[ .\-\u2010-\u2015]\d{{4}}){SEP}*", m.group()):
                seven.append("".join(groups))
                used = [True] * len(groups)
        rest.append(text[at:m.start()] + " " + " ".join(g for g, u in zip(groups, used) if not u) + " ")
        at = m.end()
    return list(dict.fromkeys(full)), list(dict.fromkeys(seven)), " ".join("".join([*rest, text[at:]]).split())


def shaped(groups: list[str]) -> bool:
    """Groups like 555 555 0123, 1 555 555 0123 or one block; not '94089 12345'."""
    sizes = [len(g) for g in groups]
    return sizes in ([10], [11], [3, 3, 4], [1, 3, 3, 4], [3, 7], [6, 4], [4, 3, 3], [1, 10], [3, 3, 2, 2])


def one(text: str) -> str:
    """The one full number in a tool's argument; its digits as they are if there isn't exactly one, so that nothing is found instead of something similar."""
    full, _, _ = find(str(text))
    return full[0] if len(full) == 1 else re.sub(r"\D", "", str(text))
