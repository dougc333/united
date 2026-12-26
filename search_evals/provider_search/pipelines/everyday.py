"""A small fixed list from everyday words to the specialty names the directories print. One version to compare with the model translating them.

Written by hand, from medical usage and the specialty names in the index. The practice questions with everyday words come from the same author,
so their score says little about words that people really use."""
from __future__ import annotations

import re

WORDS = {
    "cardiology|cardiovascular disease": "cardiologist|cardiologists|heart",
    "pediatrics": "pediatrician|pediatricians|children's|childrens|kids|kid's|baby",
    "dermatology": "dermatologist|dermatologists|skin",
    "ophthalmology|optometry|optometrist": "eye",
    "ophthalmology": "ophthalmologist|ophthalmologists|eye surgeon",
    "optometry|optometrist": "optometrists",
    "podiatry|podiatrist": "podiatrists|foot|feet",
    "nephrology": "nephrologist|nephrologists|kidney",
    "medical oncology|hematology oncology|oncology": "oncologist|oncologists|cancer",
    "otolaryngology": "otolaryngologist|ent|ear nose and throat|ear, nose and throat|ear, nose, and throat",
    "pulmonary medicine|pulmonary disease|pulmonology": "pulmonologist|pulmonologists|lung",
    "neurology": "neurologist|neurologists|brain|nerve|brain and nerve",
    "orthopedic surgery|orthopaedic surgery": "orthopedist|orthopedic surgeon|orthopedic|bone|bone surgeon|bone and joint",
    "gastroenterology": "gastroenterologist|gastroenterologists|stomach|digestive|gi",
    "psychiatry": "psychiatrist|psychiatrists",
    "psychology|clinical psychology": "psychologist|psychologists",
    "obstetrics gynecology|obstetrics and gynecology|gynecology": "gynecologist|gynecologists|obgyn|ob/gyn|ob-gyn|women's|pregnancy",
    "urology": "urologist|urologists|bladder|prostate",
    "endocrinology|endocrinology diabetes and metabolism": "endocrinologist|endocrinologists|diabetes|thyroid|hormone",
    "rheumatology": "rheumatologist|rheumatologists|arthritis",
    "allergy and immunology|allergy immunology": "allergist|allergists|allergy",
    "infectious disease|infectious disease medicine": "infection",
    "dentistry|general dentistry|dental": "dentist|dentists|teeth|tooth",
    "chiropractor|chiropractic medicine": "back|chiropractors",
    "physical therapy": "physical therapist|physical therapists|physiotherapist",
    "audiology": "audiologist|audiologists|hearing",
    "family practice|general practice|internal medicine": "family|general practitioner|primary care",
}
PERSON = r"(?: (?:doctors?|dr|specialists?|physicians?|surgeons?))"
# Words that name a person ("dermatologist") work alone; body parts and illnesses ("heart") only with doctor or specialist after them.
ALONE = re.compile(r"(ists?|icians?|therapists?|practitioner|ent|ob.?gyn|surgeon|chiropractors)$")
RULES = sorted(((phrase, names.split("|")) for names, phrases in WORDS.items() for phrase in phrases.split("|")), key=lambda r: -len(r[0]))
PATTERNS = [(re.compile(rf"\b{re.escape(p)}{PERSON}{'?' if ALONE.search(p) else ''}\b", re.I), names) for p, names in RULES]


def translate(text: str) -> tuple[str, list[str]]:
    """-> (text without the first everyday word it knows, the specialty names for that word). Longest phrase first."""
    for pattern, names in PATTERNS:
        if m := pattern.search(text):
            return f"{text[:m.start()]} {text[m.end():]}", names
    return text, []
