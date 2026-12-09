"""Streamlit UI: FluidVoice dictation -> DSPy -> Nous DeepSeek."""

from __future__ import annotations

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


st.set_page_config(page_title="FluidVoice DSPy Chatbot", page_icon="🎙️")
st.title("FluidVoice + DSPy Chatbot")
st.caption("FluidVoice dictates locally · DSPy calls Nous DeepSeek")

with st.sidebar:
    st.subheader("Runtime")
    st.write(f"Mode: **{'mock' if MOCK_MODE else 'Nous API'}**")
    st.write(f"Model: `{NOUS_MODEL}`")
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
**Using FluidVoice**

1. Click the chat field.
2. Trigger your FluidVoice hotkey.
3. Speak your message.
4. Review the inserted text.
5. Press Enter to submit.

FluidVoice is external dictation software. The app receives normal text and
does not need a FluidVoice API.
"""
    )


@st.cache_resource
def chatbot() -> DspyChatbot:
    return DspyChatbot()


try:
    bot = chatbot()
except Exception as error:  # noqa: BLE001 - show configuration error in UI
    st.error(str(error))
    st.code("CHATBOT_MOCK=1 ./start.sh", language="bash")
    st.stop()

if "messages" not in st.session_state:
    st.session_state.messages = []

if not st.session_state.messages:
    st.info(
        "Click below and dictate with FluidVoice. Mock mode is enabled by "
        "default, so learning does not make Nous API calls."
    )

for item in st.session_state.messages:
    with st.chat_message(item["role"]):
        st.markdown(item["content"])

if prompt := st.chat_input("Click here, then dictate with FluidVoice"):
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
