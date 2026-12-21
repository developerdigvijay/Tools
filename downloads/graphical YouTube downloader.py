import os
import platform
import shutil
import threading
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from kivy.app import App
from kivy.clock import Clock
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.button import Button
from kivy.uix.label import Label
from kivy.uix.popup import Popup
from kivy.uix.textinput import TextInput

try:
    import yt_dlp as youtube_dl
except ImportError:
    youtube_dl = None


def find_ffmpeg():
    executable = shutil.which("ffmpeg")
    if executable:
        return str(Path(executable).resolve())

    script_dir = Path(__file__).resolve().parent
    if platform.system() == "Windows":
        env = os.environ
        candidates = [
            script_dir / "ffmpeg.exe",
            script_dir / "ffmpeg" / "bin" / "ffmpeg.exe",
            Path(env.get("LOCALAPPDATA", "")) / "Microsoft" / "WinGet" / "Links" / "ffmpeg.exe",
            Path(env.get("LOCALAPPDATA", "")) / "Microsoft" / "WinGet" / "Packages",
            Path(env.get("USERPROFILE", "")) / "scoop" / "shims" / "ffmpeg.exe",
            Path(env.get("ProgramData", "C:/ProgramData")) / "chocolatey" / "bin" / "ffmpeg.exe",
            Path("C:/ffmpeg/bin/ffmpeg.exe"),
            Path(env.get("ProgramFiles", "C:/Program Files")) / "ffmpeg" / "bin" / "ffmpeg.exe",
        ]
    elif platform.system() == "Darwin":
        candidates = [
            script_dir / "ffmpeg",
            script_dir / "ffmpeg" / "bin" / "ffmpeg",
            Path("/opt/homebrew/bin/ffmpeg"),
            Path("/usr/local/bin/ffmpeg"),
            Path("/usr/bin/ffmpeg"),
        ]
    else:
        candidates = [
            script_dir / "ffmpeg",
            script_dir / "ffmpeg" / "bin" / "ffmpeg",
            Path("/usr/bin/ffmpeg"),
            Path("/usr/local/bin/ffmpeg"),
            Path("/snap/bin/ffmpeg"),
        ]

    executable_name = "ffmpeg.exe" if platform.system() == "Windows" else "ffmpeg"
    for candidate in candidates:
        if candidate.is_file():
            return str(candidate.resolve())
        if candidate.is_dir():
            matches = candidate.rglob(executable_name)
            for match in matches:
                if match.is_file():
                    return str(match.resolve())
    return None


def ffmpeg_install_instructions():
    if platform.system() == "Windows":
        return "Install FFmpeg with: winget install Gyan.FFmpeg"
    if platform.system() == "Darwin":
        return "Install FFmpeg with: brew install ffmpeg"
    return "Install FFmpeg with your package manager, for example: sudo apt install ffmpeg"


def is_valid_youtube_url(value):
    try:
        parsed = urlsplit(value.strip())
        hostname = (parsed.hostname or "").lower()
        query = parse_qs(parsed.query)
    except ValueError:
        return False

    if parsed.scheme not in ("http", "https"):
        return False
    if not (
        hostname == "youtu.be"
        or hostname == "youtube.com"
        or hostname.endswith(".youtube.com")
    ):
        return False

    path = parsed.path.rstrip("/")
    if hostname == "youtu.be":
        return bool(path.strip("/"))
    if path == "/watch":
        return bool(query.get("v") or query.get("list"))
    if path == "/playlist":
        return bool(query.get("list"))
    if path.startswith("/shorts/"):
        return bool(path[len("/shorts/"):].split("/")[0])
    return bool(query.get("list"))


def friendly_error(error):
    message = str(error).lower()
    if any(term in message for term in ("private", "sign in", "login required")):
        return "This video is private or requires an account."
    if any(term in message for term in ("unavailable", "removed", "not available", "region")):
        return "This video is unavailable or restricted."
    if any(term in message for term in ("network", "connection", "timed out", "http error")):
        return "Network error. Check your internet connection and try again."
    if any(term in message for term in ("permission", "access is denied", "errno 13", "errno 5")):
        return "Permission denied while saving the downloaded video."
    if "ffmpeg" in message:
        return "FFmpeg could not process the video. Check your FFmpeg installation."
    return "The video could not be downloaded. Check the URL and try again."


