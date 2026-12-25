"""Offline unit tests for downloads/common.py and all Python downloaders."""

from __future__ import annotations

import importlib.util
import io
import os
import subprocess
import sys
import tempfile
import threading
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

DOWNLOADS_DIR = Path(__file__).resolve().parent
if str(DOWNLOADS_DIR) not in sys.path:
    sys.path.insert(0, str(DOWNLOADS_DIR))

os.environ.setdefault("KIVY_NO_FILELOG", "1")
_KIVY_TMP = tempfile.TemporaryDirectory(prefix="kivy-test-")
os.environ.setdefault("KIVY_HOME", _KIVY_TMP.name)

import common  # noqa: E402
import InstaDownloader as insta  # noqa: E402


def _load_script(module_name: str, filename: str):
    path = DOWNLOADS_DIR / filename
    spec = importlib.util.spec_from_file_location(module_name, path)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    sys.modules[module_name] = module
    spec.loader.exec_module(module)
    return module


_orig_stderr = sys.stderr
yt_audio = _load_script("yt_audio_downloader_mod", "yt-audio-downloader.py")
yt_video = _load_script("yt_video_downloader_mod", "yt-video-downloader.py")
os.environ.setdefault("KIVY_NO_CONSOLELOG", "1")
yt_gui = _load_script("yt_gui_downloader_mod", "graphical YouTube downloader.py")
sys.stderr = _orig_stderr


class _FakeDownloadError(Exception):
    pass


class _FakeResponse:
    def __init__(self, status_code=200, headers=None, chunks=None, raise_error=None):
        self.status_code = status_code
        self.headers = headers or {}
        self._chunks = chunks if chunks is not None else []
        self._raise_error = raise_error

    def __enter__(self):
        return self

    def __exit__(self, *_exc):
        return False

    def raise_for_status(self):
        if self._raise_error is not None:
            raise self._raise_error
        error = insta.requests.HTTPError(f"HTTP {self.status_code}")
        error.response = self
        raise error

    def iter_content(self, chunk_size=65536):
        yield from self._chunks


class TestCommonHelpers(unittest.TestCase):
    def test_sanitize_filename_reserved_and_invalid(self):
        self.assertEqual(common.sanitize_filename("CON"), "_CON")
        self.assertEqual(common.sanitize_filename("nul.mp4"), "_nul.mp4")
        self.assertEqual(common.sanitize_filename("COM1 .txt"), "_COM1 .txt")
        self.assertEqual(common.sanitize_filename('a<b>:"c/d\\e|f?g*h'), "abcdefgh")
        self.assertEqual(
            common.sanitize_filename('a:b', replacement="_"),
            "a_b",
        )
        self.assertEqual(common.sanitize_filename("   ...  "), "download")
        self.assertEqual(len(common.sanitize_filename("x" * 250, max_length=40)), 40)

    def test_find_ffmpeg_prefers_env_then_path(self):
        with tempfile.TemporaryDirectory() as tmp:
            fake_exe = Path(tmp) / "ffmpeg.exe"
            fake_exe.write_bytes(b"fake")
            with patch.dict(os.environ, {"FFMPEG_PATH": str(fake_exe)}, clear=False):
                self.assertEqual(common.find_ffmpeg(), str(fake_exe.resolve()))

        with patch.dict(os.environ, {"FFMPEG_PATH": ""}, clear=False):
            with patch("common.shutil.which", return_value="C:/bin/ffmpeg.exe"):
                self.assertEqual(
                    common.find_ffmpeg(),
                    str(Path("C:/bin/ffmpeg.exe").resolve()),
                )

    def test_url_validation_helpers(self):
        self.assertTrue(common.is_http_url("example.com/video"))
        self.assertFalse(common.is_http_url("ftp://example.com/file"))
        self.assertTrue(common.is_valid_youtube_url("youtu.be/dQw4w9WgXcQ"))
        self.assertTrue(common.is_valid_youtube_url("https://www.youtube.com/watch?v=abc"))
        self.assertTrue(common.is_valid_youtube_url("https://www.youtube.com/playlist?list=PL1"))
        self.assertTrue(common.is_valid_youtube_url("https://www.youtube.com/shorts/abc123"))
        self.assertTrue(common.is_valid_youtube_url("https://www.youtube.com/live/xyz999"))
        self.assertFalse(common.is_valid_youtube_url("https://example.com/watch?v=abc"))
        self.assertFalse(common.is_valid_youtube_url("https://www.youtube.com/watch"))
        self.assertTrue(common.is_playlist_url("https://www.youtube.com/watch?v=a&list=PL1"))
        self.assertTrue(common.is_playlist_info({"_type": "playlist"}))
        self.assertFalse(common.is_playlist_info({"id": "abc"}))

    def test_quiet_logger_keeps_last_error(self):
        logger = common.QuietLogger()
        logger.debug("dbg")
        logger.info("inf")
        logger.warning("warn")
        logger.error("first error")
        logger.error("ERROR: Video unavailable")
        self.assertEqual(logger.last_error, "ERROR: Video unavailable")


