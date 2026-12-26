"""The types that cross the boundary in adapters.py."""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any, Callable, Literal, Optional

Status = Literal["ok", "unknown_tool", "invalid_args", "tool_error", "denied"]
StopReason = Literal["passed", "max_rounds", "no_progress", "disputed", "malformed", "unreadable", "gave_up", "max_calls"]

# A model: lm(system, content) -> reply text. content is a list of {"type": "text", ...} and {"type": "image", ...} parts.
LMCallable = Callable[[str, list], str]


@dataclass
class ToolSpec:
    name: str
    description: str
    parameters: dict  # JSON Schema object
    fn: Callable[..., Any]
    read_only: bool = True


@dataclass
class ToolCall:
    name: str
    args: dict = field(default_factory=dict)


@dataclass
class ToolResult:
    status: Status
    content: str
    images: list = field(default_factory=list)


@dataclass
class ParsedResponse:
    text: str
    tool_call: Optional[ToolCall] = None
    error: Optional[str] = None


@dataclass
class Issue:
    """Something wrong on a page, from the judge or from a spec file."""
    id: str
    question: str  # the judge's question, or "spec"
    block: str
    printed: str
    shown: str
    why: str
    serious: bool
    check: str = "not checkable"  # false: code showed that the claim is wrong

    @property
    def open(self) -> bool:
        return self.serious and self.check not in ("false", "withdrawn")

    dict = asdict


@dataclass
class HarnessConfig:
    readings: int = 2          # whole-page readings: a first one and one correction
    agent_rounds: int = 2      # 0 turns the agent off
    max_turns: int = 8         # agent calls in one round
    max_calls: int = 30        # calls of any model for one page
    context_budget: int = 30_000  # tokens in one agent call, pictures included
    max_malformed: int = 3


@dataclass
class PageResult:
    page_id: str
    status: Literal["passed", "flagged"]
    reason: StopReason
    blocks: list
    open_issues: list
    waiver_candidates: list
    rounds: list
    calls: int
    transcript: list


@dataclass
class JoinResult:
    tables: list
    gaps: list
    problems: list
