# Command-line utilities

Both scripts run independently with the Python standard library. Tested on Windows 11 with Python 3.14.7. Other operating systems are untested. No pip packages, FFmpeg or GPU are needed. Run commands in this directory. Optionally create an isolated environment with `python -m venv .venv` and use `.\.venv\Scripts\python.exe` in place of python.

## Python package size checker

Inspect the environment of the interpreter running the command. It reads distribution metadata and file lengths without importing the packages. To inspect another environment, run the script using that environment's Python.

```powershell
python package_size_checker.py
python package_size_checker.py --top 10
python package_size_checker.py --package pip
python package_size_checker.py --export csv
python package_size_checker.py --export json --output "Reports\sizes.json"
python -m unittest -v test_package_size
```

The previous `python "check library size.py"` command still works. For example, --package pip prints one row with the installed name, version and measured size. KB, MB and GB use powers of 1024. --package matches exact names ignoring case, hyphens, periods and underscores. --top limits displayed and exported rows. The footer shows the installation count and the total for all matching rows before truncation.

Shared files and hard links count once, assigned to the first matching name alphabetically. Missing or inaccessible records show as partial or unavailable. A package-only query includes that package's shared files. Results represent recorded logical lengths. Editable source trees, caches, unrecorded downloads and disk allocation may differ. Exports contain exact byte counts and measurement status. The default name is package_sizes.csv or package_sizes.json. Choose another path if a report already exists. If a package seems absent, check `python -c "import sys; print(sys.executable)"`.


## Configurable text repeater

Print a phrase in the terminal or stream it to a new UTF-8 TXT file. This script has no external services, GUI or keyboard automation.

```powershell
python loop.py
python loop.py --text "Hello World" --count 10
python loop.py --text "Hello" --count 100 --output result.txt
python loop.py --text "Hi" --count 2 --number --separator " | " --delay 0.2
python -m unittest -v test_loop
```

The last repeater example prints `1. Hi | 2. Hi`. Missing text and count are prompted interactively. Choose 1–10,000 repeats. --number prefixes each item. The default separator is a newline. Use `--separator "\t"` for a tab. The final item ends with a newline. Delay is measured in seconds between items, up to one day per interval. Press Ctrl+C to stop. Already written text remains in the file.

Choose a fresh --output path because existing files are protected. For emojis use a Unicode terminal and font or inspect the UTF-8 output file. Avoid huge text or long delays. Memory use stays proportional to the input text, but disk usage grows with the repeat count.