class TestYtAudioDownloader(unittest.TestCase):
    def test_load_yt_dlp_does_not_pip_install(self):
        stderr = io.StringIO()
        with patch("subprocess.run") as mock_run:
            with patch.object(yt_audio.importlib, "import_module", side_effect=ImportError("no yt_dlp")):
                with redirect_stderr(stderr):
                    result = yt_audio.load_yt_dlp()
        self.assertIsNone(result)
        mock_run.assert_not_called()
        self.assertIn("pip install", stderr.getvalue())

    def test_parse_args_and_ydl_options(self):
        args = yt_audio.parse_args(
            [
                "https://www.youtube.com/playlist?list=PL123",
                "--output",
                "out_dir",
                "--format",
                "flac",
                "--bitrate",
                "320",
                "--playlist",
                "playlist",
            ]
        )
        self.assertEqual(args.format, "flac")
        self.assertEqual(args.bitrate, "320")
        self.assertEqual(args.playlist, "playlist")

        logger = common.QuietLogger()
        flac_opts = yt_audio.build_ydl_options(
            Path("C:/tmp/MyList"), "ffmpeg.exe", "flac", "320", "playlist", logger
        )
        self.assertFalse(flac_opts["noplaylist"])
        self.assertTrue(flac_opts["windowsfilenames"])
        self.assertEqual(flac_opts["trim_file_name"], 180)
        self.assertIn("%(playlist_index)03d", flac_opts["outtmpl"])
        self.assertNotIn("preferredquality", flac_opts["postprocessors"][0])

        mp3_opts = yt_audio.build_ydl_options(
            Path("C:/tmp"), "ffmpeg.exe", "mp3", "256", "video", logger
        )
        self.assertTrue(mp3_opts["noplaylist"])
        self.assertEqual(mp3_opts["postprocessors"][0]["preferredquality"], "256")

    def test_main_playlist_and_error_classification(self):
        recorded = []

        class FakeYDL:
            def __init__(self, opts):
                self.opts = opts
                recorded.append(opts)

            def __enter__(self):
                return self

            def __exit__(self, *_exc):
                return False

            def extract_info(self, url, download=False):
                return {"_type": "playlist", "title": "CON: Mix"}

            def download(self, urls):
                return 0

        fake_yt_dlp = SimpleNamespace(
            YoutubeDL=FakeYDL,
            utils=SimpleNamespace(DownloadError=_FakeDownloadError),
        )
        with tempfile.TemporaryDirectory() as tmp:
            stdout = io.StringIO()
            with patch.object(yt_audio, "load_yt_dlp", return_value=fake_yt_dlp):
                with patch.object(yt_audio, "find_ffmpeg", return_value="ffmpeg.exe"):
                    with redirect_stdout(stdout):
                        code = yt_audio.main(
                            [
                                "https://www.youtube.com/playlist?list=PL99",
                                "--output",
                                tmp,
                                "--bitrate",
                                "320",
                            ]
                        )
            self.assertEqual(code, 0)
            download_opts = recorded[-1]
            self.assertFalse(download_opts["noplaylist"])
            self.assertIn("CON Mix", download_opts["outtmpl"])

        # Failure path preserves QuietLogger.last_error.
        class FailingYDL(FakeYDL):
            def download(self, urls):
                self.opts["logger"].error("ERROR: This video is private.")
                return 1

        failing_yt_dlp = SimpleNamespace(
            YoutubeDL=FailingYDL,
            utils=SimpleNamespace(DownloadError=_FakeDownloadError),
        )
        with tempfile.TemporaryDirectory() as tmp:
            stderr = io.StringIO()
            with patch.object(yt_audio, "load_yt_dlp", return_value=failing_yt_dlp):
                with patch.object(yt_audio, "find_ffmpeg", return_value="ffmpeg.exe"):
                    with redirect_stderr(stderr):
                        code = yt_audio.main(
                            [
                                "https://www.youtube.com/watch?v=abc",
                                "--output",
                                tmp,
                                "--playlist",
                                "video",
                            ]
                        )
            self.assertEqual(code, 1)
            self.assertIn("private", stderr.getvalue().lower())


