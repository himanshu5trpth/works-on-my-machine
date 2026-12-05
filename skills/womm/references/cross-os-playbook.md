# Cross-OS Portability Playbook

Use this checklist whenever `/womm` flags a repository:

1. **Paths**: Replace string-concatenated paths and hardcoded home/temp paths with `pathlib.Path`, `Path.home()`, and `tempfile.gettempdir()`.
2. **Encodings**: Always pass `encoding="utf-8"` when reading or writing text files in Python. Windows defaults to a legacy code page (`cp1252`) unless `PYTHONUTF8=1` or explicit encoding is set.
3. **Line Endings**: Ship a `.gitattributes` file with `*.sh text eol=lf` so Windows checkouts do not break Linux/macOS shell scripts with `\r: command not found`.
4. **Dependencies**: Declare every third-party import in `pyproject.toml` or `requirements.txt`, and attach PEP 508 markers (`; sys_platform == "win32"`) to OS-specific packages.
5. **CI Verification**: Commit `.github/workflows/womm-compatibility.yml` so every pull request runs on `ubuntu-latest`, `macos-latest`, and `windows-latest`.
