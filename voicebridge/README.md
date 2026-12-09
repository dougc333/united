# Vocal Bridge Voice Chat

This is a separate Vocal Bridge WebRTC demo. It does not modify:

- `/Users/dc/united/chatbot` (FluidVoice demo)
- `/Users/dc/united/whisper` (local Whisper demo)

## Architecture

```text
Streamlit/Python backend
  -> mint short-lived token with server-side API key
  -> embedded official Vocal Bridge React SDK
  -> WebRTC microphone and agent audio
  -> live transcript in the browser

Vocal Bridge data channel
  -> query_agent
  -> local FastAPI endpoint on 127.0.0.1:8781
  -> DSPy
  -> Nous DeepSeek
  -> agent_response
  -> spoken by Vocal Bridge
```

The API key never reaches browser JavaScript. The app does not create or modify
agents. An agent-scoped API key needs no agent ID. An account-level API key also
requires an existing agent ID in the sidebar.

## Run

```bash
cd /Users/dc/united/voicebridge
./start.sh
```

Open <http://127.0.0.1:8509>.

`start.sh` first sources `~/.zshrc`. The app then loads `voicebridge/.env` and
uses `/Users/dc/assignment1-harness/.env` only as a final lesson-key fallback.
It starts both FastAPI on port 8781 and Streamlit on port 8509. Set
`CHATBOT_MOCK=1` before starting to test without calling Nous.

The Vocal Bridge agent must have AI Agent Integration enabled with no hosted
endpoint URL. That selects data-channel delegation; the embedded SDK forwards
each delegated query to the local FastAPI server.
