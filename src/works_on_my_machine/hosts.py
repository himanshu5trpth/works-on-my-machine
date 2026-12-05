"""Install the portable /womm skill into Claude, Antigravity, Codex, or Cursor workspaces."""

from __future__ import annotations

import shutil
from pathlib import Path

HOST_TARGETS = {
    "claude": Path(".claude") / "skills" / "womm",
    "antigravity": Path(".agents") / "skills" / "womm",
    "codex": Path(".codex") / "skills" / "womm",
    "cursor": Path(".cursor") / "skills" / "womm",
}


def find_skill_source() -> Path:
    """Locate bundled skills/womm directory relative to cwd, package, or checkout root."""
    candidates = [Path.cwd() / "skills" / "womm"]
    here = Path(__file__).resolve()
    candidates.extend(parent / "skills" / "womm" for parent in here.parents)
    for candidate in candidates:
        if (candidate / "SKILL.md").is_file():
            return candidate
    raise FileNotFoundError("Could not locate bundled skills/womm/SKILL.md.")


def install_for_host(host: str, workspace: Path, dry_run: bool = False) -> Path:
    """Copy skills/womm into the host's skill directory inside workspace."""
    key = host.lower().strip()
    if key not in HOST_TARGETS:
        raise ValueError(f"Unsupported host '{host}'. Choose from: {', '.join(sorted(HOST_TARGETS))}")

    src = find_skill_source()
    dest = workspace.resolve() / HOST_TARGETS[key]
    if not dry_run:
        if dest.exists():
            shutil.rmtree(dest)
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copytree(src, dest)
    return dest
