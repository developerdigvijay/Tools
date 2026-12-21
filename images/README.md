# WebP batch converter

Convert JPG, JPEG, PNG, BMP and single-frame TIFF files with Pillow. Preserve transparency, correct EXIF orientation, shrink to fit a box, and see the change in storage. Processing is local and sequential. No GPU or FFmpeg is needed.

## Windows 11 quick start

Use Python 3.14.7 from this directory. Pillow 13 was tested on Windows. Other operating systems and Tk desktop dialogs are unverified.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe webp.py "D:\Images" --quality 85
.\.venv\Scripts\python.exe webp.py "image.png" --lossless
.\.venv\Scripts\python.exe webp.py "D:\Images" --recursive --output "D:\Converted" --resize 1920x1080 --strip-metadata
.\.venv\Scripts\python.exe -m unittest -v test_webp
```

With no paths, choose a folder or files in Tk. Use --folder to go straight to the directory picker. Alternatively, drag files into the terminal after the command and a space. Separate multiple paths with spaces. Always quote paths with spaces.

## Options and results

* Photo.png normally becomes converted/Photo.webp. The previous originals/ directory still maps to its sibling converted/ when explicitly selected. Existing names gain (2), (3) and so on. Recursive conversion retains relative subdirectories.
* --quality accepts 1–100, default 85. --lossless avoids lossy WebP encoding. --resize 1200 limits the longer side. --resize 800x600 fits a box without stretching or enlarging. WebP sides are limited to 16,383 pixels.
* --strip-metadata drops EXIF, ICC and XMP after orientation correction. Otherwise these fields are retained where supported. Review private location data before sharing. High-bit-depth images are reduced to RGB or RGBA and unusual color profiles may change.
* Totals compare bytes for successful conversions only. Negative savings mean a larger result. Animated, unsafe-sized and corrupt inputs are reported. Exit code 1 indicates failures or no successful conversions.
* If WebP support is missing, reinstall the Pillow wheel in this environment. Check the destination is writable and shrink large images individually. The converter holds a decoded image and working copies in RAM.
