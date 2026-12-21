# Hinglish SRT Generator

Create time-coded, Roman-script subtitles for Hindi speech. English words already in Latin script stay intact. The tool uses one multilingual faster-whisper model and a small transliteration library. It does not translate lyrics. The older, separate lyric web app in app.py retains its own requirements.txt.

## Set up on Windows 11

Use 64-bit Python 3.14.7. These commands start in this folder. The runtime and PyAV decoder were checked here. Linux and macOS are untested.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-hinglish.txt
.\.venv\Scripts\python.exe -m unittest -v test_hinglish
.\.venv\Scripts\python.exe hinglish_generator.py "D:\Music\Song.mp3" --allow-download
```

The last command opts into a first-run model download from Hugging Face. Omit the flag for cached weights. Reserve roughly 0.1 GB for tiny, 0.2 GB for base, 0.6 GB for small or 1.6 GB for medium, plus environment and cache overhead. Input stays local. The [runtime](https://github.com/SYSTRAN/faster-whisper) uses PyAV with FFmpeg libraries. A separate ffmpeg.exe is unnecessary. If a codec fails, try converting to PCM WAV.

## Use

```powershell
.\.venv\Scripts\python.exe hinglish_generator.py
.\.venv\Scripts\python.exe hinglish_generator.py "Song.mp3" --model base --device cpu --output "Subtitles.srt"
.\.venv\Scripts\python.exe hinglish_generator.py "one.mp4" "two.flac" --output ".\subs" --line-length 36 --language auto
```

With no paths, choose files in the desktop picker. Alternatively type the command and a space, then drag files into the terminal. The old hinglish_geneerator.py name still launches the same tool. Song.mp3 creates Song.srt beside the input. Use a directory for a batch. Existing output is refused. Exit code 1 means at least one file failed, 130 means interrupted.

* Choose tiny, base (default), small or medium. Auto tries CUDA on smaller models, with CPU fallback. Use --device cpu or --device cuda to select the initial device. On a 4 GB GTX 1650 start with base. Medium defaults to CPU. See the runtime link for CUDA 12 and cuDNN 9 setup. If DLLs are missing, use CPU.
* Default language is hi. Use --language auto or another Whisper language code. Only Hindi in Devanagari is romanized. Review names, spelling, code switches and music by ear. The model can transcribe English phonetically.
* --line-length accepts 10–100 characters, default 42. Long cues split into at most two lines each. Split times are interpolated within model segments. Invalid durations stop that file. Audio is decoded into memory, so split long recordings on 16 GB systems.
* Tests use generated WAVs and simulated ASR. Model accuracy and GPU execution need local weights.
