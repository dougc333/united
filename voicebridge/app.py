"""Streamlit host for the Vocal Bridge WebRTC widget."""

from __future__ import annotations

import os
from pathlib import Path

import streamlit as st
import streamlit.components.v1 as components
from dotenv import load_dotenv


ROOT = Path(__file__).resolve().parent
LOCAL_ENV = ROOT / ".env"
load_dotenv(LOCAL_ENV)
# Reuse the lesson API key if the standalone demo has no local key.
using_local_key = bool(os.getenv("VOCAL_BRIDGE_API_KEY"))
if not using_local_key:
    load_dotenv("/Users/dc/assignment1-harness/.env")

from voicebridge import mint_token  # noqa: E402
from widget import render_widget  # noqa: E402


st.set_page_config(page_title="Vocal Bridge Voice Chat", page_icon="🌉")
st.title("Vocal Bridge Voice Chat")
st.caption("Official WebRTC SDK · streaming microphone · live agent audio")

with st.sidebar:
    st.subheader("Connection")
    key_available = bool(os.getenv("VOCAL_BRIDGE_API_KEY"))
    if key_available:
        st.success("API key loaded server-side")
        st.caption(
            "Key source: voicebridge/.env"
            if using_local_key
            else "Key source: lesson fallback (not agent-scoped)"
        )
    else:
        st.error("VOCAL_BRIDGE_API_KEY is missing")
    agent_id = st.text_input(
        "Agent ID (optional)",
        value=os.getenv("VOCAL_BRIDGE_AGENT_ID", ""),
        placeholder="xxxxxxxx-xxxx-xxxx-xxxx-xxxxxxxxxxxx",
        help=(
            "Leave blank for an agent-scoped key. Account-level keys require "
            "the agent UUID."
        ),
    )
    st.info("The API key stays in Python. Only a short-lived session token reaches the browser.")

st.markdown(
    "Click **Create voice session**, then connect the microphone inside the widget. "
    "Vocal Bridge handles WebRTC, streaming speech recognition, agent speech, and transcripts."
)

if key_available and not using_local_key:
    st.warning(
        "The app is using the old lesson fallback key. Save the new agent-scoped "
        "key in /Users/dc/united/voicebridge/.env and restart the app."
    )

if st.button("Create voice session", type="primary", disabled=not key_available):
    try:
        with st.spinner("Minting short-lived voice token…"):
            token = mint_token(os.environ["VOCAL_BRIDGE_API_KEY"], agent_id)
    except Exception as error:  # noqa: BLE001 - external API boundary
        st.session_state.pop("voice_token", None)
        st.error(f"Could not create voice session: {error}")
    else:
        st.session_state.voice_token = token
        st.success("Voice session is ready.")

if "voice_token" in st.session_state:
    components.html(render_widget(st.session_state.voice_token), height=520, scrolling=False)
else:
    st.warning(
        "Create an agent-scoped API key in the agent's Develop tab, save it in "
        "voicebridge/.env, then create a voice session. No agent ID is required "
        "for an agent-scoped key."
    )