class TestYtVideoDownloader(unittest.TestCase):
    def test_template_handles_missing_height(self):
        import yt_dlp

        template = yt_video.build_output_template(Path("."), "video")
        with yt_dlp.YoutubeDL({"outtmpl": template, "quiet": True}) as ydl:
            self.assertEqual(
                ydl.prepare_filename({"title": "Clip", "height": 720, "ext": "mp4"}),
                "Clip [720p].mp4",
            )
            self.assertEqual(
                ydl.prepare_filename({"title": "Clip", "height": None, "ext": "mp4"}),
                "Clip.mp4",
            )
            self.assertEqual(
                ydl.prepare_filename({"title": "Clip", "ext": "webm"}),
                "Clip.webm",
            )

    def test_options_and_main_no_overwrites_and_error_logger(self):
        captured = []

        class FakeYDL:
            def __init__(self, opts):
                self.opts = opts
                captured.append(opts)

            def __enter__(self):
                return self

            def __exit__(self, *_exc):
                return False

            def extract_info(self, url, download=False):
                return {"id": "1", "title": "Sample", "formats": [{"height": 1080, "vcodec": "avc1"}]}

            def download(self, urls):
                return 0

        fake_yt_dlp = SimpleNamespace(
            YoutubeDL=FakeYDL,
            utils=SimpleNamespace(
                DownloadError=_FakeDownloadError,
                UnsupportedError=type("UnsupportedError", (Exception,), {}),
            ),
        )
        with tempfile.TemporaryDirectory() as tmp:
            stdout = io.StringIO()
            with patch.object(yt_video, "yt_dlp", fake_yt_dlp):
                with patch.object(yt_video, "find_ffmpeg", return_value="ffmpeg.exe"):
                    with redirect_stdout(stdout):
                        code = yt_video.main(
                            [
                                "https://www.youtube.com/watch?v=123",
                                "--quality",
                                "1080",
                                "--output",
                                tmp,
                                "--no-overwrites",
                            ]
                        )
            self.assertEqual(code, 0)
            opts = captured[-1]
            self.assertTrue(opts["nooverwrites"])
            self.assertTrue(opts["windowsfilenames"])
            self.assertEqual(opts["trim_file_name"], 180)

        class FailingYDL(FakeYDL):
            def download(self, urls):
                self.opts["logger"].error("ERROR: Video unavailable in your country")
                return 1

        failing_yt_dlp = SimpleNamespace(
            YoutubeDL=FailingYDL,
            utils=fake_yt_dlp.utils,
        )
        with tempfile.TemporaryDirectory() as tmp:
            stderr = io.StringIO()
            with patch.object(yt_video, "yt_dlp", failing_yt_dlp):
                with patch.object(yt_video, "find_ffmpeg", return_value="ffmpeg.exe"):
                    with redirect_stderr(stderr):
                        code = yt_video.main(
                            [
                                "https://www.youtube.com/watch?v=123",
                                "--quality",
                                "best",
                                "--output",
                                tmp,
                            ]
                        )
            self.assertEqual(code, 1)
            self.assertIn("unavailable", stderr.getvalue().lower())


