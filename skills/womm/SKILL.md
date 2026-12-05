---
name: womm
description: "Works on My Machine (/womm) — Congratulations. Now make it work on everyone else's. Takes any local or GitHub repository, audits it for hardcoded paths, undeclared dependencies, and Windows/macOS/Linux pitfalls, installs and tests it in fresh isolated environments, verifies whether README instructions actually work, applies backup-protected compatibility fixes, generates a 3-OS GitHub Actions workflow, and outputs a verified compatibility report. Use whenever the user invokes /womm, asks to test a repo on Windows/macOS/Linux, check if README instructions work, find missing dependencies or hardcoded paths, or generate cross-OS CI."
metadata:
  version: 1.0.0
  alias: womm
  repository: https://github.com/himanshu5trpth/works-on-my-machine
---

# Works on My Machine (`/womm`)

*Congratulations. Now make it work on everyone else's.*

`/womm` audits any local repository or GitHub URL (`owner/repo` or `https://github.com/owner/repo`) for cross-OS portability traps, installs and tests it inside a fresh isolated environment, runs safe `README.md` commands literally, applies backup-protected fixes, generates a 3-OS GitHub Actions matrix (`ubuntu-latest`, `macos-latest`, `windows-latest`), and builds a verified compatibility report.

## When to Use `/womm`

- Before publishing a repository, paper artifact, or open-source CLI.
- When a user reports "install failed on Windows/macOS/Linux" even though it passes locally.
- To verify that `README.md` setup and quick-start commands actually run in a clean environment.
- To find undeclared imports, hardcoded `/Users/...` or `C:\Users\...` paths, CRLF shell scripts, or missing `encoding="utf-8"` calls.
- To generate a ready-to-commit 3-OS GitHub Actions compatibility workflow.

## Standard Agent Workflow

1. **Inspect & Audit first**:
   Run `python skills/womm/scripts/womm.py audit <target>` (or `womm audit <target>` if installed) to get the portability score, OS readiness matrix, missing dependencies, and hardcoded path findings.
2. **Test in an isolated sandbox**:
   Run `womm sandbox <target>` (add `--offline` when offline; add `--docker` to also test inside a fresh Linux container).
3. **Verify README instructions**:
   Run `womm readme-test <target>` to execute safe code blocks from `README.md` inside an isolated copy of the repo.
4. **Preview fixes before editing**:
   Always run `womm fix <target> --dry-run` first to review unified diffs. Apply with `womm fix <target>` (automatic backup saved in `.womm-backup/`).
5. **Generate 3-OS GitHub Actions CI**:
   Run `womm ci-gen <target> --dry-run` to preview `.github/workflows/womm-compatibility.yml`, then drop `--dry-run` to write it.
6. **Produce the verified compatibility report**:
   Run `womm run <target> --format markdown --output womm-report.md` (or `--format html --output womm-report.html`).

## Safety Rules

- Never execute destructive or remote-publishing README commands (`sudo`, `rm -rf`, `curl | sh`, `git push`, `npm publish`). `/womm`'s built-in safety gate skips them automatically.
- Always run `womm fix --dry-run` before mutating files in a user repository.
- Never leak host `PYTHONPATH`, `VIRTUAL_ENV`, or global site-packages into sandbox tests (`PYTHONNOUSERSITE=1` is enforced automatically).

## Command Quick Reference

| Command | Purpose |
| --- | --- |
| `womm inspect [TARGET]` | Detect ecosystems, manifests, and suggested install/test commands |
| `womm audit [TARGET]` | Score portability (0-100) and flag hardcoded paths, missing deps, and OS hazards |
| `womm sandbox [TARGET] [--offline] [--docker]` | Install and test inside a fresh isolated environment |
| `womm readme-test [TARGET] [--offline]` | Run safe README commands inside an isolated copy |
| `womm fix [TARGET] [--dry-run]` | Preview or apply deterministic compatibility fixes with `.womm-backup/` |
| `womm ci-gen [TARGET] [--dry-run] [--os-matrix ...]` | Generate `.github/workflows/womm-compatibility.yml` |
| `womm run [TARGET] [--format text\|json\|markdown\|html]` | Run the complete end-to-end compatibility pipeline |
| `womm demo` | Run an offline end-to-end showcase on `examples/broken-local-app` |
| `womm install-host HOST --workspace DIR` | Copy the portable `/womm` skill into `claude`, `antigravity`, `codex`, or `cursor` |

## Bundled Resources

- **`scripts/womm.py`** — Zero-dependency Python CLI launcher.
- **`assets/import_map.json`** — Common Python import-to-PyPI package mappings.
- **`assets/os_pitfalls.json`** — Cross-OS compatibility rule reference.
- **`references/audit-rules.md`** — Full catalog of `WOMM-*` audit rules and fixes.
- **`references/readme-safety-gate.md`** — How README commands are parsed and gated.
- **`references/cross-os-playbook.md`** — Windows, macOS, and Linux portability checklist.
- **`examples/worked-session.md`** — Complete worked input/output session.
- **`examples/sample-report.json`** — Sample JSON report schema.
