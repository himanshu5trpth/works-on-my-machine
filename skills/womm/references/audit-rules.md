# WOMM Audit Rules Reference

| Rule ID | Severity | Category | Trigger | Autofix |
| --- | --- | --- | --- | --- |
| `WOMM-PATH-001` | high | hardcoded-path | `/Users/<name>/...` literal in code or config | Manual |
| `WOMM-PATH-002` | high | hardcoded-path | `/home/<name>/...` literal in code or config | Manual |
| `WOMM-PATH-003` | high | hardcoded-path | `C:\Users\<name>\...` literal in code or config | Manual |
| `WOMM-PATH-004` | medium | hardcoded-path | `"/tmp/..."` literal in Python | Yes (`tempfile.gettempdir()`) |
| `WOMM-DEP-001` | high | missing-dependency | Python import absent from `pyproject.toml` / `requirements*.txt` | Yes (`requirements.txt`) |
| `WOMM-DEP-002` | high | missing-dependency | JS/TS package absent from `package.json` | Manual |
| `WOMM-OS-001` | high | os-specific | Unconditional `fcntl`, `termios`, `pwd`, `grp`, `resource`, `pty` | Manual |
| `WOMM-OS-002` | high | os-specific | Unconditional `msvcrt`, `winreg`, `pywin32` | Manual |
| `WOMM-OS-003` | high | os-specific | `os.fork()`, `os.getuid()`, `os.geteuid()`, `os.chown()` | Manual |
| `WOMM-OS-004` | medium | os-specific | Embedded `rm -rf`, `chmod +x`, `export VAR=...` | Manual |
| `WOMM-ENC-001` | medium | encoding | Text-mode `open(...)` without `encoding="utf-8"` | Yes |
| `WOMM-CRLF-001` | high | line-endings | `.sh` / `.bash` / `.zsh` file containing `\r\n` | Yes (+ `.gitattributes`) |
| `WOMM-CASE-001` | high | filesystem | Two files whose paths differ only in letter case | Manual |

## Score Calculation

- Start at `100`.
- Subtract `12` per `high`, `6` per `medium`, and `2` per `low` finding (clamped to `0..100`).
- Tiers: `90-100` Actually Portable, `70-89` Mostly Civilized, `40-69` Works If You Squint, `0-39` Certified 'Works on My Laptop'.
