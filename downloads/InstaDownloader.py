"""Download Instagram Reels with Instaloader and streamed HTTP downloads."""

from __future__ import annotations

import argparse
import csv
import getpass
import io
import os
import platform
import re
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from urllib.parse import urlparse

try:
    from .common import sanitize_filename
except ImportError:
    from common import sanitize_filename

try:
    import instaloader
    import requests
except ImportError as error:
    requirements = Path(__file__).resolve().with_name("requirements.txt")
    print(f"Missing dependency: {error.name}. Install requirements with:", file=sys.stderr)
    print(f'python -m pip install -r "{requirements}"', file=sys.stderr)
    sys.exit(1)


CONTENT_RANGE_RE = re.compile(r"^bytes\s+(\d+)-(\d+)/(\d+|\*)$", re.IGNORECASE)
UNSATISFIED_RANGE_RE = re.compile(r"^bytes\s+\*/(\d+)$", re.IGNORECASE)


def get_session_directory() -> Path:
    if platform.system() == "Windows":
        root = Path(os.environ.get("LOCALAPPDATA") or Path.home() / "AppData" / "Local")
    elif platform.system() == "Darwin":
        root = Path.home() / "Library" / "Application Support"
    else:
        root = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config")
    return root / "reels-downloader" / "sessions"


def _is_under_user_profile(path: Path) -> bool:
    try:
        resolved = path.resolve()
    except OSError:
        return False
    roots = [Path.home()]
    local_app_data = os.environ.get("LOCALAPPDATA")
    if local_app_data:
        roots.append(Path(local_app_data))
    for root in roots:
        try:
            resolved.relative_to(root.resolve())
            return True
        except (OSError, ValueError):
            continue
    return False


