import logging
import os
import re
import threading
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from pathlib import Path

import srt
import torch
import whisper
from flask import Flask, jsonify, render_template, request, send_from_directory, url_for
from indic_transliteration import sanscript
from indic_transliteration.sanscript import transliterate
from werkzeug.utils import secure_filename


BASE_DIR = Path(__file__).resolve().parent
UPLOAD_FOLDER = BASE_DIR / "uploads"
OUTPUT_FOLDER = BASE_DIR / "output"
ALLOWED_EXTENSIONS = {"mp3", "wav", "m4a"}
WHISPER_MODELS = ("tiny", "base", "small", "medium", "large")
MAX_UPLOAD_MB = int(os.environ.get("CAPTION_MAX_UPLOAD_MB", "2048"))
MAX_CONTENT_LENGTH = MAX_UPLOAD_MB * 1024 * 1024
DEVICE = "cuda" if torch.cuda.is_available() else "cpu"

UPLOAD_FOLDER.mkdir(parents=True, exist_ok=True)
OUTPUT_FOLDER.mkdir(parents=True, exist_ok=True)

app = Flask(__name__)
app.config["UPLOAD_FOLDER"] = str(UPLOAD_FOLDER)
app.config["OUTPUT_FOLDER"] = str(OUTPUT_FOLDER)
app.config["MAX_CONTENT_LENGTH"] = MAX_CONTENT_LENGTH
app.logger.setLevel(logging.INFO)

jobs = {}
jobs_lock = threading.Lock()
executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="caption-worker")
model_cache = {}
model_lock = threading.Lock()


def allowed_file(filename):
    return "." in filename and filename.rsplit(".", 1)[1].lower() in ALLOWED_EXTENSIONS


def update_job(job_id, **updates):
    with jobs_lock:
        job = jobs.get(job_id)
        if job is not None:
            job.update(updates)


def load_model(model_size):
    with model_lock:
        if model_size not in model_cache:
            app.logger.info("Loading Whisper model %s on %s", model_size, DEVICE)
            model_cache[model_size] = whisper.load_model(model_size, device=DEVICE)
        return model_cache[model_size]


def transcribe_audio(audio_path, model_size="medium", progress=None):
    """Transcribe audio; progress reports phases, since Whisper has no stable callback API."""
    if model_size not in WHISPER_MODELS:
        raise ValueError("Choose a supported Whisper model.")

    if progress:
        progress("Loading Whisper model", 5)
    model = load_model(model_size)
    if progress:
        progress("Preparing audio", 12)

    try:
        if progress:
            progress("Transcribing audio (this may take a while)", None)
        result = model.transcribe(
            str(audio_path),
            temperature=0.0,
            fp16=(DEVICE == "cuda"),
            condition_on_previous_text=True,
            initial_prompt="This is a song with lyrics.",
        )
        if progress:
            progress("Formatting subtitles", 82)
        subtitles = [
            srt.Subtitle(
                index=index,
                start=timedelta(seconds=segment["start"]),
                end=timedelta(seconds=segment["end"]),
                content=normalize_caption_text(segment["text"]),
            )
            for index, segment in enumerate(result["segments"], start=1)
        ]
        return subtitles, result["text"]
    finally:
        if DEVICE == "cuda":
            torch.cuda.empty_cache()


def normalize_caption_text(text):
    text = re.sub(r"\s+", " ", text or "").strip()
    text = re.sub(r"\s+([,.;:!?।])", r"\1", text)
    text = re.sub(r"([,.;:!?।])(?=\S)", r"\1 ", text)
    return text


def to_devanagari(text):
    text = normalize_caption_text(text)
    if re.search(r"[\u0900-\u097f]", text):
        return text
    return normalize_caption_text(
        transliterate(text, sanscript.ITRANS, sanscript.DEVANAGARI)
    )


def to_hinglish(text):
    """Romanize Hindi portions while leaving already-Roman lyrics readable."""
    text = normalize_caption_text(text)
    if not re.search(r"[\u0900-\u097f]", text):
        return text
    romanized = transliterate(text, sanscript.DEVANAGARI, sanscript.ITRANS)
    romanized = normalize_caption_text(romanized)
    romanized = re.sub(r"\s+([,.;:!?])", r"\1", romanized)
    return romanized


