"""The agent's tools. The three provider tools only read. Results are plain lines, so that a person can read the log."""
from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from typing import Callable

import jsonschema

from provider_search import adapters
from provider_search.pipelines import plans, sources
from provider_search.data import plain
from provider_search.pipelines.filter import spoken


@dataclass
class Tool:
    name: str
    description: str
    parameters: dict
    run: Callable[..., str]


def schema(required: list[str], **fields) -> dict:
    return {"type": "object", "properties": fields, "required": required, "additionalProperties": False}


TEXT, NUMBER = {"type": "string"}, {"type": "integer", "minimum": 0}
PROVIDER = schema([], npi=TEXT, name=TEXT, phone=TEXT, address=TEXT, zip=TEXT)
ANSWER = schema(["status", "text"], status={"enum": ["found", "not_found", "unclear"]}, providers={"type": "array", "items": PROVIDER}, count=NUMBER,
                value={"type": "string", "description": "for a question about something other than a provider: the short answer"},
                sources={"type": "array", "items": schema(["path", "page"], path=TEXT, page=NUMBER)}, text=TEXT)


MORE = {"hospitals": ("hospital", " hospital: the provider is listed with this hospital; a wrong name returns the names that exist. The same name can be in several states, so give the state too.", TEXT),
        "hours": ("open_on", " open_on: offices that print opening hours on this weekday.", {"enum": list(sources.DAYS)}),
        "ages": ("sees_age", " sees_age: offices whose printed age range holds this age in years.", {"type": "integer", "minimum": 0, "maximum": 120})}


def phone(p: str) -> str:
    return f"({p[:3]}) {p[3:6]}-{p[6:]}" if len(p) == 10 else p


def line(npi: str, name: str, specialty: str, o: dict, source: dict | None = None, language: bool = True) -> str:
    place = f"{o['address']}, {o['city']}, {o['state']} {o['zip']}"
    parts = [f"NPI {npi or 'not printed'}", name, specialty, place, "phone " + (", ".join(phone(p) for p in o["phones"]) or "not printed"), f"accepting new patients: {o['accepting'] or 'not printed'}"]
    if "miles" in o:
        parts.append(f"{o['miles']} miles away")
    if language:
        own, others = spoken(o.get("languages"))
        parts.append("speaks: " + (", ".join(own) or "not printed") + (f"; only staff or interpreter: {', '.join(others)}" if others else ""))
    return " | ".join(parts + ([f"{source['path']} page {source['page']}", *([f"plan: {source['plans']}"] if source.get("plans") else [])] if source else []))


