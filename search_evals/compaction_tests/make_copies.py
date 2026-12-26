"""Write two changed copies of assignment1-harness's compaction.py. The original is only read, never changed.

    copies/no_cuts.py   the two cuts before the summary are gone, nothing else
    copies/split.py     no cuts, long text summarized in pieces, tool results summarized too, larger summary, failure is announced
"""
from pathlib import Path

HERE = Path(__file__).resolve().parent
SOURCE = Path.home() / "assignment1-harness/cs329z_hw1/agent/compaction.py"

MESSAGE_CUT = '''        if len(text) > 1200:
            text = text[:1200] + " ...[truncated]"
'''
MIDDLE_CUT = '''    if len(transcript_blob) > 24_000:
        transcript_blob = transcript_blob[:12_000] + "\\n...[middle omitted]...\\n" + transcript_blob[-12_000:]
'''
ONE_CALL = '''    try:
        summary = aux_lm([
            {"role": "system", "content": SUMMARY_SYSTEM_PROMPT},
            {"role": "user", "content": transcript_blob},
        ])
    except OutputTruncated as exc:
        summary = exc.text
    except Exception:
        summary = ""

    summary = (summary or "").strip() or "Earlier turns summarized."
'''
PIECES = '''    # One call per piece. Pieces end at a line break where there is one, so that a fact on one line stays whole.
    pieces, rest = [], transcript_blob
    while rest:
        end = len(rest) if len(rest) <= 24_000 else (rest.rfind("\\n", 1, 24_000) + 1 or 24_000)
        pieces.append(rest[:end])
        rest = rest[end:]
    parts = []
    for number, piece in enumerate(pieces, start=1):
        try:
            part = (aux_lm([
                {"role": "system", "content": SUMMARY_SYSTEM_PROMPT},
                {"role": "user", "content": piece},
            ]) or "").strip()
        except Exception:
            part = ""
        parts.append(part or f"[SUMMARY FAILED for part {number} of {len(pieces)}: what was said there is missing. Say so, don't guess.]")
    summary = "\\n".join(parts)
'''
TIER_1 = "    for i in range(1, protect_from):\n"
SMALL_CAP = "summary_cap = min(350, max(100, context_budget // 8))"
LARGE_CAP = "summary_cap = max(100, context_budget // 4)"


def change(text: str, *pairs: tuple[str, str]) -> str:
    for old, new in pairs:
        assert text.count(old) == 1, f"compaction.py has changed, not found exactly once: {old!r}"
        text = text.replace(old, new)
    return text


if __name__ == "__main__":
    source = SOURCE.read_text()
    (HERE / "copies").mkdir(exist_ok=True)
    cuts = ((MESSAGE_CUT, ""), (MIDDLE_CUT, ""))
    (HERE / "copies/no_cuts.py").write_text(change(source, *cuts))
    (HERE / "copies/split.py").write_text(change(
        source, *cuts, (ONE_CALL, PIECES), (SMALL_CAP, LARGE_CAP),
        (TIER_1, "    for i in ():  # tool results are no longer emptied before the summary\n")))