def generate_srt(subtitles, output_path, language="english"):
    if language not in {"english", "hindi", "hinglish"}:
        raise ValueError("Unknown subtitle language.")

    formatted = []
    for subtitle in subtitles:
        text = subtitle.content
        if language == "hindi":
            text = to_devanagari(text)
        elif language == "hinglish":
            text = to_hinglish(text)
        formatted.append(
            srt.Subtitle(
                index=subtitle.index,
                start=subtitle.start,
                end=subtitle.end,
                content=text,
            )
        )

    Path(output_path).write_text(srt.compose(formatted), encoding="utf-8")


def process_job(job_id, audio_path, original_name, model_size):
    output_paths = {}
    try:
        def report(message, percent):
            update_job(job_id, message=message, percent=percent)

        subtitles, _ = transcribe_audio(audio_path, model_size, report)
        output_stem = f"{Path(original_name).stem}_{job_id[:8]}"
        languages = ("english", "hindi", "hinglish")
        for index, language in enumerate(languages):
            report(f"Creating {language.title()} subtitles", 84 + index * 5)
            output_name = f"{output_stem}_{language}.srt"
            output_path = OUTPUT_FOLDER / output_name
            generate_srt(subtitles, output_path, language)
            output_paths[language] = output_name

        update_job(
            job_id,
            status="complete",
            message="Transcription and subtitles are ready.",
            percent=100,
            outputs=output_paths,
        )
    except Exception:
        app.logger.exception("Caption job %s failed", job_id)
        update_job(
            job_id,
            status="error",
            message="Transcription failed. Check the server log for details and try again.",
            percent=None,
        )
    finally:
        try:
            audio_path.unlink(missing_ok=True)
        except OSError:
            app.logger.warning("Could not remove uploaded audio file %s", audio_path)


@app.errorhandler(413)
def request_too_large(_error):
    return jsonify(
        error=f"File is too large. The current upload limit is {MAX_UPLOAD_MB} MB."
    ), 413


@app.route("/", methods=["GET", "POST"])
def index():
    if request.method == "GET":
        return render_template(
            "index.html",
            models=WHISPER_MODELS,
            max_upload_mb=MAX_UPLOAD_MB,
        )

    audio_file = request.files.get("file")
    if audio_file is None or not audio_file.filename:
        return jsonify(error="Choose an audio file to upload."), 400
    if not allowed_file(audio_file.filename):
        return jsonify(error="Unsupported audio format. Upload an MP3, WAV, or M4A file."), 400

    model_size = request.form.get("model", "medium")
    if model_size not in WHISPER_MODELS:
        return jsonify(error="Choose a supported Whisper model."), 400

    original_name = secure_filename(audio_file.filename)
    if not original_name:
        return jsonify(error="The uploaded filename is not valid."), 400

    job_id = uuid.uuid4().hex
    audio_path = UPLOAD_FOLDER / f"{job_id}_{original_name}"
    try:
        audio_file.save(audio_path)
    except OSError:
        app.logger.exception("Could not save uploaded audio")
        return jsonify(error="Could not save the uploaded file. Check available disk space and permissions."), 500

    with jobs_lock:
        cutoff = time.time() - 3600
        expired_jobs = [
            old_job_id
            for old_job_id, job in jobs.items()
            if job["status"] in {"complete", "error"} and job.get("created_at", 0) < cutoff
        ]
        for old_job_id in expired_jobs:
            jobs.pop(old_job_id, None)
        jobs[job_id] = {
            "status": "processing",
            "message": "Upload received. Waiting to process.",
            "percent": 2,
            "outputs": {},
            "created_at": time.time(),
        }
    executor.submit(process_job, job_id, audio_path, original_name, model_size)
    return jsonify(job_id=job_id), 202


@app.route("/progress/<job_id>")
def job_progress(job_id):
    with jobs_lock:
        job = jobs.get(job_id)
        if job is None:
            return jsonify(error="This transcription job was not found."), 404
        response = dict(job)

    response["downloads"] = {
        language: url_for("download_file", filename=filename)
        for language, filename in response["outputs"].items()
    }
    return jsonify(response)


@app.route("/download/<filename>")
def download_file(filename):
    return send_from_directory(
        app.config["OUTPUT_FOLDER"],
        filename,
        as_attachment=True,
        mimetype="application/x-subrip",
    )


if __name__ == "__main__":
    app.run(debug=False)