class VideoDownloaderApp(App):
    def build(self):
        self._download_active = False
        self.layout = BoxLayout(orientation="vertical", padding=10, spacing=10)

        self.url_input = TextInput(
            hint_text="Enter the YouTube URL",
            size_hint_y=None,
            height=40,
            multiline=False,
        )
        self.layout.add_widget(self.url_input)

        self.download_button = Button(
            text="Download Video",
            size_hint_y=None,
            height=40,
        )
        self.download_button.bind(on_press=self.start_download_thread)
        self.layout.add_widget(self.download_button)

        self.status_label = Label(text="", size_hint_y=None, height=40)
        self.layout.add_widget(self.status_label)
        return self.layout

    def show_error(self, message):
        content = BoxLayout(orientation="vertical", padding=10, spacing=10)
        content.add_widget(Label(text=message))
        close_button = Button(text="OK", size_hint_y=None, height=40)
        popup = Popup(
            title="Download error",
            content=content,
            size_hint=(0.85, None),
            height=200,
            auto_dismiss=False,
        )
        close_button.bind(on_press=popup.dismiss)
        content.add_widget(close_button)
        popup.open()

    def start_download_thread(self, instance):
        if self._download_active:
            return

        url = self.url_input.text.strip()
        if not is_valid_youtube_url(url):
            self.status_label.text = "Enter a valid YouTube video or playlist URL."
            self.show_error("Enter a valid YouTube video or playlist URL.")
            return

        if youtube_dl is None:
            message = "yt-dlp is not installed. Install it with: python -m pip install -U yt-dlp"
            self.status_label.text = "Missing download dependency."
            self.show_error(message)
            return

        ffmpeg_path = find_ffmpeg()
        if not ffmpeg_path:
            message = "FFmpeg was not found.\n" + ffmpeg_install_instructions()
            self.status_label.text = "FFmpeg is required to download and merge video."
            self.show_error(message)
            return

        self._download_active = True
        self.download_button.text = "Downloading..."
        self.download_button.disabled = True
        self.status_label.text = "Starting download..."

        thread = threading.Thread(
            target=self.download_video,
            args=(url, ffmpeg_path),
            daemon=True,
        )
        thread.start()

    def download_video(self, url, ffmpeg_path):
        message = "Download completed successfully!"
        is_error = False
        try:
            ydl_opts = {
                "format": "bestvideo[height<=1080]+bestaudio/best",
                "outtmpl": "%(title)s.%(ext)s",
                "ffmpeg_location": str(Path(ffmpeg_path).parent),
                "progress_hooks": [self.update_status],
                "noplaylist": True,
            }

            with youtube_dl.YoutubeDL(ydl_opts) as ydl:
                result = ydl.download([url])
            if result:
                raise youtube_dl.utils.DownloadError("Download failed")
        except youtube_dl.utils.DownloadError as error:
            message = friendly_error(error)
            is_error = True
        except (TimeoutError, ConnectionError):
            message = "Network error. Check your internet connection and try again."
            is_error = True
        except Exception as error:
            message = friendly_error(error)
            is_error = True
        finally:
            Clock.schedule_once(
                lambda dt, result_message=message, failed=is_error:
                    self.finish_download(result_message, failed),
                0,
            )

    def finish_download(self, message, is_error):
        self._download_active = False
        self.status_label.text = message
        self.download_button.text = "Download Video"
        self.download_button.disabled = False
        if is_error:
            self.show_error(message)

    def update_status(self, data):
        if data.get("status") == "downloading":
            percent = (data.get("_percent_str") or "").strip()
            total = data.get("_total_bytes_str") or data.get("_total_bytes_estimate_str") or "unknown size"
            speed = (data.get("_speed_str") or "").strip()
            message = f"Downloading: {percent} of {total} at {speed}"
            Clock.schedule_once(lambda dt: self.set_status_if_active(message), 0)
        elif data.get("status") == "finished":
            Clock.schedule_once(
                lambda dt: self.set_status_if_active("Download finished. Merging files..."),
                0,
            )

    def set_status_if_active(self, message):
        if self._download_active:
            self.status_label.text = message


if __name__ == "__main__":
    VideoDownloaderApp().run()
