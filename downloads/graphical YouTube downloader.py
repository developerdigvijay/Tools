"""Kivy graphical YouTube downloader with folder picker, quality selector, and cancel."""

from __future__ import annotations

import os
import threading
from pathlib import Path

os.environ.setdefault("KIVY_NO_ARGS", "1")

try:
    import yt_dlp as youtube_dl
except ImportError:
    youtube_dl = None

try:
    from .common import (
        QuietLogger,
        ffmpeg_install_instructions,
        find_ffmpeg,
        is_valid_youtube_url,
        normalize_url,
    )
except ImportError:
    from common import (
        QuietLogger,
        ffmpeg_install_instructions,
        find_ffmpeg,
        is_valid_youtube_url,
        normalize_url,
    )

try:
    from kivy.app import App
    from kivy.clock import Clock
    from kivy.uix.boxlayout import BoxLayout
    from kivy.uix.button import Button
    from kivy.uix.filechooser import FileChooserListView
    from kivy.uix.label import Label
    from kivy.uix.popup import Popup
    from kivy.uix.scrollview import ScrollView
    from kivy.uix.spinner import Spinner
    from kivy.uix.textinput import TextInput
except ImportError:
    App = object
    Clock = None
    BoxLayout = None
    Button = None
    FileChooserListView = None
    Label = None
    Popup = None
    ScrollView = None
    Spinner = None
    TextInput = None


SCRIPT_DIR = Path(__file__).resolve().parent
QUALITY_CHOICES = ("Best", "1080p", "720p", "480p", "Audio MP3")


class DownloadCancelled(Exception):
    """Raised inside the yt-dlp progress hook when the user cancels."""


def quality_format(choice: str) -> str:
    formats = {
        "Best": "bestvideo+bestaudio/best",
        "1080p": "bestvideo[height<=1080]+bestaudio/best[height<=1080]",
        "720p": "bestvideo[height<=720]+bestaudio/best[height<=720]",
        "480p": "bestvideo[height<=480]+bestaudio/best[height<=480]",
        "Audio MP3": "bestaudio/best",
    }
    return formats.get(choice, formats["1080p"])


def build_ydl_opts(
    output_dir: Path,
    ffmpeg_path: str,
    quality: str,
    progress_hook,
    logger: QuietLogger,
) -> dict:
    is_audio = quality == "Audio MP3"
    template_name = "%(title)s.%(ext)s" if is_audio else "%(title)s%(height& [{}p]|)s.%(ext)s"
    opts: dict = {
        "format": quality_format(quality),
        "outtmpl": str(output_dir / template_name),
        "ffmpeg_location": ffmpeg_path,
        "progress_hooks": [progress_hook],
        "noplaylist": True,
        "windowsfilenames": True,
        "trim_file_name": 180,
        "logger": logger,
    }
    if is_audio:
        opts["postprocessors"] = [
            {
                "key": "FFmpegExtractAudio",
                "preferredcodec": "mp3",
                "preferredquality": "192",
            }
        ]
    return opts


def friendly_error(error: object) -> str:
    message = str(error).lower()
    if "cancelled" in message:
        return "Download cancelled."
    if any(term in message for term in ("private", "sign in", "login required")):
        return "This video is private or requires an account."
    if any(term in message for term in ("unavailable", "removed", "not available", "region")):
        return "This video is unavailable or restricted."
    if any(term in message for term in ("network", "connection", "timed out", "http error")):
        return "Network error. Check your internet connection and try again."
    if any(term in message for term in ("permission", "access is denied", "errno 13", "errno 5")):
        return "Permission denied while saving the downloaded file."
    if "ffmpeg" in message:
        return "FFmpeg could not process the media. Check your FFmpeg installation."
    return "The video could not be downloaded. Check the URL and try again."


