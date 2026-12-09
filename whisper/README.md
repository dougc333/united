# Local Whisper + DSPy Chatbot

This is a separate integrated-microphone version of the chatbot. The original
FluidVoice demo remains unchanged in `/Users/dc/united/chatbot`.

## Pipeline

```text
browser microphone
  -> local faster-whisper transcription
  -> DSPy
  -> Nous DeepSeek
  -> response text
  -> local macOS speech output
```

The browser audio is written only to a temporary local WAV file for
transcription and is then deleted. The first use downloads the selected Whisper
model once. Later transcription runs locally.

## Install

```bash
cd /Users/dc/united/whisper
uv pip install \
  --python /Users/dc/united/.venv-united/bin/python \
  -r requirements.txt
```

## Run with Nous DeepSeek

```bash
cd /Users/dc/united/whisper
CHATBOT_MOCK=0 ./start.sh
```

Open <http://127.0.0.1:8508>.

## Run without paid LLM calls

```bash
CHATBOT_MOCK=1 ./start.sh
```

Whisper transcription remains local in either mode.