class TestGraphicalYouTubeDownloader(unittest.TestCase):
    def test_build_ydl_opts_video_and_audio(self):
        logger = common.QuietLogger()
        hook = lambda _d: None
        video_opts = yt_gui.build_ydl_opts(Path("C:/out"), "ffmpeg.exe", "720p", hook, logger)
        self.assertTrue(video_opts["windowsfilenames"])
        self.assertEqual(video_opts["trim_file_name"], 180)
        self.assertIn("height<=720", video_opts["format"])
        self.assertNotIn("postprocessors", video_opts)

        audio_opts = yt_gui.build_ydl_opts(Path("C:/out"), "ffmpeg.exe", "Audio MP3", hook, logger)
        self.assertEqual(audio_opts["postprocessors"][0]["preferredcodec"], "mp3")
        self.assertEqual(audio_opts["outtmpl"], str(Path("C:/out") / "%(title)s.%(ext)s"))

    def test_cancel_and_error_handling_in_worker(self):
        scheduled = []

        class FakeClock:
            @staticmethod
            def schedule_once(fn, _delay=0):
                scheduled.append(fn)

        app = yt_gui.VideoDownloaderApp.__new__(yt_gui.VideoDownloaderApp)
        app._download_active = True
        app._cancel_event = threading.Event()
        app.status_label = SimpleNamespace(text="")
        app.download_button = SimpleNamespace(text="", disabled=True)
        app.browse_button = SimpleNamespace(disabled=True)
        app.quality_spinner = SimpleNamespace(disabled=True, text="1080p")
        app.cancel_button = SimpleNamespace(disabled=False)
        app.show_error = MagicMock()

        app.cancel_download(None)
        self.assertTrue(app._cancel_event.is_set())
        with self.assertRaises(yt_gui.DownloadCancelled):
            app.update_status({"status": "downloading"})

        class CancelYDL:
            def __init__(self, opts):
                self.opts = opts

            def __enter__(self):
                return self

            def __exit__(self, *_exc):
                return False

            def download(self, urls):
                self.opts["progress_hooks"][0]({"status": "downloading"})
                return 0

        fake_yt_dlp = SimpleNamespace(
            YoutubeDL=CancelYDL,
            utils=SimpleNamespace(DownloadError=_FakeDownloadError),
        )
        with patch.object(yt_gui, "Clock", FakeClock):
            with patch.object(yt_gui, "youtube_dl", fake_yt_dlp):
                app.download_video("https://youtu.be/abc", "ffmpeg.exe", Path("."), "1080p")
        for fn in scheduled:
            fn(0)
        self.assertEqual(app.status_label.text, "Download cancelled.")
        self.assertFalse(app._download_active)
        self.assertTrue(app.cancel_button.disabled)
        self.assertFalse(app.download_button.disabled)
        app.show_error.assert_not_called()

    def test_wrapped_error_popup_and_folder_picker_widgets(self):
        created = []

        class FakeWidget:
            def __init__(self, **kwargs):
                self.kwargs = kwargs
                self.children = []
                self.bindings = {}
                self.text = kwargs.get("text", "")
                self.selection = kwargs.get("selection", [])
                self.path = kwargs.get("path", "")
                self.opened = False
                self.dismissed = False
                created.append(self)

            def add_widget(self, child):
                self.children.append(child)

            def bind(self, **kwargs):
                self.bindings.update(kwargs)

            def open(self):
                self.opened = True

            def dismiss(self):
                self.dismissed = True

        app = yt_gui.VideoDownloaderApp.__new__(yt_gui.VideoDownloaderApp)
        app.output_input = SimpleNamespace(text="")
        with tempfile.TemporaryDirectory() as tmp:
            app.output_input.text = tmp
            with patch.object(yt_gui, "BoxLayout", FakeWidget), patch.object(
                yt_gui, "Label", FakeWidget
            ), patch.object(yt_gui, "Button", FakeWidget), patch.object(
                yt_gui, "Popup", FakeWidget
            ), patch.object(yt_gui, "ScrollView", FakeWidget), patch.object(
                yt_gui, "FileChooserListView", FakeWidget
            ):
                app.show_error("A very long error message that should wrap cleanly.")
                label = next(w for w in created if w.kwargs.get("halign") == "left")
                self.assertIsNone(label.kwargs.get("size_hint_y"))
                self.assertIn("width", label.bindings)
                self.assertIn("texture_size", label.bindings)

                created.clear()
                app.open_folder_picker(None)
                chooser = next(w for w in created if w.kwargs.get("dirselect") is True)
                chooser.selection = [tmp]
                select_btn = next(w for w in created if w.kwargs.get("text") == "Select Folder")
                select_btn.bindings["on_press"](select_btn)
                self.assertEqual(app.output_input.text, str(Path(tmp)))


