"""Target acquisition: resolves local paths or shallow-clones GitHub repositories."""

from __future__ import annotations

import re
import shutil
import subprocess
import tempfile
from dataclasses import dataclass
from pathlib import Path

GITHUB_URL_RE = re.compile(
    r"^(?:https?://github\.com/|git@github\.com:)([A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+?)(?:\.git)?/?$"
)
GITHUB_SHORTHAND_RE = re.compile(r"^([A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+)$")


@dataclass
class ResolvedTarget:
    """Represents a resolved local directory for analysis."""

    source: str
    path: Path
    is_remote: bool
    temp_dir: Path | None = None

    def cleanup(self, keep_temp: bool = False) -> None:
        if self.temp_dir and not keep_temp and self.temp_dir.exists():
            shutil.rmtree(self.temp_dir, ignore_errors=True)


def parse_github_url(target: str) -> str | None:
    """Return canonical HTTPS clone URL if target looks like a GitHub repo reference."""
    cleaned = target.strip()
    if not cleaned:
        return None
    m = GITHUB_URL_RE.match(cleaned)
    if m:
        return f"https://github.com/{m.group(1)}.git"
    # Only treat owner/repo as GitHub shorthand if it does not exist locally
    if GITHUB_SHORTHAND_RE.match(cleaned) and not Path(cleaned).exists():
        return f"https://github.com/{cleaned}.git"
    return None


def resolve_target(target: str | Path, verbose: bool = False) -> ResolvedTarget:
    """Resolve a local path or clone a GitHub repository into a clean temp folder."""
    raw = str(target).strip() or "."
    local_candidate = Path(raw).expanduser()
    if local_candidate.exists():
        resolved = local_candidate.resolve()
        if not resolved.is_dir():
            raise ValueError(f"Target path is not a directory: {resolved}")
        return ResolvedTarget(source=raw, path=resolved, is_remote=False)

    clone_url = parse_github_url(raw)
    if not clone_url:
        raise FileNotFoundError(
            f"Target '{raw}' does not exist locally and is not a valid GitHub URL or owner/repo."
        )

    git_bin = shutil.which("git")
    if not git_bin:
        raise RuntimeError(
            "git is required to clone a GitHub repository, but 'git' was not found on PATH."
        )

    temp_root = Path(tempfile.mkdtemp(prefix="womm-clone-"))
    dest = temp_root / "repo"
    cmd = [git_bin, "clone", "--depth", "1", clone_url, str(dest)]
    proc = subprocess.run(cmd, capture_output=True, text=True, check=False)
    if proc.returncode != 0:
        shutil.rmtree(temp_root, ignore_errors=True)
        stderr = (proc.stderr or proc.stdout or "").strip()
        raise RuntimeError(f"Failed to clone {clone_url}: {stderr}")

    return ResolvedTarget(source=clone_url, path=dest.resolve(), is_remote=True, temp_dir=temp_root)
