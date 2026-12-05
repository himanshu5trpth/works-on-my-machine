<p align="center"><img src="assets/logo.png" width="220" alt="Works on My Machine logo"></p>

<h1 align="center">Works on My Machine</h1>

<p align="center"><i>Congratulations. Now make it work on everyone else's.</i></p>

<p align="center">
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-blue" alt="MIT License"></a>
  <a href="pyproject.toml"><img src="https://img.shields.io/badge/version-1.0.0-orange" alt="Version 1.0.0"></a>
  <a href="#install"><img src="https://img.shields.io/badge/platforms-Claude%20%7C%20Antigravity%20%7C%20ChatGPT%20%2F%20Codex-0ea5a4" alt="Supported Platforms"></a>
  <a href="https://github.com/himanshu5trpth/works-on-my-machine/actions/workflows/ci.yml"><img src="https://github.com/himanshu5trpth/works-on-my-machine/actions/workflows/ci.yml/badge.svg" alt="CI Status"></a>
</p>

Works on My Machine (`/womm`) takes any local repository or GitHub URL, scans it for hardcoded paths, undeclared dependencies, and OS-specific pitfalls, installs and tests it inside a fresh isolated environment, runs its `README.md` commands literally, applies backup-protected compatibility fixes, and generates a 3-OS GitHub Actions workflow (`ubuntu-latest`, `macos-latest`, `windows-latest`) plus a verified compatibility report.

## Why it matters and who benefits

A project can pass every local test and still break on a teammate's machine five minutes later. A missing package in `requirements.txt`, a hardcoded `C:\Users\...` or `/Users/...` path, a Windows `cp1252` decoding error, a `.sh` script with CRLF endings, or an outdated command in `README.md` turns a quick setup into an hour of debugging.

- **Developers and maintainers** catch undeclared imports, OS-only APIs, and broken setup docs before tagging a release or accepting a pull request.
- **Researchers and lab teams** verify that published paper repositories install cleanly on Windows, macOS, and Linux instead of relying on hidden Conda or global site-packages state.
- **Students and open-source contributors** get a 0 to 100 portability score, exact file and line fixes, and a ready-to-commit GitHub Actions matrix.

## How it works

![Works on My Machine quick overview](assets/overview.png)

## See it run

![Works on My Machine terminal walkthrough](assets/demo.gif)

[Read the full recorded command transcript](assets/demo-transcript.txt)

## Quick start

Run the zero-install checkout launcher against the bundled sample repository (`examples/broken-local-app`):

```sh
python womm.py demo
python womm.py audit examples/broken-local-app
python womm.py readme-test examples/broken-local-app --offline
python womm.py fix examples/broken-local-app --dry-run
python womm.py ci-gen examples/broken-local-app --dry-run
```

You can also target any public GitHub repository directly:

```sh
python womm.py run owner/repo --format html --output womm-report.html
```

## Install

Requires Python 3.11 or newer. The core runtime uses only the Python standard library. Docker is optional and enables extra Linux container runs when you pass `--docker`.

### Terminal CLI

```sh
git clone https://github.com/himanshu5trpth/works-on-my-machine.git
cd works-on-my-machine
python -m pip install .
womm --help
```

### Claude

Install as a Claude Code plugin from GitHub:

```text
/plugin marketplace add himanshu5trpth/works-on-my-machine
/plugin install works-on-my-machine@works-on-my-machine-marketplace
/works-on-my-machine:womm
```

Or copy the portable skill into a local workspace (uses `/womm`):

```sh
python womm.py install-host claude --workspace /path/to/your/project
```

### Antigravity

Install the portable skill into your Antigravity workspace (uses `/womm`):

```sh
git clone https://github.com/himanshu5trpth/works-on-my-machine.git
cd works-on-my-machine
python womm.py install-host antigravity --workspace /path/to/your/project
```

This repository also ships `.agents/plugins/marketplace.json` and root `plugin.json` for native Antigravity plugin discovery.

### ChatGPT / Codex

Install the portable skill into a Codex workspace (uses `$womm`):

```sh
git clone https://github.com/himanshu5trpth/works-on-my-machine.git
cd works-on-my-machine
python womm.py install-host codex --workspace /path/to/your/project
```

For ChatGPT environments that load local plugins, point directly to the repository root (`plugin.json`).

### Direct ZIP download

