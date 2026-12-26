"""Version C. Copied from compaction_tests/copies/split.py (assignment1-harness without the cuts); only the imports differ."""
from __future__ import annotations

from provider_search.agent.lm import OutputTruncated
from provider_search.agent.tokens import count_message_tokens, count_tokens
from provider_search.agent.lm import LMCallable

SUMMARY_PREFIX = "[Conversation summary of earlier turns]"

SUMMARY_SYSTEM_PROMPT = """Summarize the earlier conversation turns below into a concise memory block (under 250 words).
CRITICAL: You MUST preserve verbatim any user constraints, rules, preferences, budgets, dollar amounts, cities/locations, dates, IDs, names, and key decisions — including any already listed in an earlier summary.
Omit verbose raw tool outputs and routine filler."""


def clip_tool_result(content: str, context_budget: int) -> str:
    """Clip a single huge tool result so it cannot blow the entire context_budget."""
    max_tokens = max(200, context_budget // 3)
    if count_tokens(content) <= max_tokens:
        return content
    max_chars = max_tokens * 4
    half = max(60, (max_chars - 60) // 2)
    omitted = len(content) - 2 * half
    return f"{content[:half]}\n... [{omitted} chars truncated to fit context_budget] ...\n{content[-half:]}"


def _summarize_with_aux(older: list[dict], aux_lm: LMCallable, max_tokens: int) -> str:
    lines = []
    for m in older:
        role = m.get("role", "user")
        text = (m.get("content") or "").strip()
        lines.append(f"{role.upper()}: {text}")
    transcript_blob = "\n".join(lines)
    # Keep the aux_lm prompt itself reasonably bounded

    # One call per piece. Pieces end at a line break where there is one, so that a fact on one line stays whole.
    pieces, rest = [], transcript_blob
    while rest:
        end = len(rest) if len(rest) <= 24_000 else (rest.rfind("\n", 1, 24_000) + 1 or 24_000)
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
    summary = "\n".join(parts)
    # Cap summary size (important when canned_aux returns a fixed string)
    max_chars = max(120, max_tokens * 4)
    if len(summary) > max_chars:
        summary = summary[:max_chars].rstrip() + "..."
    return summary


def compact_messages(
    messages: list[dict],
    context_budget: int,
    aux_lm: LMCallable,
    current_user_msg: str,
) -> list[dict]:
    """Return a list of messages with count_message_tokens(result) <= context_budget.
    Always keeps messages[0] (system prompt) and the current user message.
    Does not mutate older transcripts."""
    if count_message_tokens(messages) <= context_budget:
        return messages

    # Work on shallow copies of dicts so we don't corrupt anything recorded earlier
    msgs = [dict(m) for m in messages]
    system_msg = msgs[0]

    # Locate the current user message (search from the end)
    cur_idx = len(msgs) - 1
    for i in range(len(msgs) - 1, 0, -1):
        if msgs[i].get("role") == "user" and msgs[i].get("content") == current_user_msg:
            cur_idx = i
            break

    # Tier 1: Cheap pass — shrink older tool outputs (strictly before the last 2 messages, never cur_idx)
    protect_from = max(cur_idx, len(msgs) - 2)
    for i in ():  # tool results are no longer emptied before the summary
        if i == cur_idx:
            continue
        content = msgs[i].get("content", "")
        if msgs[i].get("role") == "user" and content.startswith("Tool ") and len(content) > 120:
            first_line = content.splitlines()[0][:80]
            msgs[i]["content"] = f"{first_line} ... [earlier tool output compacted]"

    if count_message_tokens(msgs) <= context_budget:
        return msgs

    # Tier 2: Summarize everything before the current user message using aux_lm
    if cur_idx > 1:
        older = msgs[1:cur_idx]
        recent = msgs[cur_idx:]
        summary_cap = max(100, context_budget // 4)
        summary = _summarize_with_aux(older, aux_lm, max_tokens=summary_cap)
        summary_msg = {"role": "user", "content": f"{SUMMARY_PREFIX}\n{summary}"}
        msgs = [system_msg, summary_msg] + recent

    if count_message_tokens(msgs) <= context_budget:
        return msgs

    # Tier 3: Hard safety fallback — keep system, summary (if any), current user message, and latest turns
    has_summary = len(msgs) > 1 and msgs[1].get("content", "").startswith(SUMMARY_PREFIX)
    head = [system_msg, msgs[1]] if has_summary else [system_msg]
    cur_user_entry = {"role": "user", "content": current_user_msg}

    # Find messages strictly after the current user message
    after_cur_idx = next(
        (i for i in range(len(msgs) - 1, 0, -1) if msgs[i].get("role") == "user" and msgs[i].get("content") == current_user_msg),
        len(msgs) - 1,
    )
    tail = msgs[after_cur_idx + 1 :]

    # Keep as many trailing messages as fit alongside head + current user message
    kept_tail: list[dict] = []
    for m in reversed(tail):
        candidate = head + [cur_user_entry] + [m] + kept_tail
        if count_message_tokens(candidate) <= context_budget:
            kept_tail.insert(0, m)
        else:
            break

    result = head + [cur_user_entry] + kept_tail

    # If even head + current user message is over budget (e.g., summary too big), drop summary
    if count_message_tokens(result) > context_budget and has_summary:
        result = [system_msg, cur_user_entry] + kept_tail
        while count_message_tokens(result) > context_budget and kept_tail:
            kept_tail.pop(0)
            result = [system_msg, cur_user_entry] + kept_tail

    return result