class TestInstaDownloader(unittest.TestCase):
    def _make_downloader(self, output_dir: Path, resume: bool = False):
        with patch.object(insta, "_restrict_windows_acl", return_value=True):
            with patch.object(insta.InstaDownloader, "validate_saved_session_files"):
                return insta.InstaDownloader(output_dir=output_dir, resume=resume)

    def test_parse_args_and_reserved_output_name(self):
        args = insta.parse_args(
            ["--url", "https://www.instagram.com/reel/AbC123/", "--output", "out", "--resume"]
        )
        self.assertEqual(args.url, "https://www.instagram.com/reel/AbC123/")
        self.assertEqual(args.output, Path("out"))
        self.assertTrue(args.resume)

        with tempfile.TemporaryDirectory() as tmp:
            dl = self._make_downloader(Path(tmp))
            post = SimpleNamespace(caption="CON")
            out = dl.make_output_path(post, "AbC123")
            self.assertEqual(out.parent, Path(tmp).resolve())
            self.assertTrue(out.name.endswith(".mp4"))

            # If stem itself becomes reserved, sanitize_filename prefixes it.
            with patch.object(insta.re, "sub", return_value=""):
                reserved = dl.make_output_path(SimpleNamespace(caption=""), "CON")
                self.assertFalse(reserved.stem.upper() == "CON")

    def test_commit_non_overwriting_hardlink_and_fallback(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            existing = root / "reel.mp4"
            existing.write_bytes(b"original")

            part1 = root / "one.part"
            part1.write_bytes(b"second")
            saved1 = insta.commit_non_overwriting(part1, existing)
            self.assertEqual(saved1.name, "reel (1).mp4")
            self.assertEqual(existing.read_bytes(), b"original")
            self.assertEqual(saved1.read_bytes(), b"second")
            self.assertFalse(part1.exists())

            part2 = root / "two.part"
            part2.write_bytes(b"third")
            with patch("os.link", side_effect=OSError("not supported")):
                saved2 = insta.commit_non_overwriting(part2, existing)
            self.assertEqual(saved2.name, "reel (2).mp4")
            self.assertEqual(saved2.read_bytes(), b"third")
            self.assertFalse(part2.exists())

    def test_download_video_resume_206_200_416_and_keep_partial(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            post = SimpleNamespace(is_video=True, video_url="https://cdn.example/v.mp4", caption="Demo")
            dl = self._make_downloader(root, resume=True)

            # 1) Interrupted download leaves .part behind when resume=True.
            def failing_get(*_args, **_kwargs):
                raise insta.requests.ConnectionError("dropped")

            part_path = root / "instagram_reel_ABC.mp4.part"
            part_path.write_bytes(b"hello ")
            with patch.object(insta.requests, "get", side_effect=failing_get):
                with self.assertRaises(insta.requests.ConnectionError):
                    dl.download_video(post, "ABC")
            self.assertTrue(part_path.exists())

            # 2) Resume with 206 appends remaining bytes and commits atomically.
            seen_headers = {}

            def resume_get(_url, headers=None, **_kwargs):
                seen_headers.update(headers or {})
                return _FakeResponse(
                    status_code=206,
                    headers={"Content-Range": "bytes 6-10/11", "Content-Length": "5"},
                    chunks=[b"world"],
                )

            with patch.object(insta.requests, "get", side_effect=resume_get):
                saved = dl.download_video(post, "ABC")
            self.assertEqual(seen_headers.get("Range"), "bytes=6-")
            self.assertEqual(saved.read_bytes(), b"hello world")
            self.assertFalse(part_path.exists())

            # 3) Server returns 200 (ignores Range): restarts from scratch.
            part_path.write_bytes(b"stale")
            with patch.object(
                insta.requests,
                "get",
                return_value=_FakeResponse(
                    status_code=200,
                    headers={"Content-Length": "3"},
                    chunks=[b"new"],
                ),
            ):
                saved2 = dl.download_video(post, "ABC")
            self.assertEqual(saved2.read_bytes(), b"new")

            # 4) Server returns 416 matching exact size: commits existing partial.
            part_path.write_bytes(b"done!")
            with patch.object(
                insta.requests,
                "get",
                return_value=_FakeResponse(
                    status_code=416,
                    headers={"Content-Range": "bytes */5"},
                ),
            ):
                saved3 = dl.download_video(post, "ABC")
            self.assertEqual(saved3.read_bytes(), b"done!")

    def test_download_video_without_resume_cleans_partial(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            post = SimpleNamespace(is_video=True, video_url="https://cdn.example/v.mp4", caption="Demo")
            dl = self._make_downloader(root, resume=False)
            with patch.object(
                insta.requests,
                "get",
                side_effect=insta.requests.ConnectionError("boom"),
            ):
                with self.assertRaises(insta.requests.ConnectionError):
                    dl.download_video(post, "XYZ")
            self.assertEqual(list(root.glob("*.part")), [])

    def test_honest_windows_acl_handling(self):
        with tempfile.TemporaryDirectory() as tmp:
            outside_dir = Path(tmp) / "sessions"
            with patch.object(insta, "get_session_directory", return_value=outside_dir):
                with patch.object(insta, "_restrict_windows_acl", return_value=False):
                    with patch.object(insta, "_is_under_user_profile", return_value=False):
                        with patch.object(insta, "os", SimpleNamespace(**{**os.__dict__, "name": "nt"})):
                            dl = insta.InstaDownloader(output_dir=Path(tmp))
            self.assertFalse(dl.acl_verified)
            self.assertIsNone(dl.session_dir)

            # When icacls succeeds, acl_verified is True and no shell is used.
            fake_proc = subprocess.CompletedProcess([], 0, stdout="", stderr="")
            with patch.object(insta, "_current_windows_sid", return_value="S-1-5-21-123-456-789-1001"):
                with patch.object(insta.shutil, "which", return_value="icacls.exe"):
                    with patch.object(insta.subprocess, "run", return_value=fake_proc) as mock_run:
                        self.assertTrue(insta._restrict_windows_acl(Path(tmp), directory=True))
                        cmd = mock_run.call_args.args[0]
                        self.assertIn("/inheritance:r", cmd)
                        self.assertFalse(mock_run.call_args.kwargs.get("shell", False))

    def test_main_cli_single_url(self):
        with tempfile.TemporaryDirectory() as tmp:
            with patch.object(insta.InstaDownloader, "download_content", return_value=True) as mock_dl:
                with patch.object(insta, "_restrict_windows_acl", return_value=True):
                    code = insta.main(
                        [
                            "--url",
                            "https://www.instagram.com/reel/AbC123/",
                            "--output",
                            tmp,
                            "--resume",
                        ]
                    )
            self.assertEqual(code, 0)
            mock_dl.assert_called_once_with("https://www.instagram.com/reel/AbC123/")


if __name__ == "__main__":
    unittest.main()
