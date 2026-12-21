# Reels Downloader

This Python command-line tool uses Instaloader to fetch a Reel and streams the video to a file in the current folder. Use it only for Reels you own or have permission to save.

## Features

- Tries public access first; login is only requested when Instagram requires it.
- Reuses local sessions and asks for a hidden password or 2FA code when needed.
- Shows download percentage, bytes, speed, and ETA (or bytes and speed when size is unknown).
- Shows actionable guidance for rate limits, expired sessions, checkpoints, private Reels, and network errors.

## Installation

From the repository folder in PowerShell:

```powershell
python -m pip install -r .\reels-downloader\requirements.txt
python .\reels-downloader\src\InstaDownloader.py
```

## Usage

Paste a Reel URL containing `/reel/` or `/reels/`. If the Reel is public, the downloader tries without logging in. If Instagram requires authentication, enter your username; an existing session is validated and reused, or you can sign in. Password input is hidden. Complete any checkpoint using the official Instagram app/site before trying again.

Downloads are saved to the current working folder. Session files are stored under the current user's application-config folder and are excluded from Git.

## Quick verification

1. **Public Reel:** Run the command and paste a public Reel you own or are authorized to save. Confirm a progress display and non-empty `.mp4` file.
2. **Session reuse:** Use a Reel that requires an account, sign in once, then retry. The next authentication-required download should report that it reused the saved session.
3. **Invalid URL:** Paste `https://example.com/reel/123`; the tool should reject it and ask for another URL.
4. **Blocked Reel:** If Instagram returns a 429, private/unavailable response, or checkpoint, follow the message and do not keep retrying while rate-limited.

## Requirements

- Python 3.x
- `instaloader`
- `requests`

## License

This project is licensed under the MIT License. See the LICENSE file for more details.