class VideoDownloaderApp(App):
    def build(self):
        self._download_active = False
        self._cancel_event = threading.Event()
        self.layout = BoxLayout(orientation="vertical", padding=10, spacing=10)

        self.url_input = TextInput(
            hint_text="Enter the YouTube URL",
            size_hint_y=None,
            height=40,
            multiline=False,
        )
        self.layout.add_widget(self.url_input)

        folder_row = BoxLayout(orientation="horizontal", spacing=8, size_hint_y=None, height=40)
        self.output_input = TextInput(
            text=str(SCRIPT_DIR),
            hint_text="Output folder",
            multiline=False,
        )
        self.browse_button = Button(text="Browse...", size_hint_x=None, width=110)
        self.browse_button.bind(on_press=self.open_folder_picker)
        folder_row.add_widget(self.output_input)
        folder_row.add_widget(self.browse_button)
        self.layout.add_widget(folder_row)

        self.quality_spinner = Spinner(
            text="1080p",
            values=QUALITY_CHOICES,
            size_hint_y=None,
            height=40,
        )
        self.layout.add_widget(self.quality_spinner)

        action_row = BoxLayout(orientation="horizontal", spacing=8, size_hint_y=None, height=40)
        self.download_button = Button(text="Download")
        self.download_button.bind(on_press=self.start_download_thread)
        self.cancel_button = Button(text="Cancel", size_hint_x=None, width=110, disabled=True)
        self.cancel_button.bind(on_press=self.cancel_download)
        action_row.add_widget(self.download_button)
        action_row.add_widget(self.cancel_button)
        self.layout.add_widget(action_row)

        self.status_label = Label(
            text="",
            size_hint_y=None,
            height=48,
            halign="left",
            valign="middle",
        )
        self.status_label.bind(
            width=lambda instance, value: setattr(instance, "text_size", (value, None))
        )
        self.layout.add_widget(self.status_label)
        return self.layout

    def open_folder_picker(self, _instance) -> None:
        current = Path(self.output_input.text.strip() or str(SCRIPT_DIR)).expanduser()
        start_dir = str(current if current.is_dir() else SCRIPT_DIR)
        chooser = FileChooserListView(path=start_dir, dirselect=True)

        content = BoxLayout(orientation="vertical", padding=10, spacing=10)
        content.add_widget(chooser)
        buttons = BoxLayout(orientation="horizontal", spacing=8, size_hint_y=None, height=40)
        select_button = Button(text="Select Folder")
        close_button = Button(text="Cancel")
        buttons.add_widget(select_button)
        buttons.add_widget(close_button)
        content.add_widget(buttons)

        popup = Popup(
            title="Select output folder",
            content=content,
            size_hint=(0.9, 0.8),
            auto_dismiss=False,
        )

        def confirm(_btn):
            if chooser.selection:
                chosen = Path(chooser.selection[0])
                self.output_input.text = str(chosen if chosen.is_dir() else chosen.parent)
            else:
                self.output_input.text = str(Path(chooser.path))
            popup.dismiss()

        select_button.bind(on_press=confirm)
        close_button.bind(on_press=popup.dismiss)
        popup.open()

    def show_error(self, message: str) -> None:
        content = BoxLayout(orientation="vertical", padding=10, spacing=10)
        message_label = Label(
            text=message,
            halign="left",
            valign="middle",
            size_hint_y=None,
        )
        message_label.bind(
            width=lambda instance, value: setattr(instance, "text_size", (value, None)),
            texture_size=lambda instance, size: setattr(instance, "height", max(40, size[1])),
        )
        scroll = ScrollView(size_hint=(1, 1))
        scroll.add_widget(message_label)
        content.add_widget(scroll)

        close_button = Button(text="OK", size_hint_y=None, height=40)
        popup = Popup(
            title="Download error",
            content=content,
            size_hint=(0.85, None),
            height=240,
            auto_dismiss=False,
        )
        close_button.bind(on_press=popup.dismiss)
        content.add_widget(close_button)
        popup.open()

    def cancel_download(self, _instance) -> None:
        if not self._download_active:
            return
        self._cancel_event.set()
        self.cancel_button.disabled = True
        self.status_label.text = "Cancelling download..."

    def start_download_thread(self, _instance) -> None:
        if self._download_active:
            return

        url = normalize_url(self.url_input.text)
        if not url or not is_valid_youtube_url(url):
            message = "Enter a valid YouTube video or playlist URL."
            self.status_label.text = message
            self.show_error(message)
            return

        if youtube_dl is None:
            message = "yt-dlp is not installed. Install it with: python -m pip install -U yt-dlp"
            self.status_label.text = "Missing download dependency."
            self.show_error(message)
            return

        ffmpeg_path = find_ffmpeg(SCRIPT_DIR)
        if not ffmpeg_path:
            message = "FFmpeg was not found.\n" + ffmpeg_install_instructions()
            self.status_label.text = "FFmpeg is required to download and merge media."
            self.show_error(message)
            return

        output_text = self.output_input.text.strip()
        output_dir = Path(output_text).expanduser().resolve() if output_text else SCRIPT_DIR
        try:
            output_dir.mkdir(parents=True, exist_ok=True)
        except OSError:
            message = f"Could not create output folder: {output_dir}"
            self.status_label.text = message
            self.show_error(message)
            return

        quality = self.quality_spinner.text or "1080p"
        self._cancel_event.clear()
        self._download_active = True
        self.download_button.text = "Downloading..."
        self.download_button.disabled = True
        self.browse_button.disabled = True
        self.quality_spinner.disabled = True
        self.cancel_button.disabled = False
        self.status_label.text = "Starting download..."

        thread = threading.Thread(
            target=self.download_video,
            args=(url, ffmpeg_path, output_dir, quality),
            daemon=True,
        )
        thread.start()

    def download_video(self, url: str, ffmpeg_path: str, output_dir: Path, quality: str) -> None:
        message = "Download completed successfully!"
        is_error = False
        logger = QuietLogger()
        try:
            ydl_opts = build_ydl_opts(
                output_dir=output_dir,
                ffmpeg_path=ffmpeg_path,
                quality=quality,
                progress_hook=self.update_status,
                logger=logger,
            )
            with youtube_dl.YoutubeDL(ydl_opts) as ydl:
                result = ydl.download([url])
            if result:
                raise youtube_dl.utils.DownloadError(logger.last_error or "Download failed")
        except DownloadCancelled:
            message = "Download cancelled."
            is_error = False
        except youtube_dl.utils.DownloadError as error:
            message = friendly_error(logger.last_error or error)
            is_error = True
        except (TimeoutError, ConnectionError):
            message = "Network error. Check your internet connection and try again."
            is_error = True
        except Exception as error:
            message = friendly_error(logger.last_error or error)
            is_error = True
        finally:
            Clock.schedule_once(
                lambda _dt, result_message=message, failed=is_error: self.finish_download(
                    result_message, failed
                ),
                0,
            )

    def finish_download(self, message: str, is_error: bool) -> None:
        self._download_active = False
        self._cancel_event.clear()
        self.status_label.text = message
        self.download_button.text = "Download"
        self.download_button.disabled = False
        self.browse_button.disabled = False
        self.quality_spinner.disabled = False
        self.cancel_button.disabled = True
        if is_error:
            self.show_error(message)

    def update_status(self, data: dict) -> None:
        if self._cancel_event.is_set():
            raise DownloadCancelled("Download cancelled.")
        if data.get("status") == "downloading":
            percent = (data.get("_percent_str") or "").strip()
            total = (
                data.get("_total_bytes_str")
                or data.get("_total_bytes_estimate_str")
                or "unknown size"
            )
            speed = (data.get("_speed_str") or "").strip()
            message = f"Downloading: {percent} of {total} at {speed}"
            Clock.schedule_once(lambda _dt, msg=message: self.set_status_if_active(msg), 0)
        elif data.get("status") == "finished":
            Clock.schedule_once(
                lambda _dt: self.set_status_if_active("Download finished. Processing files..."),
                0,
            )

    def set_status_if_active(self, message: str) -> None:
        if self._download_active:
            self.status_label.text = message


if __name__ == "__main__":
    if BoxLayout is None:
        raise SystemExit("Kivy is not installed. Install it with: python -m pip install kivy")
    VideoDownloaderApp().run()