[Download the source ZIP](https://github.com/himanshu5trpth/works-on-my-machine/archive/refs/heads/main.zip), extract it, and run `python womm.py --help` directly or install with `python -m pip install .`.

## Detailed workflow

![Works on My Machine full component architecture](assets/architecture.png)

1. **Inspect (`womm inspect`)**: Resolves a local path or shallow-clones a GitHub URL into a temporary directory, then detects Python, Node.js, Go, Rust, Docker, and shell manifests plus suggested install and test commands.
2. **Static Portability Audit (`womm audit`)**: Walks Python ASTs, JS/TS imports, shell scripts, and config files to flag hardcoded home and `/tmp/` paths, undeclared dependencies, POSIX-only or Windows-only imports (`fcntl`, `termios`, `msvcrt`, `winreg`), `os.fork()` calls, missing `encoding="utf-8"` arguments on `open()`, CRLF `.sh` scripts, and case-only filename collisions. Outputs a 0 to 100 score and per-OS readiness status.
3. **Isolated Sandbox (`womm sandbox`)**: Copies the repository into a fresh temporary folder, creates a clean Python `venv` with `PYTHONNOUSERSITE=1` and scrubbed `PYTHONPATH`, installs dependencies (skipped in `--offline` mode), checks syntax with `compileall`, and runs detected tests. Passing `--docker` adds a fresh Linux container run (`python:3.11-slim` or `node:20-slim`).
4. **README Instruction Verifier (`womm readme-test`)**: Extracts fenced shell blocks from `README.md`, blocks destructive or remote-publishing commands (`sudo`, `rm -rf`, `curl | sh`, `git push`, placeholder tokens), executes safe setup and CLI commands inside an isolated copy, and reports pass, fail, or skip per line.
5. **Safe Auto-Fixer (`womm fix`)**: Previews unified diffs with `--dry-run` or applies deterministic fixes with automatic snapshots in `.womm-backup/`. Fixes missing Python dependencies in `requirements.txt`, missing `encoding="utf-8"` arguments, hardcoded `/tmp/` literals, CRLF `.sh` files, and missing `.gitattributes` rules, then re-scores the repository.
6. **3-OS GitHub Actions Generator (`womm ci-gen`)**: Writes `.github/workflows/womm-compatibility.yml` tailored to the detected ecosystems, running `ubuntu-latest`, `macos-latest`, and `windows-latest`.
7. **Verified Report (`womm run`)**: Runs the full pipeline and outputs terminal text, JSON, Markdown, or a self-contained offline HTML dashboard.

## Commands and options

| Command | Purpose |
| --- | --- |
| `womm inspect [TARGET]` | Detect ecosystems, manifests, and install/test commands |
| `womm audit [TARGET]` | Score portability (0 to 100) and flag paths, missing deps, and OS hazards |
| `womm sandbox [TARGET]` | Install and test in a fresh isolated environment (`--offline`, `--docker`) |
| `womm readme-test [TARGET]` | Run safe README code blocks inside an isolated copy |
| `womm fix [TARGET]` | Preview (`--dry-run`) or apply backup-protected compatibility fixes |
| `womm ci-gen [TARGET]` | Generate `.github/workflows/womm-compatibility.yml` for Windows, macOS, and Linux |
| `womm run [TARGET]` | Run the complete end-to-end compatibility pipeline |
| `womm demo` | Run an offline showcase against `examples/broken-local-app` |
| `womm install-host HOST --workspace DIR` | Copy the portable `/womm` skill into `claude`, `antigravity`, `codex`, or `cursor` |

Supported options:

- `--help`: Show usage for the root CLI or any subcommand.
- `--version`: Print the installed version (`works-on-my-machine 1.0.0`).
- `--config FILE`: Load default options (`format`, `output`, `offline`, `verbose`, `keep_temp`) from a JSON file.
- `--output FILE`: Write the generated report to a file instead of stdout.
- `--format {text,json,markdown,html}`: Select terminal text, JSON, Markdown, or offline HTML output.
- `--verbose`: Print step-by-step progress messages to stderr.
- `--dry-run`: Preview diffs in `fix`, workflow YAML in `ci-gen`, or host paths in `install-host` without writing files.
- `--offline`: Skip network package installs in `sandbox`, `readme-test`, and `run`.
- `--docker`: Run an extra Linux container sandbox via Docker when available.
- `--apply-fixes` and `--write-ci`: Opt in to writing fixes or CI YAML during `womm run`.
- `--os-matrix RUNNERS`: Override the GitHub Actions runner list (default: `ubuntu-latest,macos-latest,windows-latest`).
- `--keep-temp`: Keep temporary clone and sandbox directories for manual inspection.

## Testing

Run the standard-library test suite from the repository root:

```sh
python -m unittest discover -s tests -v
```

## License

MIT License. See [LICENSE](LICENSE).
