# What the front end can use

Import from this folder, don't edit it. Everything is free: no real model is called without a yes from the owner of the project.

## Ask the agent and show its steps

```python
import sys; from pathlib import Path; sys.path.insert(0, str(Path.home() / "united/search_evals"))      # run with ~/united/bin/py
from provider_search.data import index_path, read_only
from provider_search.agent.rules import Rules
from provider_search.agent.session import Config, Session
from provider_search.stream import stream

session = Session(Rules(), read_only(index_path(), any_thread=True), Config(version="C", search="everyday"))
for event in stream(session, "How many cardiology providers are there in Boise, ID?"):
    ...
```

- Keep `session` for follow-up questions. One question at a time for each session.
- `Rules` is a stand-in with fixed rules. Label it "fixed rules, no model". It only understands questions worded like the practice questions.
- `Config(version=...)`: compaction version A to F. `search`: `better` or `everyday`. `context_budget`: tokens, 12,000 by default.
- `index_path()` changes when the provider data changes. If the file doesn't exist, the index must be built with `build.py`.

## Log format

One JSON object for each step, the same live (`stream`) and stored (`session.transcript`, `log` in `answers.json`). All have `n`, `time` (seconds since 1970), `type`, `content`.

| type | More fields |
|---|---|
| `user` | |
| `assistant` | `raw` (whole reply), `call` ({name, args} or null), `tokens` (used so far for this question), `context_tokens` |
| `tool` | `name`, `status` (ok, unknown_tool, invalid_args, tool_error), `full_length` (characters before cutting) |
| `error` | |
| `compaction` | `content` is what the model sees from now on |
| `answer` | `answer`: `status` (found, not_found, unclear), `providers`, `count`, `value`, `sources` ([{path, page}]), `text` |
| `end` (live only) | no `n`, `time`, `content`; has `status` (done, max_turns, token_budget, malformed), `text`, `answer`, `tokens`, `calls` |
| `failed` (live only) | `content` says why |

## Result files, in `results/`

**`versions.json`**, for the hill climbing view: `metric`, `test_total` (null: not opened), `versions`. Each version has `id`, `date`, `name`, `change`, `expected_gain`, `scores` ({type: {n, first_10}}), `broke` and `gained` (question ids, compared with the last kept version), `decision` (kept, dropped, open), `why`, `data`, `questions` ({id: score}). Null means it wasn't recorded.

**`answers.json`**: the whole agent with fixed rules on the 320 practice questions. `by_type`, and `rows` with `question`, `answer`, `outcome` (right, no_page, incomplete, honest_miss, wrong, invented), `why`, `expected` and `got` (short texts), `layer` (null if right; `search`: a right provider was never shown to the agent; `agent`: it was; mistakes in the data can't be told by code), `tokens`, `tool_calls`, `log`.

**`answers-hard.json`, `answers-everyday.json`**: the same form for the 134 harder practice questions and for the 15 everyday questions. More fields: `before` (earlier messages of the conversation), `tricky`; `layer` can be `data` where the answer depends on data still being fixed. Show the everyday questions with a score of its own. Tool results now end with `plan: ...`, the plans of all directories that print this entry, separated by `;`.

**`compaction-12000.json`, `compaction-4000.json`**: `results`, one entry for each `version`, `summarizer` and `stop` (1, 2, 3: after about 1, 3 and 6 compactions of version C; 4: end of the session). `kept`, `changed`, `lost` out of `facts`; `kept_by_kind` ({kind: [kept, all]}); `answers` by habit, with `right`, `hallucination` and `hallucination when lost` (shares). Stand-in models, so label them.

**`questions/questions.json`**: practice questions only. The test questions are private in `held_out/`: never read or show them.

## Update them

```bash
~/united/bin/py ~/united/search_evals/hillclimb.py answers
```

```bash
~/united/bin/py ~/united/search_evals/hillclimb.py search better
```

The second prints the scores and what broke. `versions.json` is made from the ledger by `loop.py`; never edit it.

## New since the ledger

- `versions.json`: `decision` can also be `baseline`, `measured` (never meant to be kept) and `failed`. More fields: `parent`, `difference`, `interval`, `why`, `corrections`, `imported`.
- `results/ledger.jsonl`: every run, one JSON object a line. Lines with `track: "agent"` are runs of the whole agent, with `total`, `types`, `guardrails`, `guardrails_broken`, `questions`.
- `results/agent/<name>.jsonl`: every answer of such a run, the same form as in `answers-hard.json`. `opus-first-regraded-4.jsonl` is the first Opus run, `opus-second-regraded-2.jsonl` the second.
- `results/gamed.json`: what the guardrails did with agents that cheat.
- Never read `held_out/`.
- Tool results have two more parts in a line: `... miles away` and `speaks: ...`.