def provider_tools(con: sqlite3.Connection, version: str = "better", distance: bool = True, language: bool = True, joined: tuple = ()) -> list[Tool]:
    """version: 'better', or 'everyday' with the fixed list of everyday words. distance: the filter also knows miles between ZIP codes. language: entries show the languages, and the filter knows them.
    joined: printed columns from sources.py that the filter and get_provider know: hospitals, hours, ages."""
    if set(joined) - set(sources.PRINTED):
        raise ValueError(f"unknown sources: {set(joined) - set(sources.PRINTED)}")

    def search_providers(text: str, limit: int = 10) -> str:
        rows = []
        for i, _ in adapters.run_search(con, text, limit, version):
            r = con.execute("select * from records where id=?", (i,)).fetchone()
            s = con.execute("select path, page from sources join documents on id=document where record=? order by document, page limit 1", (i,)).fetchone()
            rows.append(line(r["npi"], r["name"], r["specialties"], {**dict(r), "phones": r["phones"].split()}, {**dict(s), "plans": plans.plans_of(con, i)}, language))
        return "\n".join([f"{len(rows)} best results, not a complete list:", *rows]) if rows else "No results."

    def filter_providers(limit: int = 50, **fields) -> str:
        if "specialty" in fields:
            if not con.execute("select 1 from specialties where specialty=? limit 1", (adapters.run_specialty_key(fields["specialty"]),)).fetchone():
                names = adapters.run_specialty_names(con, fields["specialty"])
                return f"No specialty is printed as {fields['specialty']!r}. Names that hold these words: {', '.join(n for n, _ in names) or 'none'}."
        hospital, day, age = fields.pop("hospital", None), fields.pop("open_on", None), fields.pop("sees_age", None)
        at: dict = {}
        if hospital is not None:
            names = sources.hospital_names(hospital)
            if len(names) != 1 or names[0] != plain(hospital):
                return f"No hospital is printed as {hospital!r}. Names that hold these words: {', '.join(names) or 'none'}. Use one of them, or say that you don't have it."
            at = sources.at_hospital(names[0])
        number = sources.DAYS.index(day) if day else None
        limits = day is not None or age is not None
        fits = (lambda i: (hospital is None or i in at) and (not limits or sources.fits(i, number, age))) if hospital is not None or limits else None
        got = adapters.run_filter(con, fields, limit, fits)
        head = f"{got['total']} providers in total, {got['shown']} shown" + ("." if got["total"] == got["shown"] else ". INCOMPLETE: raise the limit or add a field.")
        if got["at_least"] < got["total"]:
            head += f" NOT AN EXACT COUNT: {got['no_npi']} have no printed NPI, so one person with several offices may be counted more than once. By name there are {got['at_least']}."
        if fits:
            head += " Only entries that print this are counted. Many print nothing about it, so others may fit too: say so."
        if "near_zip" in fields:
            head += f" Miles are not from the directories but from {sources.label('distance')}: name this source in the answer."

        def proof(i: int) -> str:
            told = [f"hospital: {hospital} ({at[i][0]} page {at[i][1]})"] if at else []
            return "".join(f" | {x}" for x in told + ([detail(d) for d in sources.fits(i, number, age)] if limits else []))
        return "\n".join([head, *(line(p["npi"], p["name"], p["specialty"], o, None, language) + (proof(o["record"]) if fits else "") for p in got["providers"] for o in p["offices"])])

    def detail(d: dict) -> str:
        return f"{d['key']}: {d['value']} ({d['path']} page {d['page']})"

    def details(i: int) -> str:
        """Everything the joined columns print for one entry. Not printed is said, too."""
        if not joined:
            return ""
        found = sources.printed(i, joined)
        return "".join(f" | {detail(d)}" for d in found) + "".join(f" | {k}: not printed" for k in joined if k not in {d["key"] for d in found})

    def get_provider(npi: str) -> str:
        got = adapters.run_get_provider(con, npi)
        if got is None:
            return f"NPI {npi} is in no directory."
        shown = len(got["offices"])
        return "\n".join([f"{got['offices_total']} offices in total, {shown} shown:", *(line(npi, o["name"], "; ".join(o["specialties"]), o, o["source"], language) + (details(o["record"]) if joined else "") for o in got["offices"])])

    limit = lambda most: {"type": "integer", "minimum": 1, "maximum": most}  # noqa: E731
    return [
        Tool("search_providers", "Best matches for words such as a name, place, specialty or phone number. Corrects small misspellings. Never a complete list. Directories print specialties, not everyday words: "
             "search 'cardiology', not 'heart doctor'.", schema(["text"], text=TEXT, limit=limit(50)), search_providers),
        Tool("filter_providers", "Every provider that has exactly these fields, and how many there are. The specialty must be written as the directories print it; a wrong name returns the names that exist."
             + (" For 'near' a ZIP code give near_zip and miles: nearest first, straight line between the middles of the ZIP codes." if distance else "")
             + (" language: what the provider speaks, in English, such as 'Spanish'; who has no language printed is left out." if language else "")
             + "".join(MORE[k][1] for k in joined),
             {**schema([], specialty=TEXT, city=TEXT, state={"type": "string", "description": "two letters"}, zip=TEXT, name=TEXT, phone=TEXT, accepting={"enum": ["yes", "no"]}, limit=limit(500),
                         **({"near_zip": TEXT, "miles": {"type": "number", "exclusiveMinimum": 0, "maximum": 100}} if distance else {}), **({"language": TEXT} if language else {}), **{MORE[k][0]: MORE[k][2] for k in joined}), "minProperties": 1}, filter_providers),
        Tool("get_provider", "All offices of one provider, by NPI, each with a document and page that print it.", schema(["npi"], npi=TEXT), get_provider),
        Tool("answer", "Gives the final answer and ends the turn.", ANSWER, lambda **a: "")]


def cached(tool: Tool, seen: dict) -> Tool:
    """The provider tools give the same answer to the same call, so that a test which repeats a session needn't search again."""
    def run(**args) -> str:
        key = (tool.name, repr(sorted(args.items())))
        if key not in seen:
            seen[key] = tool.run(**args)
        return seen[key]
    return Tool(tool.name, tool.description, tool.parameters, run)


def run_tool(tools: list[Tool], name: str, args: dict) -> tuple[str, str]:
    """-> (status, text). A mistake becomes a message for the model, never an exception."""
    tool = next((t for t in tools if t.name == name), None)
    if tool is None:
        return "unknown_tool", f"There is no tool {name!r}. Tools: {', '.join(t.name for t in tools)}."
    try:
        jsonschema.validate(args, tool.parameters)
    except jsonschema.ValidationError as e:
        return "invalid_args", f"Wrong arguments: {e.message}"
    try:
        return "ok", tool.run(**args)
    except Exception as e:
        return "tool_error", f"The tool failed: {type(e).__name__}: {e}"
