"""Offline HTTP and real FFmpeg tests. No weights are downloaded."""

import io
import os
import shutil
import subprocess
import tempfile
import unittest
import wave
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import app
import speech


def wav(silent=False):
    data = io.BytesIO()
    with wave.open(data, "wb") as stream:
        stream.setparams((1, 2, 16000, 0, "NONE", ""))
        stream.writeframes((b"\0\0" if silent else b"\x02\x03") * 1600)
    return data.getvalue()


class WebTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.enterContext(
            patch.dict(app.app.config, TESTING=True, OUTPUT_FOLDER=self.root)
        )
        self.client = app.app.test_client()
        self.mock = self.enterContext(
            patch.object(
                app.engine,
                "transcribe",
                return_value=(
                    [
                        SimpleNamespace(start=0.1236, end=1.3, text=" One "),
                        SimpleNamespace(start=1.2, end=2, text="दो"),
                    ],
                    "hi",
                    "cpu",
                ),
            )
        )

    def send(self, data=None, name="song.wav", **opts):
        return self.client.post(
            "/transcribe",
            data={"file": (io.BytesIO(wav() if data is None else data), name), **opts},
        )

    def test_home(self):
        response = self.client.get("/")
        self.assertIn(b"Transcribe a recording", response.data)
        self.assertIn("no-store", response.headers["Cache-Control"])
        self.assertFalse(app.app.debug)

    def test_invalid(self):
        self.assertEqual(self.client.post("/transcribe").status_code, 400)
        for request in (
            self.send(b""),
            self.send(name="file.exe"),
            self.send(model="bad"),
            self.send(language="bad"),
        ):
            self.assertEqual(request.status_code, 400)
        self.mock.assert_not_called()

    def test_size(self):
        with patch.dict(app.app.config, MAX_CONTENT_LENGTH=100):
            self.assertEqual(self.send().status_code, 413)

    @unittest.skipUnless(shutil.which("ffmpeg"), "needs FFmpeg")
    def test_duration_limit(self):
        audio = io.BytesIO()
        with wave.open(audio, "wb") as stream:
            stream.setparams((1, 2, 8000, 0, "NONE", ""))
            stream.writeframes(b"\x02\x03" * 8000 * 62)
        with patch.dict(app.app.config, MAX_MINUTES=1):
            response = self.send(audio.getvalue())
        self.assertEqual(response.status_code, 400)
        self.assertIn("1-minute", response.json["error"])
        self.mock.assert_not_called()

    def test_origin(self):
        self.assertEqual(
            self.client.post(
                "/transcribe", headers={"Origin": "https://example.org"}
            ).status_code,
            403,
        )

    def test_busy(self):
        with app.worker:
            self.assertEqual(self.send().status_code, 429)

    def test_no_ffmpeg(self):
        with patch.dict(os.environ, FFMPEG_PATH="missing-binary-12345"):
            self.assertEqual(self.send().status_code, 503)

    def test_cleanup_after_failure(self):
        paths = []

        def fail(source, minutes):
            paths.append(source)
            raise ValueError("decode error")

        with patch.object(app, "decode", side_effect=fail):
            self.assertEqual(self.send().status_code, 400)
        self.assertFalse(paths[0].parent.exists())

    @unittest.skipUnless(shutil.which("ffmpeg"), "needs FFmpeg")
    def test_bad_audio(self):
        for data in [wav(True), b"broken"]:
            self.assertEqual(self.send(data).status_code, 400)
        self.mock.assert_not_called()

    @unittest.skipUnless(shutil.which("ffmpeg"), "needs FFmpeg")
    def test_formats(self):
        for ext in speech.FORMATS:
            with self.subTest(ext=ext):
                target = self.root / ("input." + ext)
                codecs = {
                    "webm": "libopus",
                    "opus": "libopus",
                    "ogg": "libopus",
                    "m4a": "aac",
                    "mov": "aac",
                    "mp4": "aac",
                    "mkv": "aac",
                    "aac": "aac",
                    "flac": "flac",
                    "wav": "pcm_s16le",
                    "mp3": "libmp3lame",
                }
                codec = codecs[ext]
                subprocess.run(
                    [
                        "ffmpeg",
                        "-loglevel",
                        "error",
                        "-f",
                        "lavfi",
                        "-i",
                        "sine=duration=0.2",
                        "-c:a",
                        codec,
                        str(target),
                    ],
                    check=True,
                )
                result = self.send(target.read_bytes(), target.name)
                self.assertEqual(result.status_code, 200, result.json)

    @unittest.skipUnless(shutil.which("ffmpeg"), "needs FFmpeg")
    def test_unicode_names_and_timing(self):
        first = self.send(name="../../हिंदी song.wav", language="hi").json
        self.assertNotIn("/", first["filename"])
        self.assertEqual(first["segments"][0]["start_ms"], 124)
        self.assertEqual(first["segments"][1]["start_ms"], 1300)
        self.assertEqual(
            (self.root / first["filename"]).read_text(encoding="utf-8"), "One\nदो"
        )
        self.assertEqual(self.mock.call_args.args[2], "hi")
        second = self.send(name="हिंदी.wav").json
        self.assertNotEqual(first["filename"], second["filename"])
        self.assertIsNone(self.mock.call_args.args[2])

    def test_permissions(self):
        with (
            patch.object(app, "decode", return_value=None),
            patch.object(Path, "open", side_effect=PermissionError),
        ):
            self.assertEqual(self.send().status_code, 500)

    def test_model_cache_and_fallback(self):
        engine = speech.Recognizer()
        with (
            patch("faster_whisper.WhisperModel") as factory,
            patch.dict(os.environ, WHISPER_DEVICE="auto", WHISPER_ALLOW_DOWNLOAD="0"),
            patch("ctranslate2.get_cuda_device_count", return_value=1),
        ):
            value = ([], SimpleNamespace(language="en"))
            factory.return_value.transcribe.side_effect = [
                RuntimeError("CUDA unavailable"),
                value,
                value,
                value,
            ]
            for size in ("tiny", "tiny", "base"):
                self.assertEqual(engine.transcribe(None, size, None)[2], "cpu")
            self.assertEqual(factory.call_count, 3)
            self.assertTrue(factory.call_args.kwargs["local_files_only"])
