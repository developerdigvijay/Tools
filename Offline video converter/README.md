# Offline video converter

Convert one MOV or MP4 file at a time, including iPhone HEVC (H.265) videos.
The conversion runs locally.

## Setup on Windows

Use Python 3 with Tkinter and a recent FFmpeg build with `libx264` and AAC.
Check both in PowerShell.

```powershell
python -c "import tkinter; print('Tkinter ready')"
ffmpeg -version
```

If needed, install [Python](https://www.python.org/downloads/windows/) with
Tcl/Tk enabled. For [FFmpeg](https://ffmpeg.org/download.html), add the folder
containing `ffmpeg.exe` to your PATH and reopen PowerShell. No pip packages are needed.

## Convert a video

1. Open PowerShell in the `Offline video converter` folder.
2. Run `python main.py` and select a video in the file picker.
3. Watch the terminal for progress. The `time=` value shows how much video
   FFmpeg has processed. Wait for the saved file path.

For example, `IMG_1234.MOV` becomes `IMG_1234_converted.mp4` in the same folder.
The original stays untouched. If the output already exists, the script stops.
Move or rename that output before converting again.

The MP4 uses H.264 at CRF 18, `yuv420p`, and AAC audio when present.
It keeps the source frame timing and aspect ratio without resizing. Portrait
videos may have their width and height swapped to display upright.
