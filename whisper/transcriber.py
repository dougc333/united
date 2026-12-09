"""Local speech-to-text using faster-whisper."""

from __future__ import annotations

import io
import wave
from dataclasses import dataclass

import numpy as np
from faster_whisper import WhisperModel


@dataclass(frozen=True)
class Transcript:
    text: str
    language: str
    probability: float


class LocalWhisper:
    """Load one local multilingual Whisper model and transcribe WAV bytes."""

    def __init__(self, model_size: str = "base") -> None:
        self.model = WhisperModel(
            model_size,
            device="cpu",
            compute_type="int8",
        )

    def transcribe(self, audio: bytes) -> Transcript:
        samples = decode_pcm_wav(audio)
        segments, info = self.model.transcribe(
            samples,
            beam_size=1,
            vad_filter=True,
            condition_on_previous_text=False,
        )
        text = " ".join(segment.text.strip() for segment in segments).strip()
        return Transcript(
            text=text,
            language=str(info.language or "unknown"),
            probability=float(info.language_probability or 0.0),
        )


def decode_pcm_wav(audio: bytes, target_rate: int = 16_000) -> np.ndarray:
    """Decode browser PCM WAV bytes without PyAV and return mono float32."""
    with wave.open(io.BytesIO(audio), "rb") as wav_file:
        channels = wav_file.getnchannels()
        sample_width = wav_file.getsampwidth()
        sample_rate = wav_file.getframerate()
        frames = wav_file.readframes(wav_file.getnframes())

    if sample_width == 1:
        samples = (np.frombuffer(frames, dtype=np.uint8).astype(np.float32) - 128) / 128
    elif sample_width == 2:
        samples = np.frombuffer(frames, dtype="<i2").astype(np.float32) / 32_768
    elif sample_width == 3:
        packed = np.frombuffer(frames, dtype=np.uint8).reshape(-1, 3)
        values = (
            packed[:, 0].astype(np.int32)
            | (packed[:, 1].astype(np.int32) << 8)
            | (packed[:, 2].astype(np.int32) << 16)
        )
        values = np.where(values & 0x800000, values - 0x1000000, values)
        samples = values.astype(np.float32) / 8_388_608
    elif sample_width == 4:
        samples = np.frombuffer(frames, dtype="<i4").astype(np.float32) / 2_147_483_648
    else:
        raise ValueError(f"Unsupported WAV sample width: {sample_width} bytes")

    if channels > 1:
        samples = samples.reshape(-1, channels).mean(axis=1)

    if sample_rate != target_rate and samples.size:
        output_length = round(samples.size * target_rate / sample_rate)
        source_positions = np.arange(samples.size, dtype=np.float64)
        target_positions = np.linspace(0, samples.size - 1, output_length)
        samples = np.interp(target_positions, source_positions, samples)

    return np.ascontiguousarray(samples, dtype=np.float32)
