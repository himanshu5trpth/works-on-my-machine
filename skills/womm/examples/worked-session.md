# Worked `/womm` Session Example

## Input

```sh
womm run examples/broken-local-app --offline
```

## Output Summary

```text
Works on My Machine (/womm)
Congratulations. Now make it work on everyone else's.
====================================================================
Project:    broken-local-app
Ecosystems: python, shell
Manifests:  requirements.txt

Portability Score: 34/100 — Certified 'Works on My Laptop'
Verdict:           Do not ship this without also mailing your laptop to every user.
OS Readiness:
  - Linux   : FAIL (4 high, 1 medium)
  - Macos   : FAIL (4 high, 1 medium)
  - Windows : FAIL (3 high, 2 medium)
Missing Python deps: pyyaml

Audit Findings (6):
  [HIGH  ] WOMM-CRLF-001 run.sh:1 — Shell script uses Windows CRLF (\r\n) line endings.
  [HIGH  ] WOMM-PATH-003 app.py:6 — Hardcoded Windows user path: C:\Users\alex\projects\data.csv
  [MEDIUM] WOMM-PATH-004 app.py:7 — Hardcoded POSIX /tmp path: "/tmp/womm-cache.txt"
  [HIGH  ] WOMM-DEP-001 app.py:4 — Undeclared Python dependency 'pyyaml' (imported as 'yaml').
  [MEDIUM] WOMM-ENC-001 app.py:13 — Text-mode open() call omits explicit encoding='utf-8'.
  [HIGH  ] WOMM-OS-001 app.py:3 — POSIX-only module 'fcntl' imported unconditionally.

README Verification (README.md):
  README reality check: 1 passed, 1 failed, 1 skipped. New users would have opened an issue by step 2.
  [SKIP] L7: pip install -r requirements.txt — Skipped network install command in --offline mode
  [PASS] L8: python cli.py --help
  [FAIL] L9: python cli.py --nonexistent-flag — Exited with code 2
```