def _current_windows_sid() -> str | None:
    whoami = shutil.which("whoami")
    if not whoami:
        return None
    try:
        result = subprocess.run(
            [whoami, "/user", "/fo", "csv", "/nh"],
            capture_output=True,
            text=True,
            timeout=10,
            check=False,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    if result.returncode != 0 or not result.stdout.strip():
        return None
    try:
        rows = list(csv.reader(io.StringIO(result.stdout.strip())))
    except csv.Error:
        return None
    if not rows or len(rows[0]) < 2:
        return None
    sid = rows[0][1].strip()
    return sid if sid.startswith("S-1-") else None


def _restrict_windows_acl(path: Path, directory: bool = False) -> bool:
    icacls = shutil.which("icacls")
    sid = _current_windows_sid()
    if not icacls or not sid:
        return False
    grant_suffix = ":(OI)(CI)F" if directory else ":F"
    command = [
        icacls,
        str(path),
        "/inheritance:r",
        "/grant:r",
        f"*{sid}{grant_suffix}",
        f"*S-1-5-18{grant_suffix}",
    ]
    try:
        result = subprocess.run(
            command,
            capture_output=True,
            text=True,
            timeout=10,
            check=False,
        )
    except (OSError, subprocess.SubprocessError):
        return False
    return result.returncode == 0


def validate_reel_url(url: str) -> str | None:
    try:
        parsed = urlparse((url or "").strip())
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


def format_bytes(value: float) -> str:
    size = float(value)
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if size < 1024 or unit == "TB":
            return f"{size:.1f} {unit}"
        size /= 1024
    return f"{size:.1f} TB"


def response_status(error: object) -> int | None:
    response = getattr(error, "response", None)
    return getattr(response, "status_code", None) or getattr(error, "status_code", None)


def commit_non_overwriting(partial_path: Path, base_path: Path) -> Path:
    """Atomically move partial_path to an unused filename without overwriting existing files."""
    index = 0
    while True:
        candidate = (
            base_path
            if index == 0
            else base_path.with_name(f"{base_path.stem} ({index}){base_path.suffix}")
        )
        try:
            os.link(partial_path, candidate)
            partial_path.unlink(missing_ok=True)
            return candidate
        except FileExistsError:
            index += 1
            continue
        except OSError:
            # Fallback for filesystems that do not support hard links (e.g. FAT32/exFAT).
            try:
                with partial_path.open("rb") as src, candidate.open("xb") as dst:
                    try:
                        shutil.copyfileobj(src, dst)
                        dst.flush()
                    except BaseException:
                        dst.close()
                        candidate.unlink(missing_ok=True)
                        raise
            except FileExistsError:
                index += 1
                continue
            partial_path.unlink(missing_ok=True)
            return candidate


def _parse_content_range(header: str) -> tuple[int, int, int | None] | None:
    match = CONTENT_RANGE_RE.match((header or "").strip())
    if not match:
        return None
    start = int(match.group(1))
    end = int(match.group(2))
    total = None if match.group(3) == "*" else int(match.group(3))
    return start, end, total


def _parse_unsatisfied_total(header: str) -> int | None:
    match = UNSATISFIED_RANGE_RE.match((header or "").strip())
    return int(match.group(1)) if match else None


class InstaDownloader:
    def __init__(self, output_dir: Path | None = None, resume: bool = False):
        self.output_dir = (output_dir or Path.cwd()).expanduser().resolve()
        self.resume = bool(resume)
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
        self.session_dir: Path | None = get_session_directory()
        self.acl_verified = False
        self.username: str | None = None
        self.authenticated = False
        try:
            self.session_dir.mkdir(parents=True, exist_ok=True, mode=0o700)
            if self._restrict_permissions(self.session_dir, directory=True):
                self.acl_verified = True
            elif os.name == "nt" and _is_under_user_profile(self.session_dir):
                print(
                    f"Warning: Could not tighten Windows ACLs for {self.session_dir}; "
                    "relying on default user-profile permissions."
                )
            else:
                self.session_dir = None
                print("Private session storage is unavailable; public Reels can still be tried.")
        except OSError:
            self.session_dir = None
            print("Warning: Private session storage is unavailable; public Reels can still be tried.")
        self.validate_saved_session_files()

    @staticmethod
    def _restrict_permissions(path: Path, directory: bool = False) -> bool:
        if os.name == "nt":
            return _restrict_windows_acl(path, directory=directory)
        try:
            os.chmod(path, 0o700 if directory else 0o600)
            return True
        except OSError:
            print(f"Warning: Could not restrict permissions for {path}.")
            return False

    def validate_saved_session_files(self) -> None:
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
                    if not (os.name == "nt" and _is_under_user_profile(session_file)):
                        continue
                    print(
                        f"Warning: Windows ACLs could not be tightened for {session_file.name}; "
                        "relying on default user-profile permissions."
                    )
                username = session_file.stem.replace("instagram_session_", "", 1)
                print(f"Saved session found: {username}")
            except OSError:
                print(f"Saved session file cannot be read: {session_file.name}")

    @staticmethod
    def _safe_username(username: str) -> str:
        return re.sub(r"[^A-Za-z0-9._-]", "_", username)

    def _session_path(self, username: str) -> Path:
        if self.session_dir is None:
            raise OSError("Private session storage is unavailable.")
        return self.session_dir / f"instagram_session_{self._safe_username(username)}.session"

    def _legacy_session_paths(self, username: str) -> list[Path]:
        file_name = f"instagram_session_{self._safe_username(username)}.txt"
        locations = {
            Path.cwd() / file_name,
            Path(__file__).resolve().parent / file_name,
        }
        return [location for location in locations if location.is_file()]

    def _test_saved_session(self, username: str) -> bool | None:
        new_session = self._session_path(username) if self.session_dir else None
        candidates = (
            ([new_session] if new_session.is_file() else [])
            if new_session
            else []
        ) + self._legacy_session_paths(username)
        for session_file in candidates:
            try:
                restricted = self._restrict_permissions(session_file)
                if not restricted and not (os.name == "nt" and _is_under_user_profile(session_file)):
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
                elif not restricted:
                    print(
                        f"Warning: Windows ACLs could not be tightened for {session_file.name}; "
                        "relying on default user-profile permissions."
                    )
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

    def _save_session(self) -> None:
        if self.username is None:
            raise OSError("No active username for session storage.")
        session_file = self._session_path(self.username)
        self.loader.save_session_to_file(str(session_file))
        if self._restrict_permissions(session_file):
            return
        if os.name == "nt" and _is_under_user_profile(session_file):
            print(
                f"Warning: Windows ACLs could not be tightened for {session_file.name}; "
                "relying on default user-profile permissions."
            )
            return
        try:
            session_file.unlink()
        except OSError:
            print(f"Warning: Remove the unsecured session file manually: {session_file}")
        raise OSError("Session file permissions could not be restricted.")

    def login(self) -> bool:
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
            print("Login successful. Session saved in your private config folder.")
        return True

    def actionable_error(self, error: object) -> str:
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

    def fetch_post(self, shortcode: str):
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

    def make_output_path(self, post, shortcode: str, output_dir: Path | None = None) -> Path:
        target_dir = (output_dir or self.output_dir).expanduser().resolve()
        caption = (getattr(post, "caption", None) or "").splitlines()
        raw_title = caption[0] if caption else ""
        title = re.sub(r"[^\w.-]+", "-", raw_title, flags=re.UNICODE).strip("-.")[:60]
        raw_stem = f"{title}-{shortcode}" if title else f"instagram_reel_{shortcode}"
        stem = sanitize_filename(
            raw_stem,
            fallback=f"instagram_reel_{sanitize_filename(shortcode, fallback='reel', replacement='_', max_length=64)}",
            replacement="_",
            max_length=120,
        )
        return target_dir / f"{stem}.mp4"

    def _partial_path(self, shortcode: str, output_dir: Path) -> Path:
        safe_code = sanitize_filename(shortcode, fallback="reel", replacement="_", max_length=64)
        if self.resume:
            return output_dir / f"instagram_reel_{safe_code}.mp4.part"
        fd, name = tempfile.mkstemp(dir=output_dir, prefix=f".{safe_code}_", suffix=".part")
        os.close(fd)
        return Path(name)

    @staticmethod
    def _show_progress(downloaded: int, total: int, started: float, last_update: float, force: bool = False) -> float:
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

    def download_video(self, post, shortcode: str) -> Path:
        if not getattr(post, "is_video", False):
            raise ValueError("This Reel does not contain a downloadable video.")
        video_url = getattr(post, "video_url", None)
        if not video_url:
            raise ValueError("Instagram did not provide a video URL for this Reel.")

        self.output_dir.mkdir(parents=True, exist_ok=True)
        base_output_path = self.make_output_path(post, shortcode, self.output_dir)
        partial_path = self._partial_path(shortcode, self.output_dir)
        existing_bytes = partial_path.stat().st_size if (self.resume and partial_path.is_file()) else 0
        headers = {"Range": f"bytes={existing_bytes}-"} if existing_bytes > 0 else {}
        downloaded = existing_bytes
        total = 0
        started = time.monotonic()
        last_update = 0.0
        displayed_progress = False
        keep_partial = self.resume

        try:
            with requests.get(video_url, headers=headers, stream=True, timeout=(15, 60)) as response:
                status = response.status_code
                if status == 416 and existing_bytes > 0:
                    unsatisfied_total = _parse_unsatisfied_total(response.headers.get("Content-Range", ""))
                    if unsatisfied_total == existing_bytes:
                        saved_path = commit_non_overwriting(partial_path, base_output_path)
                        keep_partial = False
                        print(f"Resumed Reel already complete: {saved_path} ({format_bytes(existing_bytes)})")
                        return saved_path
                    keep_partial = False
                    raise ValueError("Saved partial file does not match the remote Reel. Retry without --resume.")

                if status >= 400:
                    if status in (400, 404, 410):
                        keep_partial = False
                    response.raise_for_status()

                mode = "wb"
                if status == 206 and existing_bytes > 0:
                    content_range = _parse_content_range(response.headers.get("Content-Range", ""))
                    if content_range and content_range[0] == existing_bytes:
                        mode = "ab"
                        total = content_range[2] or 0
                        print(f"Resuming from {format_bytes(existing_bytes)}...")
                    else:
                        downloaded = 0
                        total = 0
                else:
                    downloaded = 0
                    try:
                        total = int(response.headers.get("Content-Length", "0"))
                    except (TypeError, ValueError):
                        total = 0

                if not total:
                    try:
                        chunk_len = int(response.headers.get("Content-Length", "0"))
                        if chunk_len > 0:
                            total = downloaded + chunk_len
                    except (TypeError, ValueError):
                        total = 0

                with partial_path.open(mode) as output_file:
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
                keep_partial = False
                raise OSError("The response did not contain any video data.")
            saved_path = commit_non_overwriting(partial_path, base_output_path)
            keep_partial = False
            self._show_progress(downloaded, total, started, last_update, force=True)
            displayed_progress = True
            print(f"\nSaved Reel: {saved_path} ({format_bytes(downloaded)})")
            return saved_path
        except KeyboardInterrupt:
            if keep_partial and partial_path.exists():
                print(f"\nPaused partial download at {partial_path}. Rerun with --resume to continue.")
            raise
        except requests.HTTPError as error:
            status = response_status(error)
            if status not in (429, 500, 502, 503, 504):
                keep_partial = False
            raise
        except requests.RequestException:
            if keep_partial and partial_path.exists():
                print(f"\nKept partial download at {partial_path}. Rerun with --resume to continue.")
            raise
        finally:
            if displayed_progress:
                print()
            if not keep_partial and partial_path.exists():
                try:
                    partial_path.unlink()
                except OSError:
                    print(f"Warning: Could not remove incomplete file: {partial_path}")

    def download_content(self, url: str) -> bool:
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
            print(f"Permission denied writing to: {self.output_dir}")
        except OSError as error:
            print(f"Could not save the Reel: {error}")
        except ValueError as error:
            print(str(error))
        except (AttributeError, TypeError):
            print("Instagram's Reel response changed or is incomplete. Update Instaloader and try again later.")
        return False


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Download Instagram Reels.")
    parser.add_argument("--url", help="Instagram Reel URL (/reel/ or /reels/)")
    parser.add_argument(
        "-o",
        "--output",
        type=Path,
        default=Path.cwd(),
        help="Output folder (default: current directory)",
    )
    parser.add_argument(
        "--resume",
        action="store_true",
        help="Keep and resume interrupted .part files with HTTP Range requests",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    print("Instagram Reels downloader")
    print("Use this only for Reels you own or have permission to save.")
    downloader = InstaDownloader(output_dir=args.output, resume=args.resume)

    if args.url is not None:
        return 0 if downloader.download_content(args.url) else 1

    while True:
        try:
            url = input("\nPaste a Reel URL (/reel/ or /reels/) or 'q' to quit: ").strip()
        except EOFError:
            print("\nGoodbye.")
            return 0

        if url.lower() == "q":
            print("Goodbye.")
            return 0
        downloader.download_content(url)


if __name__ == "__main__":
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        print("\nDownload cancelled.")
        sys.exit(130)
