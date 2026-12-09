# FluidVoice + DSPy Chatbot

A separate Streamlit chatbot using:

- **FluidVoice** for local macOS speech-to-text dictation;
- **DSPy** for the chatbot program;
- **Nous Research**'s OpenAI-compatible endpoint;
- **DeepSeek** as the configured model; and
- optional local speech output through the macOS "say" command.

There is no Vocal Bridge dependency and no change to the dental chatbot.

## How FluidVoice connects

FluidVoice does not connect to DSPy over an API. It is a local dictation app:

```text
microphone
   -> FluidVoice local speech model
   -> text inserted at the active cursor
   -> Streamlit st.chat_input
   -> DSPy ChatSignature
   -> Nous DeepSeek
   -> text answer
```

Click the Streamlit chat field, activate the FluidVoice hotkey, speak, review
the inserted text, and press Enter. This loose coupling is useful: DSPy needs no
FluidVoice-specific library, credentials, callback, or audio handling.

## Install

```bash
cd /Users/dc/united/chatbot
uv pip install \
  --python /Users/dc/united/.venv-united/bin/python \
  -r requirements.txt
cp .env.example .env
```

The startup script sources "~/.zshrc", where "NOUS_API_KEY" is already set.
It never copies or prints that secret.

## Run without charged model calls

Keep the default:

```text
CHATBOT_MOCK=1
```

Then start:

```bash
./start.sh
```

Open <http://127.0.0.1:8507>. Mock mode exercises the UI and conversation
state without sending requests to Nous.

## Enable Nous DeepSeek

Change ".env":

```text
CHATBOT_MOCK=0
NOUS_MODEL=deepseek/deepseek-v4-pro
```

Restart "./start.sh". Each new uncached submitted message can create a paid
Nous inference request. DSPy caching is enabled, but do not assume every
request will be a cache hit.

## Optional spoken answers

Enable **Read replies aloud locally** in the sidebar. On macOS the app calls
the built-in "say" command, reads the generated AIFF audio into Streamlit,
and deletes the temporary file. No speech API is called.

## Test without network calls

```bash
CHATBOT_MOCK=1 \
  /Users/dc/united/.venv-united/bin/python -m unittest -v test_chatbot.py
```
