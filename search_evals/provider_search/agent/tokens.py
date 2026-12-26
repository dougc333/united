"""Token counts as in assignment1-harness (cs329z_hw1/tokens.py): 4 characters are one token, 4 tokens more for each message."""
import math


def count_tokens(text: str) -> int:
    return math.ceil(len(text) / 4)


def count_message_tokens(messages: list[dict]) -> int:
    return sum(count_tokens(m["content"]) + 4 for m in messages)
