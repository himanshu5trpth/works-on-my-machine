"""README instruction parser, safety gate, and isolated verifier."""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from dataclasses import asdict, dataclass, field
from pathlib import Path

from .detector import IGNORED_DIRS
from .voice import readme_verdict

FENCE_START_RE = re.compile(r"^```([A-Za-z0-9_+-]*)\s*$")
SHELL_LANGS = {"sh", "bash", "shell", "zsh", "console", "powershell", "pwsh", "cmd", "bat"}

UNSAFE_PATTERNS = [
    (re.compile(r"\bsudo\b"), "Requires elevated privileges (sudo)"),
    (re.compile(r"\brm\s+-rf\b"), "Destructive filesystem removal (rm -rf)"),
    (re.compile(r"\bdel\s+/[sqf]"), "Destructive Windows delete command"),
    (re.compile(r"curl\b.*\|\s*(?:ba)?sh"), "Remote pipe-to-shell command"),
    (re.compile(r"\b(?:git|docker)\s+push\b"), "Pushes to remote service"),
    (re.compile(r"\b(?:npm|twine)\s+(?:publish|upload)\b"), "Publishes package to registry"),
    (re.compile(r"\bgit\s+clone\b"), "Clones external repository (already inside repo sandbox)"),
    (re.compile(r"\bcd\s+"), "Directory change handled separately by sandbox"),
    (re.compile(r"<[A-Za-z0-9_-]+>|YOUR_[A-Z0-9_]+|/path/to/"), "Contains placeholder token"),
]


@dataclass
class ReadmeCommandResult:
    block_index: int
    line: int
    language: str
    command: str
    status: str  # PASS, FAIL, SKIP
    exit_code: int | None = None
    duration_sec: float = 0.0
    reason: str = ""
    output_excerpt: str = ""

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass
class ReadmeTestReport:
    readme_file: str
    total_commands: int
    passed: int
    failed: int
    skipped: int
    verdict: str
    results: list[ReadmeCommandResult] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "readme_file": self.readme_file,
            "total_commands": self.total_commands,
            "passed": self.passed,
            "failed": self.failed,
            "skipped": self.skipped,
            "verdict": self.verdict,
            "results": [r.to_dict() for r in self.results],
        }


def extract_readme_commands(readme_path: Path) -> list[tuple[int, int, str, str]]:
    """Return list of (block_index, line_number, lang, command_text) from a Markdown README."""
    text = readme_path.read_text(encoding="utf-8", errors="replace")
    lines = text.splitlines()
    commands: list[tuple[int, int, str, str]] = []

    in_fence = False
    fence_lang = ""
    block_idx = 0

    for lineno, raw in enumerate(lines, start=1):
        stripped = raw.strip()
        if not in_fence:
            m = FENCE_START_RE.match(stripped)
            if m:
                in_fence = True
                fence_lang = m.group(1).lower()
                block_idx += 1
            continue

        if stripped.startswith("```"):
            in_fence = False
            fence_lang = ""
            continue

        if fence_lang not in SHELL_LANGS:
            continue

        if not stripped or stripped.startswith("#"):
            continue

        # Strip common interactive prompts
        for prefix in ("$ ", "PS> ", "> "):
            if stripped.startswith(prefix):
                stripped = stripped[len(prefix):].strip()
                break
        if stripped:
            commands.append((block_idx, lineno, fence_lang, stripped))

    return commands


def classify_command(command: str, offline: bool = False) -> tuple[bool, str]:
    """Return (is_safe_to_run, skip_reason)."""
    for pattern, reason in UNSAFE_PATTERNS:
        if pattern.search(command):
            return False, reason
    if offline and re.search(r"\b(?:pip|npm|cargo|go)\s+(?:install|ci|fetch|get|download)\b", command):
        return False, "Skipped network install command in --offline mode"
    return True, ""


def _rewrite_python_command(command: str) -> str:
    """Route leading `python` or `python3` to the active interpreter so Windows/Linux behave identically."""
    exe = f'"{sys.executable}"'
    return re.sub(r"^(?:python3|python)\b", lambda _m: exe, command)


def test_readme_instructions(
    root: Path,
    offline: bool = False,
    timeout: int = 60,
    keep_temp: bool = False,
) -> ReadmeTestReport:
    """Parse README.md and run safe commands inside an isolated copy of the repository."""
    root = root.resolve()
    readme_path: Path | None = None
    for name in ("README.md", "readme.md", "Readme.md"):
        candidate = root / name
        if candidate.is_file():
            readme_path = candidate
            break

    if not readme_path:
        return ReadmeTestReport(
            readme_file="(missing)",
            total_commands=0,
            passed=0,
            failed=0,
            skipped=0,
            verdict="No README.md found. Users are flying blind.",
        )

    extracted = extract_readme_commands(readme_path)
    temp_root = Path(tempfile.mkdtemp(prefix="womm-readme-"))
    work_dir = temp_root / "repo"

    def _ignore(_dir: str, names: list[str]) -> set[str]:
        return {n for n in names if n in IGNORED_DIRS}

    results: list[ReadmeCommandResult] = []
    try:
        shutil.copytree(root, work_dir, ignore=_ignore, dirs_exist_ok=True)
        env = dict(os.environ)
        env["PYTHONNOUSERSITE"] = "1"
        env["PYTHONUTF8"] = "1"

        for block_idx, lineno, lang, cmd in extracted:
            safe, reason = classify_command(cmd, offline=offline)
            if not safe:
                results.append(
                    ReadmeCommandResult(
                        block_index=block_idx,
                        line=lineno,
                        language=lang,
                        command=cmd,
                        status="SKIP",
                        reason=reason,
                    )
                )
                continue

            exec_cmd = _rewrite_python_command(cmd)
            t0 = time.monotonic()
            try:
                proc = subprocess.run(
                    exec_cmd,
                    cwd=str(work_dir),
                    env=env,
                    shell=True,
                    capture_output=True,
                    text=True,
                    encoding="utf-8",
                    errors="replace",
                    timeout=timeout,
                    check=False,
                )
                dur = round(time.monotonic() - t0, 2)
                combined = ((proc.stdout or "") + "\n" + (proc.stderr or "")).strip()
                if len(combined) > 500:
                    combined = combined[:500] + "\n...[truncated]"
                results.append(
                    ReadmeCommandResult(
                        block_index=block_idx,
                        line=lineno,
                        language=lang,
                        command=cmd,
                        status="PASS" if proc.returncode == 0 else "FAIL",
                        exit_code=proc.returncode,
                        duration_sec=dur,
                        reason="" if proc.returncode == 0 else f"Exited with code {proc.returncode}",
                        output_excerpt=combined,
                    )
                )
            except subprocess.TimeoutExpired:
                results.append(
                    ReadmeCommandResult(
                        block_index=block_idx,
                        line=lineno,
                        language=lang,
                        command=cmd,
                        status="FAIL",
                        exit_code=124,
                        duration_sec=round(time.monotonic() - t0, 2),
                        reason=f"Timed out after {timeout}s",
                    )
                )
    finally:
        if not keep_temp and temp_root.exists():
            shutil.rmtree(temp_root, ignore_errors=True)

    passed = sum(1 for r in results if r.status == "PASS")
    failed = sum(1 for r in results if r.status == "FAIL")
    skipped = sum(1 for r in results if r.status == "SKIP")
    return ReadmeTestReport(
        readme_file=readme_path.name,
        total_commands=len(results),
        passed=passed,
        failed=failed,
        skipped=skipped,
        verdict=readme_verdict(passed, failed, skipped),
        results=results,
    )
