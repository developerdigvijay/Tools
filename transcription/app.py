"""Loopback-only Whisper service for one local user."""

import os
import threading
import uuid
from pathlib import Path
from tempfile import TemporaryDirectory

from flask import Flask, render_template, request
from speech import FORMATS, Recognizer, SetupError, decode, timed_lines
from werkzeug.utils import secure_filename

MODELS = ("tiny", "base", "small", "medium")
LANGUAGES = {
    "auto": "Detect automatically",
    "hi": "Hindi",
    "en": "English",
    "bn": "Bengali",
    "gu": "Gujarati",
    "mr": "Marathi",
    "pa": "Punjabi",
    "ta": "Tamil",
    "te": "Telugu",
    "ur": "Urdu",
    "es": "Spanish",
    "fr": "French",
    "de": "German",
    "ja": "Japanese",
    "pt": "Portuguese",
    "it": "Italian",
    "zh": "Chinese",
    "ko": "Korean",
}


def positive_env(name: str, default: int) -> int:
    raw = os.getenv(name, str(default))
    if not raw.isdecimal() or len(raw) > 5 or int(raw) < 1:
        raise SystemExit(f"{name} must be a positive integer up to 99999.")
    return int(raw)


app = Flask(__name__)
app.config.update(
    MAX_CONTENT_LENGTH=positive_env("WHISPER_MAX_MB", 256) * 1024 * 1024,
    MAX_MINUTES=positive_env("WHISPER_MAX_MINUTES", 60),
    MAX_FORM_PARTS=8,
    MAX_FORM_MEMORY_SIZE=512 * 1024,
    OUTPUT_FOLDER=Path(app.root_path) / "output",
    TRUSTED_HOSTS=["localhost", "127.0.0.1", "[::1]"],
)
engine = Recognizer()
worker = threading.Lock()


@app.after_request
def headers(response):
    response.headers.update(
        {
            "Cache-Control": "no-store",
            "X-Content-Type-Options": "nosniff",
            "Content-Security-Policy": "default-src 'self'; object-src 'none'; frame-ancestors 'none'; base-uri 'none'",
        }
    )
    return response


@app.errorhandler(413)
def too_large(_error):
    return {"error": "Upload too large. Check the size limit and form fields."}, 413


@app.get("/")
def index():
    return render_template(
        "index.html",
        models=MODELS,
        languages=LANGUAGES,
        extensions=",".join(f".{ext}" for ext in FORMATS),
        limit=app.config["MAX_CONTENT_LENGTH"] // (1024 * 1024),
        minutes=app.config["MAX_MINUTES"],
        downloads=os.getenv("WHISPER_ALLOW_DOWNLOAD") == "1",
    )


@app.post("/transcribe")
def transcribe_audio():
    if request.headers.get("Sec-Fetch-Site") == "cross-site" or (
        request.origin and request.origin != request.host_url.rstrip("/")
    ):
        return {"error": "Use the local transcription page."}, 403
    if not worker.acquire(blocking=False):
        return {
            "error": "Another recording is processing. Try again when it finishes."
        }, 429
    try:
        return process_upload()
    except ValueError as exc:
        return {"error": str(exc)}, 400
    except SetupError as exc:
        app.logger.warning("Speech configuration error", exc_info=True)
        return {"error": str(exc)}, 503
    except OSError:
        app.logger.exception("Local file error")
        return {
            "error": "Cannot access local files. Check free space and permissions."
        }, 500
    finally:
        worker.release()


def process_upload():
    media = request.files.get("file")
    if not media or not media.filename:
        raise ValueError("Choose an audio or video file.")
    ext = Path(media.filename).suffix.lower()[1:]
    if ext not in FORMATS:
        raise ValueError("Unsupported file type. Choose one of the listed formats.")
    model = request.form.get("model", "base")
    language = request.form.get("language", "auto")
    if model not in MODELS or language not in LANGUAGES:
        raise ValueError("Unknown model or language.")
    stem = secure_filename(Path(media.filename).stem)[:64] or "recording"
    with TemporaryDirectory(prefix="whisper-") as folder:
        source = Path(folder) / f"input.{ext}"
        media.save(source)
        if not source.stat().st_size:
            raise ValueError("The upload is empty.")
        audio = decode(source, app.config["MAX_MINUTES"])
    segments, detected, device = engine.transcribe(
        audio, model, None if language == "auto" else language
    )
    lines = timed_lines(segments)
    transcript = "\n".join(line["text"] for line in lines)
    filename = f"{stem}_{uuid.uuid4().hex}.txt"
    output = Path(app.config["OUTPUT_FOLDER"])
    output.mkdir(parents=True, exist_ok=True)
    with (output / filename).open("x", encoding="utf-8") as stream:
        stream.write(transcript)
    return {
        "success": True,
        "transcript": transcript,
        "filename": filename,
        "segments": lines,
        "language": detected,
        "device": device,
        "model": model,
    }


if __name__ == "__main__":
    app.run(host="127.0.0.1", debug=False, use_reloader=False)
