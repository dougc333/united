# Provider search agent

Chat with the agent that searches the provider directories, and watch what it does. Start it from the `united` folder, then open http://127.0.0.1:8541

```bash
bin/py agent_ui/server.py
```

The page calls no real model and nothing costs money. In the chat, **fixed rules stand in for the model**, and the page says so. Evals also shows the saved answers of a run with Claude Opus.

## The three views

- **Chat:** left, each tool call with its inputs, results and time, what the agent remembers, and when the conversation was shortened. Right, the chat. Every provider links to the PDF page that prints it, with the provider marked.
- **Evals:** scores by question type, the failed practice questions, and the test of what survives when a conversation is shortened. "Open in chat" runs a failed question again with the same rules.
- **Hill climbing:** marked as not confirmed, the practice score of each search version, what changed, expected and real gain, what broke, kept or dropped. Below: runs that change one setting, runs of the whole agent, and agents that cheat on purpose. "Measure" runs the free search eval again and changes no record.

## What to know

- **The agent is not here.** Its loop, tools, shortening and scores are in `../search_evals` and are only read (see `FRONT_END.md` there).
- **Two stand-ins:** `standin.py` here understands typed questions of a few kinds, follow-ups ("her phone number") and limits ("only look in Texas"). The evals use `Rules` from `search_evals`, which fits the wording of the practice questions.
- **A real model** is one entry in `MODELS` in `server.py`. Opus is listed there, switched off. The ways to shorten that write a summary need a model too; add them to `FREE` then.
- **The large check** (7,800 questions, its results and later rounds) is switched off. `SHOW_LARGE = True` in `server.py` and a restart bring it back. Their single results are copied once into `data/large-questions.json`, and only if they add up to the published scores.
- **Page links:** the agent has to name at least one page itself. For the other providers in a list, the server looks up a page in the index.
- **Counts:** where entries have no printed NPI, one person can be counted once for each office. The search tool says so, and the page then shows the number of names next to the number of entries.
- **Failed in** comes from the saved results: "search" means that a right provider never appeared in a tool result, "agent" that it did, "directory data" that the answer depends on data still being fixed.
- **Question sets:** the files are named one by one in `SETS`, and runs from the ledger count only if they use the sets in `PRACTICE`, in `server.py`, so that a file of test questions is never shown by accident.
- **Test questions** never reach the page, only their total once it is measured.
- **New directory data:** until the index is built again, answers come from the last index and a bar says so.

## Change the page

Edit `ui/src`, then run:

```bash
npm --prefix agent_ui/ui run build
```

The layout (agent on one side, chat on the other) follows the idea of OpenAI's customer service agents demo. No code was copied from it.
