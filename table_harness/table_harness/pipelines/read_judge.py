"""Reading, checking and judging one page. Code decides what is asked next; the prompts are in config.json."""
import json
import re

from table_harness.blocks import QUESTIONS, by_code, finish, look_up, numbers, parse, plain
from table_harness.pictures import say
from table_harness.pipelines import check_spec
from table_harness.types import Issue


class Unusable(RuntimeError):
    """Three replies in a row that can't be used. Never counts as a pass."""


def usable(lm, system, content, good):
    for _ in range(3):
        v = parse(lm(system, content))
        try:
            if v and good(v):
                return v
        except (KeyError, TypeError, AttributeError):
            pass
    raise Unusable("three replies that can't be used")


def run_read(page, lm, prompts, blocks, issues=()):
    """The whole page, read anew. issues: what was wrong with the blocks so far; without any, the blocks are only a draft."""
    ask = f"Words stored in the PDF:\n{page.stored}\n\n"
    if issues:
        notes = [f"- {i.why} Printed: {i.printed!r}. Shown: {i.shown!r}" for i in issues]
        code = by_code(blocks, page.seen)
        odd = numbers(code["extra"]) + numbers(code["missing"])
        notes += [f"- numbers that differ from the stored words: {', '.join(odd[:40])}"] if odd else []
        ask += ("Your earlier blocks:\n" + json.dumps([{k: v for k, v in b.items() if k in ("type", "text", "rows", "level", "marker") and v} for b in blocks], ensure_ascii=False)
                + "\n\nA reviewer and a check by code remarked the following. They can be mistaken: look at the pictures for each one, and change only what the pictures show to be wrong. Return the whole page again.\n" + "\n".join(notes))
    else:
        ask += "First draft:\n" + plain(blocks)
    return finish(usable(lm, prompts["reader"]["system"], page.whole() + [say(ask)], lambda v: isinstance(v["blocks"], list) and finish(v["blocks"]))["blocks"])


def run_judge(page, lm, prompts, blocks):
    """A fresh look at the page: the judge sees neither notes nor earlier verdicts. Claims that code can refute are marked."""
    v = usable(lm, prompts["judge"]["system"], page.whole() + [say("The HTML:\n" + plain(blocks))], lambda v: set(v["answers"]) >= set(QUESTIONS) and isinstance(v["issues"], list))
    out = []
    for i in v["issues"]:
        if not isinstance(i, dict) or i.get("question") not in QUESTIONS:
            continue
        t = {k: re.sub(r"</?[a-z][^<>]*>", " ", str(i.get(k) or "")).strip() for k in ("printed", "shown", "why", "block")}
        serious = i.get("serious") is True or i["question"] in prompts["judge"]["always_serious"]
        out.append(Issue(f"j{len(out) + 1}", i["question"], t["block"], t["printed"], t["shown"], t["why"], serious, look_up({**t, "question": i["question"]}, blocks, page.stored)))
    return out


def run_check_spec(blocks, specs, page_no=1, document=""):
    """The spec files on one page. A finding never changes a table. Never raises: a table that breaks the check itself is no finding."""
    tables = [(page_no, b["id"], b["rows"]) for b in blocks if b.get("rows")]
    try:
        found, _ = check_spec.check_document(tables, specs, document)
    except Exception as e:  # noqa: BLE001
        return [Issue("s0", "spec", "", "", "", f"the spec check itself failed: {type(e).__name__}: {e}", False)]
    return [Issue(f"s{n}", "spec", f["block"], "", f["found"], f"{f['spec']}, {f['rule']}: row {f['row'] + 1}, column {f['col'] + 1}", f["level"] == "error") for n, f in enumerate(found, 1)]
