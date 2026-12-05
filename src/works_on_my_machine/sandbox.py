"""Fresh, isolated sandbox runner (local venv/tempdir + optional Docker Linux container)."""

from __future__ import annotations

import os
import platform
import shutil
import subprocess
import sys
import tempfile
import time
import venv
from dataclasses import asdict, dataclass, field
from pathlib import Path

from .detector import IGNORED_DIRS, ProjectProfile, detect_project


@dataclass
class CommandRun:
    command: str
    exit_code: int
    duration_sec: float
    stdout_excerpt: str = ""
    stderr_excerpt: str = ""
    skipped: bool = False
    skip_reason: str = ""

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass
class SandboxResult:
    environment: str
    os_name: str
    python_version: str
    passed: bool
    steps: list[CommandRun] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "environment": self.environment,
            "os_name": self.os_name,
            "python_version": self.python_version,
            "passed": self.passed,
            "steps": [s.to_dict() for s in self.steps],
            "notes": self.notes,
        }


def _copy_repo_to_sandbox(src: Path, dst: Path) -> None:
    def _ignore(_dir: str, names: list[str]) -> set[str]:
        return {n for n in names if n in IGNORED_DIRS}

    shutil.copytree(src, dst, ignore=_ignore, dirs_exist_ok=True)


def _clean_env(venv_dir: Path | None = None) -> dict[str, str]:
    env = dict(os.environ)
    for var in ("PYTHONPATH", "PYTHONHOME", "VIRTUAL_ENV", "CONDA_PREFIX"):
        env.pop(var, None)
    env["PYTHONNOUSERSITE"] = "1"
    env["PYTHONUTF8"] = "1"
    if venv_dir is not None:
        bin_dir = venv_dir / ("Scripts" if os.name == "nt" else "bin")
        env["VIRTUAL_ENV"] = str(venv_dir)
        env["PATH"] = f"{bin_dir}{os.pathsep}{env.get('PATH', '')}"
    return env


def _venv_python(venv_dir: Path) -> Path:
    if os.name == "nt":
        return venv_dir / "Scripts" / "python.exe"
    return venv_dir / "bin" / "python"


def _excerpt(text: str, limit: int = 800) -> str:
    cleaned = text.strip()
    if len(cleaned) <= limit:
        return cleaned
    return cleaned[:limit] + "\n...[truncated]"


def _run_step(cmd: list[str] | str, cwd: Path, env: dict[str, str], shell: bool = False, timeout: int = 180) -> CommandRun:
    display = cmd if isinstance(cmd, str) else " ".join(cmd)
    start = time.monotonic()
    try:
        proc = subprocess.run(
            cmd,
            cwd=str(cwd),
            env=env,
            shell=shell,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
            check=False,
        )
        return CommandRun(
            command=display,
            exit_code=proc.returncode,
            duration_sec=round(time.monotonic() - start, 2),
            stdout_excerpt=_excerpt(proc.stdout),
            stderr_excerpt=_excerpt(proc.stderr),
        )
    except subprocess.TimeoutExpired:
        return CommandRun(
            command=display,
            exit_code=124,
            duration_sec=round(time.monotonic() - start, 2),
            stderr_excerpt=f"Command timed out after {timeout}s.",
        )
    except OSError as exc:
        return CommandRun(
            command=display,
            exit_code=127,
            duration_sec=round(time.monotonic() - start, 2),
            stderr_excerpt=str(exc),
        )


