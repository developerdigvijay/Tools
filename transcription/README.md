# Whisper local transcription

Drop a recording into a local web page, select a language or detect it automatically, and edit the transcript. Download TXT, SRT or JSON. Processing runs on your computer. This is a single-user development server. Keep it on loopback.

## Windows 11 setup

In this folder, use 64-bit Python 3.14.7 and an FFmpeg build with audio decoders. On a new computer, if Get-Command ffmpeg fails, run `winget install --id Gyan.FFmpeg -e` and reopen PowerShell. You can also use an [FFmpeg build](https://ffmpeg.org/download.html) and set FFMPEG_PATH. Other operating systems have not been tested.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
ffmpeg -version
.\.venv\Scripts\python.exe app.py
```

Open http://127.0.0.1:5000/ and choose a file. Press Ctrl+C to stop. If your model is missing, stop the app and opt in to a download in this PowerShell session.

```powershell
$env:WHISPER_ALLOW_DOWNLOAD = "1"
.\.venv\Scripts\python.exe app.py
```

Select Base and submit a short recording to populate the cache. Stop the app and set `$env:WHISPER_ALLOW_DOWNLOAD = "0"` before restarting for cached-only use. The [faster-whisper runtime](https://github.com/SYSTRAN/faster-whisper) downloads weights from Hugging Face. Allow roughly 0.1–1.6 GB per selected model plus cache overhead.

## Settings

Set these environment variables before starting. See [.env.example](.env.example) for defaults. No environment file is loaded automatically.

| Setting | Default | Effect |
| --- | --- | --- |
| WHISPER_MAX_MB | 256 | Maximum multipart request size including overhead |
| WHISPER_MAX_MINUTES | 60 | Maximum decoded duration |
| FFMPEG_PATH | ffmpeg on PATH | Path to the executable, including .exe on Windows |
| WHISPER_DEVICE | auto | auto, cpu or cuda |
| WHISPER_ALLOW_DOWNLOAD | 0 | Set to 1 for uncached models |

Start with Tiny or Base on 4 GB GPUs. Small uses more memory. Medium runs on CPU in auto mode. For CUDA, see the runtime's NVIDIA library requirements. If CUDA fails the app retries on CPU. One request and one model at a time limit memory usage on a 16 GB laptop. Increasing duration increases RAM and temporary disk usage.

## Workflow and troubleshooting

- MP3, WAV, M4A, FLAC, AAC, OGG, Opus, MP4, MOV, WebM and MKV were tested with synthetic audio. Video needs an audio track. Codec support depends on the installed FFmpeg. Split long files or convert incompatible media to PCM WAV. The decoder times out after three minutes.
- For example, meeting.mp4 produces output/meeting_&lt;unique id&gt;.txt. That original text remains local. Temporary uploads and decoded samples are removed. Download edits before leaving the page.
- Each editor line maps to a segment. Keep the line count unchanged for SRT and JSON. TXT supports any line count. JSON uses integer milliseconds. Check timestamps and words against the recording.
- If busy, wait for the running request to finish. Closing a tab does not stop inference. An unavailable model needs a cached copy or download permission. Restart after changing settings.
- Use `.\.venv\Scripts\python.exe -m unittest -v test_app` to test Flask, real FFmpeg decoding and simulated inference. Run `node test_exports.js` for export checks. Node is only used for these tests. Actual speech recognition and GPU performance require model weights.
