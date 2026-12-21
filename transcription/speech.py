"""Bounded local decoding and single-model Whisper inference."""

import gc
import logging
import os
import shutil
import subprocess
from pathlib import Path

import numpy as np

log = logging.getLogger(__name__)
RATE = 16000
FORMATS = {
    "mp3": "mp3",
    "wav": "wav",
    "flac": "flac",
    "aac": "aac",
    "ogg": "ogg",
    "opus": "ogg",
    "m4a": "mov",
    "mp4": "mov",
    "mov": "mov",
    "webm": "matroska",
    "mkv": "matroska",
}


class SetupError(RuntimeError):
    """Local configuration needs attention."""


def decode(source: Path, minutes: int) -> np.ndarray:
    """Restrict FFmpeg to a known demuxer and cap decoded duration as well as bytes."""
    binary = shutil.which(os.environ.get("FFMPEG_PATH") or "ffmpeg")
    if not binary:
        raise SetupError("Install FFmpeg or set FFMPEG_PATH to the executable.")
    pcm = source.with_suffix(".pcm")
    seconds = minutes * 60
    args = [
        binary,
        "-nostdin",
        "-loglevel",
        "error",
        "-xerror",
        "-n",
        "-threads",
        "2",
        "-protocol_whitelist",
        "file,pipe",
        "-f",
        FORMATS[source.suffix[1:]],
        "-i",
        str(source),
        "-map",
        "0:a:0",
        "-t",
        str(seconds + 1),
        "-ac",
        "1",
        "-ar",
        str(RATE),
        "-f",
        "s16le",
        str(pcm),
    ]
    try:
        subprocess.run(args, check=True, capture_output=True, timeout=180)
    except subprocess.TimeoutExpired as exc:
        raise ValueError("Decoding timed out. Try a shorter file.") from exc
    except subprocess.CalledProcessError as exc:
        raise ValueError(
            "Cannot read audio. Check the format, audio track and file integrity."
        ) from exc
    if pcm.stat().st_size > seconds * RATE * 2:
        raise ValueError(f"Recording exceeds the {minutes}-minute limit.")
    audio = np.fromfile(pcm, dtype="<i2")
    if not audio.any():
        raise ValueError("No audible samples. Choose a recording with speech.")
    return audio.astype(np.float32) / 32768


class Recognizer:
    """The request lock in app.py serializes access to this one-model cache."""

    def __init__(self) -> None:
        self.key = None
        self.model = None
        self.gpu_failed = False

    def release(self) -> None:
        self.model, self.key = None, None
        gc.collect()

    def transcribe(self, audio: np.ndarray, size: str, language: str | None) -> tuple:
        try:
            import ctranslate2
            from faster_whisper import WhisperModel
        except (ImportError, OSError) as exc:
            raise SetupError(
                "Install the speech dependencies from requirements.txt."
            ) from exc
        device = os.getenv("WHISPER_DEVICE", "auto")
        if device not in {"cpu", "auto", "cuda"}:
            raise SetupError("WHISPER_DEVICE must be auto, cpu or cuda.")
        if device == "auto":
            device = "cpu"
            if size != "medium" and not self.gpu_failed:
                try:
                    if ctranslate2.get_cuda_device_count():
                        device = "cuda"
                except RuntimeError:
                    log.warning("CUDA check failed. Using CPU.", exc_info=True)
        if self.gpu_failed:
            device = "cpu"
        for target in ["cuda", "cpu"] if device == "cuda" else ["cpu"]:
            try:
                if self.key != (size, target):
                    self.release()
                    self.model = WhisperModel(
                        size,
                        device=target,
                        cpu_threads=4,
                        compute_type="int8" if target == "cpu" else "int8_float16",
                        local_files_only=os.getenv("WHISPER_ALLOW_DOWNLOAD") != "1",
                    )
                    self.key = (size, target)
                segments, info = self.model.transcribe(
                    audio, language=language, beam_size=3, task="transcribe"
                )
                return list(segments), info.language, target
            except (OSError, ValueError) as exc:
                raise SetupError(
                    "Check the model cache. To download weights, start with WHISPER_ALLOW_DOWNLOAD=1."
                ) from exc
            except RuntimeError as exc:
                if target == "cpu":
                    raise SetupError(
                        "Inference failed. Check the model or try Tiny and a shorter recording."
                    ) from exc
                log.warning("CUDA failed. Retrying on CPU.", exc_info=True)
                self.gpu_failed = True
                self.release()
        raise SetupError("No usable inference device.")


def timed_lines(segments: list) -> list[dict]:
    lines = []
    previous = 0
    for segment in segments:
        text = " ".join(segment.text.split())
        if not text:
            continue
        start = max(previous, round(segment.start * 1000))
        end = round(segment.end * 1000)
        if end <= start:
            raise ValueError("Unusable segment timing. Try a different model.")
        lines.append({"start_ms": start, "end_ms": end, "text": text})
        previous = end
    if not lines:
        raise ValueError("No speech was detected.")
    return lines
