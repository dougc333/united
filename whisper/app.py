"""Streamlit UI: browser microphone -> local Whisper -> DSPy -> speech."""

from __future__ import annotations

import hashlib
import os
from pathlib import Path

import streamlit as st
from dotenv import load_dotenv


ROOT = Path(__file__).resolve().parent
load_dotenv(ROOT / ".env")

from chatbot import (  # noqa: E402
    MOCK_MODE,
    NOUS_MODEL,
    PERSONAS,
    PERSONA_VOICES,
    DspyChatbot,
    local_speech,
    render_conversation,
)
from transcriber import LocalWhisper  # noqa: E402


st.set_page_config(page_title="Whisper DSPy Chatbot", page_icon="🎙️")
st.title("Local Whisper + DSPy Chatbot")
st.caption("Browser microphone · local transcription · DSPy calls Nous DeepSeek")

with st.sidebar:
    st.subheader("Runtime")
    st.write(f"Mode: **{'mock' if MOCK_MODE else 'Nous API'}**")
    st.write(f"Model: `{NOUS_MODEL}`")
    whisper_options = ["tiny", "base", "small"]
    configured_whisper = os.getenv("WHISPER_MODEL", "base")
    whisper_model = st.selectbox(
        "Local Whisper model",
        options=whisper_options,
        index=(
            whisper_options.index(configured_whisper)
            if configured_whisper in whisper_options
            else 1
        ),
        help="Base is the default balance. First use downloads the model once.",
    )
    st.subheader("Response persona")
    persona = st.selectbox(
        "Choose the output style",
        options=list(PERSONAS),
        index=0,
        help="The selected persona is passed into the DSPy signature.",
    )
    st.caption(PERSONAS[persona])
    if persona in PERSONA_VOICES:
        st.caption(f"Speech voice: {PERSONA_VOICES[persona]}")
    else:
        st.caption("Speech voice: macOS default")
    st.divider()
    speak_replies = st.toggle(
        "Read replies aloud locally",
        value=True,
        help="Uses the macOS say command. It does not call a speech API.",
    )
    if speak_replies:
        st.success("Voice output: ON · new replies will be spoken")
    else:
        st.warning("Voice output: OFF · replies are text only")
    st.divider()
    st.markdown(
        """
**Using local Whisper**

1. Click the microphone below.
2. Speak your message.
3. Stop the recording.
4. Whisper transcribes locally.
5. The transcript is submitted automatically.

No FluidVoice window, copy/paste, or input focus is required. Typed chat remains
available as a fallback.
"""
    )


@st.cache_resource
def chatbot() -> DspyChatbot:
    return DspyChatbot()


@st.cache_resource(show_spinner="Loading local Whisper model…")
def transcriber(model_size: str) -> LocalWhisper:
    return LocalWhisper(model_size)


try:
    bot = chatbot()
except Exception as error:  # noqa: BLE001 - show configuration error in UI
    st.error(str(error))
    st.code("CHATBOT_MOCK=1 ./start.sh", language="bash")
    st.stop()

if "messages" not in st.session_state:
    st.session_state.messages = []
if "last_audio_digest" not in st.session_state:
    st.session_state.last_audio_digest = None

if not st.session_state.messages:
    st.info(
        "Record below. Local Whisper transcribes the audio, then DSPy sends the "
        "text to the configured Nous model."
    )

for item in st.session_state.messages:
    with st.chat_message(item["role"]):
        st.markdown(item["content"])

prompt = None
recording = st.audio_input("Speak your message", sample_rate=16_000)
if recording is not None:
    audio_bytes = recording.getvalue()
    digest = hashlib.sha256(audio_bytes).hexdigest()
    if digest != st.session_state.last_audio_digest:
        try:
            with st.spinner("Transcribing locally…"):
                transcript = transcriber(whisper_model).transcribe(audio_bytes)
        except Exception as error:  # noqa: BLE001 - local decoder/model boundary
            st.error(f"Local transcription failed: {error}")
        else:
            st.session_state.last_audio_digest = digest
            if transcript.text:
                prompt = transcript.text
                st.success(
                    f"Transcript ({transcript.language}, "
                    f"{transcript.probability:.0%}): {transcript.text}"
                )
            else:
                st.warning("No speech was detected. Please record again.")

typed_prompt = st.chat_input("Or type a message")
if typed_prompt:
    prompt = typed_prompt

if prompt:
    conversation = render_conversation(st.session_state.messages)
    st.session_state.messages.append({"role": "user", "content": prompt})
    with st.chat_message("user"):
        st.markdown(prompt)

    with st.chat_message("assistant"):
        with st.spinner("Thinking…"):
            try:
                answer = bot.reply(prompt, conversation, persona)
            except Exception as error:  # noqa: BLE001 - provider boundary
                answer = f"Request failed: {error}"
            st.markdown(answer)
            if speak_replies:
                audio = local_speech(answer, PERSONA_VOICES.get(persona))
                if audio:
                    st.audio(audio, format="audio/wav", autoplay=True)
                else:
                    st.warning("Local speech output is unavailable on this system.")
    st.session_state.messages.append({"role": "assistant", "content": answer})

if st.button("Clear conversation"):
    st.session_state.messages = []
    st.rerun()