def run_local_sandbox(
    root: Path,
    profile: ProjectProfile | None = None,
    offline: bool = False,
    keep_temp: bool = False,
) -> SandboxResult:
    """Copy repo to a fresh temp folder, create an isolated venv, install, and run tests."""
    root = root.resolve()
    profile = profile or detect_project(root)
    os_label = platform.system().lower()
    py_ver = platform.python_version()

    temp_root = Path(tempfile.mkdtemp(prefix="womm-sandbox-"))
    work_dir = temp_root / "repo"
    venv_dir = temp_root / "venv"
    steps: list[CommandRun] = []
    notes: list[str] = []

    try:
        _copy_repo_to_sandbox(root, work_dir)
        py_exec = Path(sys.executable)
        env = _clean_env(None)

        if "python" in profile.ecosystems:
            t0 = time.monotonic()
            # Offline mode can skip pip bootstrap to keep isolated venv creation fast and network-free
            builder = venv.EnvBuilder(with_pip=not offline, clear=True)
            builder.create(str(venv_dir))
            py_exec = _venv_python(venv_dir)
            env = _clean_env(venv_dir)
            steps.append(
                CommandRun(
                    command=f"create isolated venv ({'no-pip offline' if offline else 'with pip'})",
                    exit_code=0,
                    duration_sec=round(time.monotonic() - t0, 2),
                    stdout_excerpt=f"Created clean venv at {venv_dir.name}",
                )
            )

            # Install step
            if offline:
                steps.append(
                    CommandRun(
                        command="pip install (skipped in --offline mode)",
                        exit_code=0,
                        duration_sec=0.0,
                        skipped=True,
                        skip_reason="Offline mode enabled; skipped network package installs.",
                    )
                )
            else:
                if (work_dir / "pyproject.toml").is_file() or (work_dir / "setup.py").is_file():
                    steps.append(_run_step([str(py_exec), "-m", "pip", "install", "--no-cache-dir", "."], work_dir, env))
                elif (work_dir / "requirements.txt").is_file():
                    steps.append(
                        _run_step(
                            [str(py_exec), "-m", "pip", "install", "--no-cache-dir", "-r", "requirements.txt"],
                            work_dir,
                            env,
                        )
                    )

            # Syntax & import smoke check across Python files
            compile_step = _run_step([str(py_exec), "-m", "compileall", "-q", "."], work_dir, env)
            steps.append(compile_step)

            # Run detected Python tests
            if (work_dir / "tests").is_dir():
                if not offline and "pytest" in profile.declared_python_deps:
                    steps.append(_run_step([str(py_exec), "-m", "pytest", "-q"], work_dir, env))
                else:
                    steps.append(
                        _run_step([str(py_exec), "-m", "unittest", "discover", "-s", "tests", "-v"], work_dir, env)
                    )
            else:
                notes.append("No tests/ directory found; ran syntax compileall check.")

        if "node" in profile.ecosystems:
            npm_bin = shutil.which("npm")
            if not npm_bin:
                notes.append("Node.js project detected, but 'npm' is not installed on this host.")
            elif offline:
                steps.append(
                    CommandRun(
                        command="npm install (skipped in --offline mode)",
                        exit_code=0,
                        duration_sec=0.0,
                        skipped=True,
                        skip_reason="Offline mode enabled.",
                    )
                )
            else:
                install_cmd = [npm_bin, "ci"] if (work_dir / "package-lock.json").is_file() else [npm_bin, "install"]
                steps.append(_run_step(install_cmd, work_dir, env))
                if any("npm test" in c for c in profile.suggested_test_commands):
                    steps.append(_run_step([npm_bin, "test"], work_dir, env))

        passed = all(s.skipped or s.exit_code == 0 for s in steps)
        return SandboxResult(
            environment=f"local-isolated-{os_label}",
            os_name=os_label,
            python_version=py_ver,
            passed=passed,
            steps=steps,
            notes=notes,
        )
    finally:
        if not keep_temp and temp_root.exists():
            shutil.rmtree(temp_root, ignore_errors=True)


def run_docker_linux_sandbox(
    root: Path,
    profile: ProjectProfile | None = None,
    offline: bool = False,
) -> SandboxResult:
    """Run an isolated Linux container check via Docker when available."""
    root = root.resolve()
    profile = profile or detect_project(root)
    docker_bin = shutil.which("docker")
    if not docker_bin:
        return SandboxResult(
            environment="docker-linux",
            os_name="linux",
            python_version="container",
            passed=False,
            notes=["Docker CLI not found on PATH; skipping Linux container sandbox."],
        )

    image = "python:3.11-slim" if "python" in profile.ecosystems else "node:20-slim"
    inner_script = (
        "cp -r /src /work && cd /work && python -m compileall -q ."
        if "python" in profile.ecosystems
        else "cp -r /src /work && cd /work && node --version"
    )
    if "python" in profile.ecosystems and not offline:
        if (root / "requirements.txt").is_file():
            inner_script += " && pip install --no-cache-dir -r requirements.txt"
        elif (root / "pyproject.toml").is_file():
            inner_script += " && pip install --no-cache-dir ."
        if (root / "tests").is_dir():
            inner_script += " && python -m unittest discover -s tests -v"

    cmd = [
        docker_bin,
        "run",
        "--rm",
        "-v",
        f"{root}:/src:ro",
        image,
        "sh",
        "-c",
        inner_script,
    ]
    step = _run_step(cmd, root, dict(os.environ), timeout=240)
    return SandboxResult(
        environment=f"docker-linux ({image})",
        os_name="linux",
        python_version="3.11-slim" if "python" in profile.ecosystems else "node-20-slim",
        passed=(step.exit_code == 0),
        steps=[step],
    )
