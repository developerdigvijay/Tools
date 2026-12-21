# Six-tool audit and verification

The [PowerShell guide](README.md) covers installation, run commands, optional model downloads and repeatable tests. This report describes changes relative to the reorganized working folder. The repository already had unstaged moves from its older layout.

## Findings and fixes

| Project | Findings | Changes |
| --- | --- | --- |
| Hinglish SRT | Shared temp.wav, fixed names, English-to-Hindi translation of Hindi speech and two large models | One multilingual model per batch, direct decoding, word-level romanization, CLI and picker, validated millisecond cues, width controls, adjacent or custom output |
| Whisper web | Machine-specific FFmpeg path, unconstrained uploads, debug server, repeated loads, name collisions and missing downloads | Configurable local decoding, format and duration limits, exclusive unique files, temporary upload cleanup, one model at a time, language and model choices, responsive editor and three exports |
| Audio effects | Full-track arrays, division by a silent peak, fixed WAV export and an unscaled echo kernel | Streaming FFmpeg, generated decaying room response, dynamic normalization, limiter, six presets, MP3/WAV/FLAC and optional cover art |
| Images | Rigid path conventions, no rotation correction, overwrites and single failures stopping a batch | File and folder pickers, recursion, EXIF orientation, transparency, sizing, privacy switch, collision numbering and measured savings |
| Package sizes | Deprecated pkg_resources measured package directories rather than individual distributions | Read RECORD and fall back to distribution file lists. Count file identities once and report inaccessible paths. Sort, search and export CSV/JSON |
| Text repeater | Fixed content and count ran on import | Validated CLI and prompts, separators, numbering, delays and streamed UTF-8 output capped at 10,000 repeats |

## Changed files

The table lists source, tests, configuration and documentation. The two former script names still exist as small compatibility launchers. Use the new names for new shortcuts.

| Folder | Updated in place | Added |
| --- | --- | --- |
| Root | .gitignore, README.md | AUDIT.md |
| captions/ | hinglish_geneerator.py (launcher) | hinglish_generator.py, subtitles.py, requirements-hinglish.txt, test_hinglish.py, README.md, .gitignore |
| transcription/ | app.py, requirements.txt, templates/index.html, static/styles.css | speech.py, static/app.js, static/exports.js, test_app.py, test_exports.js, .env.example, README.md, .gitignore |
| audio-effects/ | main.py | test_audio.py, README.md, .gitignore |
| images/ | webp.py | requirements.txt, test_webp.py, README.md, .gitignore |
| utilities/ | check library size.py (launcher), loop.py | package_size_checker.py, test_package_size.py, test_loop.py, README.md, .gitignore |

Three ignored .venv directories were created inside captions, transcription and images. Original files and media remain on disk. Local ignores cover generated audio, images, transcripts, caches, models and environments. Git still knows about previously tracked files under their former names until the user stages the reorganization. No history rewrite, staging, commit, push, license change or publication was performed. The downloaders, original caption web application and its separate requirements were outside this upgrade.

## Dependency decisions

| Scope | Previous dependency or issue | Tested setup |
| --- | --- | --- |
| Hinglish | torch, openai-whisper, transformers, pandas, pydub and separate translation weights | faster-whisper 1.2.1, CTranslate2 4.9.4, PyAV 16.1.0, indic-transliteration 2.3.117 |
| Transcription | Flask 2.0.1 and a direct PyTorch/Whisper dependency | Flask 3.1.3, Werkzeug 3.1.9, NumPy 2.5.5 and the same faster-whisper, CTranslate2 and PyAV runtime as the CLI |
| Audio | pydub, SciPy, NumPy and SoundFile | Python standard library and external FFmpeg plus FFprobe |
| Images | Unspecified Pillow version | Pillow 13.0.0 with WebP |
| Utilities | pkg_resources | Standard library only |

The first synthetic WAV run failed because PyAV 19.1 rejected the decoder's metadata_errors argument. Both speech environments now constrain PyAV to 16.x. PyAV 16.1 passed the real decoder checks here. Review the constraint when updating the speech runtime. indic-transliteration emitted a codecs.open deprecation warning on Python 3.14. Ruff was installed only for development in the captions environment. Node and a temporary Playwright test package were used for browser checks.

## Verification

Windows 11, 64-bit Python 3.14.7, NVIDIA GTX 1650 with 4096 MiB, FFmpeg build N-125875. All three isolated environments passed pip check. Syntax checks covered 16 Python files. Ruff formatting and selected lint checks ran on the changed Python files.

| Suite | Passed | Evidence |
| --- | ---: | --- |
| Hinglish | 11 | Real WAV decoding and romanization, mixed English, overlap correction, wrapping, invalid cues, file errors, batch reuse, mock GPU fallback and cancellation |
| Transcription | 13 | Flask client, 11 actual FFmpeg formats, silent and corrupt files, size and duration limits, cross-site requests, concurrency, cleanup, permission errors and simulated inference |
| Audio | 8 | Real processing for all six presets, duration and wet tails, silence, limiting, all four MP3 bitrates, cover art, metadata, errors and original protection |
| WebP | 8 | Actual Pillow save and reopen, supported image extensions, Unicode, orientation, metadata removal, transparency, collision handling and errors |
| Package sizes | 7 | Real temporary distribution with missing records, shared files, sorting, permissions, filtering, export and cancellation |
| Repeater | 7 | Interactive retries, maximum count, separators, timing, streaming, Unicode, file protection and interruption |

Additional checks included five JavaScript export assertions, the package checker in three real environments, both compatibility launchers and both speech tools against an empty offline model cache. A headless Chromium test used the local Flask server, synthetic WAVs and simulated speech at 1280 px in light mode and 375 px in dark mode. It exercised browsing, drag-and-drop, the Medium warning, edited TXT/SRT/JSON downloads and horizontal overflow checks.

## Limits and next steps

1. No AI model was installed or downloaded. CTranslate2 detected the GPU and reported int8_float16 support. Actual inference time, CUDA library loading, VRAM use, language accuracy and real speech synchronization remain unverified. Test Base on short, consented Hindi/English speech, then compare CPU and GPU before moving to Small. Auto routes Medium to CPU.
2. The CLI uses approximate Hindi spelling rules and interpolates long subtitle splits. Check names, lyrics and line breaks manually. A future improvement is word-aligned splitting with a small user-editable spelling dictionary.
3. The Tk dialogs and physical Windows drag-and-drop into a terminal were not exercised interactively. Use the explicit path commands if a picker is unavailable. Other platforms were not checked.
4. FFmpeg and Pillow support varies by codec and metadata format. Review music by ear and photos visually. Synthetic samples establish file and signal behavior only. The web app is for a single local user and timed downloads require one edited line per segment.
5. Before publishing, review the existing Git history and staged diff for old media or private transcripts. Ignore rules do not purge history. Add Windows CI for the model-free suite and keep model benchmarks separate.
