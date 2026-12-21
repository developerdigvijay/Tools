# Slowed and reverb audio editor

Change speed and pitch together, add a diffuse reverb tail and export a new file. The editor streams through FFmpeg and generates a short room impulse locally. It needs no GPU or third-party Python packages.

## Windows 11 setup

Tested on Python 3.14.7 with a recent FFmpeg Windows build. Other operating systems are untested. Use a full build with ffprobe, libmp3lame, afir, alimiter and dynaudnorm. Install with `winget install --id Gyan.FFmpeg -e` if needed, then reopen PowerShell. Alternatively put the bin folder of an [FFmpeg build](https://ffmpeg.org/download.html) on PATH.

```powershell
ffmpeg -version
ffprobe -version
python -m venv .venv
.\.venv\Scripts\python.exe main.py "Song.mp3" --preset classic
.\.venv\Scripts\python.exe main.py "Song.mp3" --speed 0.85 --reverb 0.30 --format mp3 --bitrate 320 --output ".\Mixes"
.\.venv\Scripts\python.exe main.py "Music.m4a" --preset deep --bass 3 --normalize --format flac
.\.venv\Scripts\python.exe -m unittest -v test_audio
```

The environment is optional. Run `python main.py` for a Tk file picker or type the command followed by a space and drop a path into PowerShell. Song.mp3 becomes Song_classic.wav beside the input by default. Existing files are refused. Choose a different --output directory for another mix.

## Presets and controls

| Preset | Effect | Speed | Reverb | Decay (s) |
| --- | --- | ---: | ---: | ---: |
| light | Light slowed | 0.94 | 0.15 | 0.75 |
| classic | Classic slowed + reverb | 0.85 | 0.30 | 1.6 |
| deep | Deep slowed + reverb | 0.78 | 0.43 | 2.4 |
| extreme | Extreme slowed | 0.65 | 0.35 | 2.8 |
| sped-up | Sped up | 1.18 | 0 | 1 |
| reverb-only | Reverb only | 1 | 0.32 | 1.8 |

Flags override the selected preset. --speed accepts 0.5–2, --decay 0.1–5 seconds, --bass 0–12 dB. --wet and --dry each range from 0 to 1 and default to 1. Wet gain is --wet multiplied by --reverb (0–1). --normalize adds dynamic leveling with a silence threshold. A final limiter leaves headroom. Extreme processing and lossy codecs can still affect perceived quality.

Use --format wav (24-bit PCM), flac or mp3. --bitrate accepts 128, 192 (default), 256 or 320 kbps for MP3. Lossless encoding cannot restore audio already lost in a compressed source. The first audio stream is used. Tags and attached artwork are copied where supported, with artwork limited to MP3 and FLAC. Some containers have incompatible tags or cover formats.

Try WAV, MP3, FLAC or M4A. Check PATH, codec support, write permissions and free space if encoding fails. Allow space for a temporary export and the finished file. Ctrl+C cancels the job. Tests cover synthetic audio, all presets, artwork and silence. Listen before sharing a final mix.
