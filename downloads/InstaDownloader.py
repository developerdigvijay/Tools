"""Download Instagram Reels with Instaloader and streamed HTTP downloads."""

import getpass
import os
import platform
import re
import sys
import time
from pathlib import Path
from urllib.parse import urlparse

try:
    import instaloader
    import requests
except ImportError as error:
    requirements = Path(__file__).resolve().with_name("requirements.txt")
    print(f"Missing dependency: {error.name}. Install requirements with:")
    print(f'python -m pip install -r "{requirements}"')
    sys.exit(1)


def get_session_directory():
    if platform.system() == "Windows":
        root = Path(os.environ.get("LOCALAPPDATA") or Path.home() / "AppData" / "Local")
    elif platform.system() == "Darwin":
        root = Path.home() / "Library" / "Application Support"
    else:
        root = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config")
    return root / "reels-downloader" / "sessions"


def validate_reel_url(url):
    try:
        parsed = urlparse(url.strip())
    except ValueError:
        return None

    host = (parsed.hostname or "").lower()
    if parsed.scheme not in ("http", "https"):
        return None
    if host != "instagram.com" and not host.endswith(".instagram.com"):
        return None

    parts = [part for part in parsed.path.split("/") if part]
    if len(parts) < 2 or parts[0].lower() not in ("reel", "reels"):
        return None
    shortcode = parts[1]
    if not re.fullmatch(r"[A-Za-z0-9_-]+", shortcode):
        return None
    return shortcode


def format_bytes(value):
    size = float(value)
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if size < 1024 or unit == "TB":
            return f"{size:.1f} {unit}"
        size /= 1024
    return f"{size:.1f} TB"


def response_status(error):
    response = getattr(error, "response", None)
    return getattr(response, "status_code", None) or getattr(error, "status_code", None)


