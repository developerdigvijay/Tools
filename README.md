# Local media and Python tools

Six local utilities for captions, audio, images and everyday Python tasks. The speech tools share a model cache but each has its own environment. All examples below run in PowerShell from the repository root on Windows 11.

| Tool | What it does | Guide |
| --- | --- | --- |
| Hinglish subtitles | Romanize Hindi speech while keeping existing English words and segment timing | [Captions](captions/README.md) |
| Whisper transcription | Edit a transcript in your browser and export TXT, SRT or JSON | [Web app](transcription/README.md) |
| Slowed and reverb | Change pitch and speed, mix reverb, and export MP3, WAV or FLAC | [Audio effects](audio-effects/README.md) |
| WebP converter | Convert and optionally resize photos, with batch savings reports | [Images](images/README.md) |
| Package sizes | Inspect the current interpreter's installed distributions and export reports | [Package checker](utilities/README.md#python-package-size-checker) |
| Text repeater | Print or save numbered, separated repetitions with an optional delay | [Repeater](utilities/README.md#configurable-text-repeater) |

## Install

Tested with 64-bit Python 3.14.7. Use the Python interpreter you want to inspect for the package checker. The audio editor and web transcription app need FFmpeg on PATH. The editor also needs FFprobe. The Hinglish CLI has a bundled decoder.

```powershell
python --version
Get-Command ffmpeg, ffprobe
```

If FFmpeg is missing, install it with `winget install --id Gyan.FFmpeg -e`, reopen PowerShell, then check again. Install only the environments you need. No activation or machine-wide pip changes are required.

```powershell
python -m venv .\captions\.venv
.\captions\.venv\Scripts\python.exe -m pip install -r .\captions\requirements-hinglish.txt

python -m venv .\transcription\.venv
.\transcription\.venv\Scripts\python.exe -m pip install -r .\transcription\requirements.txt

python -m venv .\images\.venv
.\images\.venv\Scripts\python.exe -m pip install -r .\images\requirements.txt
```

## Run

Run one command at a time. The first three media CLIs accept paths with spaces in quotes. Omit input paths to open a picker. For the web app, open http://127.0.0.1:5000/ and press Ctrl+C in PowerShell to stop it.

```powershell
.\captions\.venv\Scripts\python.exe .\captions\hinglish_generator.py "D:\Music\Song.mp3" --model base
.\transcription\.venv\Scripts\python.exe .\transcription\app.py
python .\audio-effects\main.py "D:\Music\Song.mp3" --preset classic --format mp3 --bitrate 320
.\images\.venv\Scripts\python.exe .\images\webp.py "D:\Images" --recursive --quality 85
python .\utilities\package_size_checker.py --top 10
python .\utilities\loop.py --text "Hello" --count 3 --number
```

### First use of speech models

Both tools start in cached-only mode. If you want to fetch Base once, add `--allow-download` to the Hinglish command. Alternatively set `$env:WHISPER_ALLOW_DOWNLOAD = "1"` before starting the web app and submit a Base job. Stop it and set `$env:WHISPER_ALLOW_DOWNLOAD = "0"` before restarting. Only enable downloads when you intend to fetch weights. A fully cached model can be reused by both tools under the same Windows account.

Use Base first on a 4 GB GPU. Medium uses CPU in auto mode. See the [setup notes](transcription/README.md) for GPU libraries, upload limits and memory considerations. The [verification report](AUDIT.md) records what was tested and what still needs real speech material.

## Verify locally

The Python tests use temporary files and simulated speech recognition. For export assertions, use Node.js. It is not needed to run the Flask app.

```powershell
.\captions\.venv\Scripts\python.exe -B -X utf8 -m unittest discover -s captions -p "test_hinglish.py"
.\transcription\.venv\Scripts\python.exe -B -X utf8 -m unittest discover -s transcription
node .\transcription\test_exports.js
python -B -X utf8 -m unittest discover -s audio-effects
.\images\.venv\Scripts\python.exe -B -X utf8 -m unittest discover -s images
python -B -X utf8 -m unittest discover -s utilities
```

## Other existing tools

The [YouTube and Instagram downloaders](downloads/README.md) and [original lyric web app](captions/app.py) are separate projects. The original app uses [its own requirements](captions/requirements.txt). Keep those dependencies separate from the new Hinglish CLI environment.