class InstaDownloader:
    def __init__(self):
        self.loader = instaloader.Instaloader(
            download_videos=False,
            download_video_thumbnails=False,
            download_geotags=False,
            download_comments=False,
            save_metadata=False,
            compress_json=False,
            max_connection_attempts=1,
            request_timeout=30,
            sleep=False,
            quiet=True,
            download_pictures=False,
        )
        self.session_dir = get_session_directory()
        self.username = None
        self.authenticated = False
        try:
            self.session_dir.mkdir(parents=True, exist_ok=True, mode=0o700)
            if not self._restrict_permissions(self.session_dir, directory=True):
                self.session_dir = None
                print("Private session storage is unavailable; public Reels can still be tried.")
        except OSError:
            self.session_dir = None
            print("Warning: Private session storage is unavailable; public Reels can still be tried.")
        self.validate_saved_session_files()

    @staticmethod
    def _restrict_permissions(path, directory=False):
        if os.name == "nt":
            return True
        try:
            os.chmod(path, 0o700 if directory else 0o600)
            return True
        except OSError:
            print(f"Warning: Could not restrict permissions for {path}.")
            return False

    def validate_saved_session_files(self):
        if self.session_dir is None:
            return
        for session_file in self.session_dir.glob("instagram_session_*.session"):
            try:
                if not session_file.is_file() or session_file.stat().st_size == 0:
                    print(f"Saved session file is empty or invalid: {session_file.name}")
                    continue
                with session_file.open("rb"):
                    pass
                if not self._restrict_permissions(session_file):
                    continue
                username = session_file.stem.replace("instagram_session_", "", 1)
                print(f"Saved session found: {username}")
            except OSError:
                print(f"Saved session file cannot be read: {session_file.name}")

    @staticmethod
    def _safe_username(username):
        return re.sub(r"[^A-Za-z0-9._-]", "_", username)

    def _session_path(self, username):
        if self.session_dir is None:
            raise OSError("Private session storage is unavailable.")
        return self.session_dir / f"instagram_session_{self._safe_username(username)}.session"

    def _legacy_session_paths(self, username):
        file_name = f"instagram_session_{self._safe_username(username)}.txt"
        locations = {
            Path.cwd() / file_name,
            Path(__file__).resolve().parent / file_name,
        }
        return [location for location in locations if location.is_file()]

    def _test_saved_session(self, username):
        new_session = self._session_path(username) if self.session_dir else None
        candidates = (
            ([new_session] if new_session.is_file() else [])
            if new_session
            else []
        ) + self._legacy_session_paths(username)
        for session_file in candidates:
            try:
                if not self._restrict_permissions(session_file):
                    continue
                self.loader.load_session_from_file(username, str(session_file))
                logged_in_as = self.loader.context.test_login()
                if not logged_in_as or logged_in_as.lower() != username.lower():
                    print("The saved Instagram session has expired or is no longer valid.")
                    continue

                self.username = username
                self.authenticated = True
                if session_file != new_session:
                    if self.session_dir:
                        try:
                            self._save_session()
                        except OSError:
                            print("Could not move the saved session to private config storage.")
                        else:
                            try:
                                session_file.unlink()
                            except OSError:
                                print("The old session file could not be removed; delete it manually when safe.")
                    else:
                        print("Using the existing session without moving it to private config storage.")
                else:
                    if not self._restrict_permissions(session_file):
                        return False
                print(f"Reusing saved session for {username}.")
                return True
            except (OSError, ValueError, instaloader.exceptions.InstaloaderException) as error:
                print(f"Could not validate the saved session: {self.actionable_error(error)}")
                if isinstance(error, instaloader.exceptions.TooManyRequestsException):
                    return None
                if isinstance(error, instaloader.exceptions.ConnectionException):
                    return None
                continue
        return False

    def _save_session(self):
        session_file = self._session_path(self.username)
        self.loader.save_session_to_file(str(session_file))
        if not self._restrict_permissions(session_file):
            try:
                session_file.unlink()
            except OSError:
                print(f"Warning: Remove the unsecured session file manually: {session_file}")
            raise OSError("Session file permissions could not be restricted.")

    def login(self):
        try:
            username = input("Instagram username (press Enter to cancel): ").strip()
        except EOFError:
            return False
        if not username:
            return False

        saved_session = self._test_saved_session(username)
        if saved_session is True:
            return True
        if saved_session is None:
            return False

        print("Sign in only if you are authorized to access this Reel.")
        try:
            password = getpass.getpass("Instagram password (input hidden): ")
        except EOFError:
            return False
        if not password:
            print("No password entered; continuing without login.")
            return False

        try:
            self.loader.login(username, password)
        except instaloader.exceptions.TwoFactorAuthRequiredException:
            try:
                code = input("Enter the two-factor authentication code: ").strip()
            except EOFError:
                return False
            if not code:
                print("No two-factor code entered. Complete verification and try again.")
                return False
            try:
                self.loader.two_factor_login(code)
            except instaloader.exceptions.InstaloaderException as error:
                print(self.actionable_error(error))
                return False
        except instaloader.exceptions.LoginException as error:
            print(self.actionable_error(error))
            return False
        except instaloader.exceptions.InstaloaderException as error:
            print(self.actionable_error(error))
            return False

        self.username = username
        self.authenticated = True
        try:
            self._save_session()
        except OSError:
            print("Login succeeded, but the session could not be saved securely.")
        else:
            print(f"Login successful. Session saved in your private config folder.")
        return True

    def actionable_error(self, error):
        status = response_status(error)
        message = str(error).lower()

        if (
            status == 429
            or isinstance(error, instaloader.exceptions.TooManyRequestsException)
            or "429" in message
            or "rate limit" in message
            or "rate limited" in message
            or "too many requests" in message
        ):
            return "Instagram is rate-limiting requests (HTTP 429). Stop retries and wait before trying again."
        if any(term in message for term in ("checkpoint", "challenge", "two-factor")):
            return (
                "Instagram requires a security check. Complete the checkpoint in the official Instagram "
                "app or website, then try again."
            )
        if isinstance(error, instaloader.exceptions.PrivateProfileNotFollowedException):
            return "This Reel is private. Sign in with an account that is allowed to view it."
        if isinstance(error, instaloader.exceptions.QueryReturnedNotFoundException):
            return "Reel not found. Check the URL; it may have been removed or made unavailable."
        if status == 404:
            return "Reel not found or unavailable. Check the URL and try again."
        if isinstance(error, requests.Timeout) or "timed out" in message or "timeout" in message:
            return "The request timed out. Check your connection and try again later."
        if isinstance(error, requests.ConnectionError):
            return "Network connection failed. Check your internet connection and try again."
        if status == 401 or any(term in message for term in ("session expired", "not logged in", "login required")):
            return "Instagram returned HTTP 401 or requires login. The session may be expired; sign in again if authorized."
        if status == 403:
            return "Instagram returned HTTP 403. Access is denied; the Reel may be private or restricted."
        return "Instagram could not provide this Reel. Check the link, account access, and try again later."

    def fetch_post(self, shortcode):
        try:
            return instaloader.Post.from_shortcode(self.loader.context, shortcode)
        except instaloader.exceptions.LoginRequiredException:
            if self.authenticated:
                print("The saved Instagram session appears to have expired.")
                self.authenticated = False
                self.username = None
            if not self.login():
                raise
            return instaloader.Post.from_shortcode(self.loader.context, shortcode)
        except instaloader.exceptions.PrivateProfileNotFollowedException:
            if self.authenticated or not self.login():
                raise
            return instaloader.Post.from_shortcode(self.loader.context, shortcode)

    @staticmethod
    def make_output_path(post, shortcode):
        caption = (getattr(post, "caption", None) or "").splitlines()
        title = caption[0] if caption else ""
        title = re.sub(r"[^\w.-]+", "-", title, flags=re.UNICODE).strip("-.")[:60]
        stem = f"{title}-{shortcode}" if title else f"instagram_reel_{shortcode}"
        stem = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", stem).strip(" .")
        base_path = Path.cwd() / f"{stem}.mp4"
        candidate = base_path
        index = 1
        while candidate.exists():
            candidate = base_path.with_name(f"{base_path.stem} ({index}){base_path.suffix}")
            index += 1
        return candidate

    @staticmethod
    def _show_progress(downloaded, total, started, last_update, force=False):
        now = time.monotonic()
        if not force and now - last_update < 0.15:
            return last_update

        elapsed = max(now - started, 0.001)
        speed = downloaded / elapsed
        if total > 0:
            percent = min(100.0, downloaded * 100.0 / total)
            eta = max(0, int((total - downloaded) / speed)) if speed else 0
            filled = int(percent * 24 / 100)
            bar = "#" * filled + "-" * (24 - filled)
            message = (
                f"\r[{bar}] {percent:5.1f}% | {format_bytes(downloaded)} / "
                f"{format_bytes(total)} | {format_bytes(speed)}/s | ETA {eta}s"
            )
        else:
            filled = min(24, int(downloaded / (1024 * 1024)))
            bar = "#" * filled + "-" * (24 - filled)
            message = (
                f"\r[{bar}] Downloaded {format_bytes(downloaded)} | "
                f"{format_bytes(speed)}/s | total size/ETA unknown"
            )
        print(message, end="", flush=True)
        return now

    def download_video(self, post, shortcode):
        if not getattr(post, "is_video", False):
            raise ValueError("This Reel does not contain a downloadable video.")
        video_url = getattr(post, "video_url", None)
        if not video_url:
            raise ValueError("Instagram did not provide a video URL for this Reel.")

        output_path = self.make_output_path(post, shortcode)
        partial_path = output_path.with_suffix(output_path.suffix + ".part")
        downloaded = 0
        total = 0
        started = time.monotonic()
        last_update = 0.0
        displayed_progress = False

        try:
            with requests.get(video_url, stream=True, timeout=(15, 60)) as response:
                status = response.status_code
                if status >= 400:
                    response.raise_for_status()
                try:
                    total = int(response.headers.get("Content-Length", "0"))
                except (TypeError, ValueError):
                    total = 0

                with partial_path.open("wb") as output_file:
                    for chunk in response.iter_content(chunk_size=64 * 1024):
                        if not chunk:
                            continue
                        output_file.write(chunk)
                        downloaded += len(chunk)
                        last_update = self._show_progress(
                            downloaded, total, started, last_update
                        )
                        displayed_progress = True

            if downloaded == 0:
                raise OSError("The response did not contain any video data.")
            partial_path.replace(output_path)
            self._show_progress(downloaded, total, started, last_update, force=True)
            displayed_progress = True
            print(f"\nSaved Reel: {output_path} ({format_bytes(downloaded)})")
            return output_path
        except requests.HTTPError:
            raise
        finally:
            if displayed_progress:
                print()
            if partial_path.exists():
                try:
                    partial_path.unlink()
                except OSError:
                    print(f"Warning: Could not remove incomplete file: {partial_path}")

    def download_content(self, url):
        shortcode = validate_reel_url(url)
        if not shortcode:
            print("Invalid Reel URL. Use an Instagram /reel/ or /reels/ link.")
            return False

        try:
            print("Checking Reel access...")
            post = self.fetch_post(shortcode)
            saved_path = self.download_video(post, shortcode)
            return saved_path is not None
        except instaloader.exceptions.InstaloaderException as error:
            print(self.actionable_error(error))
        except requests.HTTPError as error:
            status = response_status(error)
            if status == 429:
                print(self.actionable_error(error))
            elif status in (401, 403):
                if self.authenticated:
                    print("The saved session may have expired. Sign in again if you are authorized.")
                else:
                    print(f"Instagram requires authentication or denied access (HTTP {status}).")
                self.authenticated = False
                self.username = None
                if self.login():
                    try:
                        post = self.fetch_post(shortcode)
                        self.download_video(post, shortcode)
                        return True
                    except (
                        instaloader.exceptions.InstaloaderException,
                        requests.RequestException,
                        OSError,
                        ValueError,
                        TypeError,
                    ) as retry_error:
                        print(self.actionable_error(retry_error))
            else:
                print(self.actionable_error(error))
        except requests.RequestException as error:
            print(self.actionable_error(error))
        except PermissionError:
            print(f"Permission denied writing to the current folder: {Path.cwd()}")
        except OSError as error:
            print(f"Could not save the Reel: {error}")
        except ValueError as error:
            print(str(error))
        except (AttributeError, TypeError):
            print("Instagram's Reel response changed or is incomplete. Update Instaloader and try again later.")
        return False


def main():
    print("Instagram Reels downloader")
    print("Use this only for Reels you own or have permission to save.")
    downloader = InstaDownloader()

    while True:
        try:
            url = input("\nPaste a Reel URL (/reel/ or /reels/) or 'q' to quit: ").strip()
        except EOFError:
            print("\nGoodbye.")
            return

        if url.lower() == "q":
            print("Goodbye.")
            return
        downloader.download_content(url)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\nDownload cancelled.")
