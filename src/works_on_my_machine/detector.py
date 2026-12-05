"""Ecosystem, manifest, and test-runner detection."""

from __future__ import annotations

import json
import re
import tomllib
from dataclasses import asdict, dataclass, field
from pathlib import Path

IGNORED_DIRS = {
    ".git",
    ".hg",
    ".svn",
    ".venv",
    "venv",
    "env",
    "__pycache__",
    "node_modules",
    ".mypy_cache",
    ".pytest_cache",
    ".ruff_cache",
    "dist",
    "build",
    "target",
    ".womm-backup",
    ".tox",
}


@dataclass
class ProjectProfile:
    """Detected project metadata, manifests, ecosystems, and commands."""

    name: str
    root: str
    ecosystems: list[str] = field(default_factory=list)
    manifests: list[str] = field(default_factory=list)
    declared_python_deps: list[str] = field(default_factory=list)
    declared_node_deps: list[str] = field(default_factory=list)
    python_requires: str | None = None
    node_engines: str | None = None
    has_readme: bool = False
    readme_path: str | None = None
    has_dockerfile: bool = False
    has_gitattributes: bool = False
    has_ci_workflows: list[str] = field(default_factory=list)
    suggested_install_commands: list[str] = field(default_factory=list)
    suggested_test_commands: list[str] = field(default_factory=list)
    file_counts: dict[str, int] = field(default_factory=dict)

    def to_dict(self) -> dict:
        return asdict(self)


def _normalize_pkg_name(raw: str) -> str:
    """Normalize a Python/Node package spec to its bare lowercase name."""
    token = raw.strip()
    if not token or token.startswith("#") or token.startswith("-"):
        return ""
    # Drop inline comments and environment markers
    token = token.split("#", 1)[0].split(";", 1)[0].strip()
    # Drop extras and version specifiers
    token = re.split(r"[<>=!~@\s\[]", token, maxsplit=1)[0].strip()
    return token.lower().replace("_", "-")


def _parse_requirements(path: Path) -> list[str]:
    deps: list[str] = []
    try:
        text = path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return deps
    for line in text.splitlines():
        name = _normalize_pkg_name(line)
        if name:
            deps.append(name)
    return deps


def _parse_pyproject(path: Path) -> tuple[list[str], str | None]:
    deps: list[str] = []
    py_req: str | None = None
    try:
        data = tomllib.loads(path.read_text(encoding="utf-8", errors="replace"))
    except Exception:
        return deps, py_req

    project = data.get("project") or {}
    py_req = project.get("requires-python")
    for item in project.get("dependencies") or []:
        name = _normalize_pkg_name(str(item))
        if name:
            deps.append(name)
    for group in (project.get("optional-dependencies") or {}).values():
        for item in group or []:
            name = _normalize_pkg_name(str(item))
            if name:
                deps.append(name)

    poetry = (data.get("tool") or {}).get("poetry") or {}
    for pkg in (poetry.get("dependencies") or {}).keys():
        if pkg.lower() != "python":
            deps.append(_normalize_pkg_name(pkg))
    for pkg in (poetry.get("dev-dependencies") or {}).keys():
        deps.append(_normalize_pkg_name(pkg))
    return sorted(set(d for d in deps if d)), py_req


def _parse_package_json(path: Path) -> tuple[list[str], str | None, bool]:
    deps: list[str] = []
    engines: str | None = None
    has_test_script = False
    try:
        data = json.loads(path.read_text(encoding="utf-8", errors="replace"))
    except Exception:
        return deps, engines, has_test_script

    for key in ("dependencies", "devDependencies", "peerDependencies", "optionalDependencies"):
        section = data.get(key) or {}
        if isinstance(section, dict):
            deps.extend(section.keys())
    eng = data.get("engines") or {}
    if isinstance(eng, dict) and eng.get("node"):
        engines = str(eng["node"])
    scripts = data.get("scripts") or {}
    if isinstance(scripts, dict):
        test_cmd = str(scripts.get("test") or "")
        if test_cmd and "no test specified" not in test_cmd.lower():
            has_test_script = True
    return sorted(set(deps)), engines, has_test_script


def iter_project_files(root: Path) -> list[Path]:
    """Walk project files while skipping build, cache, and VCS directories."""
    files: list[Path] = []
    for path in root.rglob("*"):
        if any(part in IGNORED_DIRS for part in path.relative_to(root).parts):
            continue
        if path.is_file():
            files.append(path)
    return files


def detect_project(root: Path) -> ProjectProfile:
    """Inspect a repository directory and build a ProjectProfile."""
    root = root.resolve()
    profile = ProjectProfile(name=root.name, root=str(root))
    files = iter_project_files(root)

    ext_counts: dict[str, int] = {}
    for f in files:
        ext = f.suffix.lower() or f.name.lower()
        ext_counts[ext] = ext_counts.get(ext, 0) + 1
    profile.file_counts = dict(sorted(ext_counts.items(), key=lambda kv: (-kv[1], kv[0]))[:12])

    # README detection
    for candidate in ("README.md", "readme.md", "Readme.md", "README.rst", "README.txt"):
        p = root / candidate
        if p.is_file():
            profile.has_readme = True
            profile.readme_path = candidate
            break

    profile.has_dockerfile = (root / "Dockerfile").is_file()
    profile.has_gitattributes = (root / ".gitattributes").is_file()

    wf_dir = root / ".github" / "workflows"
    if wf_dir.is_dir():
        profile.has_ci_workflows = sorted(
            p.name for p in wf_dir.iterdir() if p.is_file() and p.suffix.lower() in {".yml", ".yaml"}
        )

    py_deps: set[str] = set()
    ecosystems: set[str] = set()

    # Python manifests
    pyproject = root / "pyproject.toml"
    if pyproject.is_file():
        profile.manifests.append("pyproject.toml")
        ecosystems.add("python")
        deps, py_req = _parse_pyproject(pyproject)
        py_deps.update(deps)
        profile.python_requires = py_req

    for req_name in ("requirements.txt", "requirements-dev.txt", "requirements-test.txt"):
        req_path = root / req_name
        if req_path.is_file():
            profile.manifests.append(req_name)
            ecosystems.add("python")
            py_deps.update(_parse_requirements(req_path))

    for py_manifest in ("setup.py", "setup.cfg", "Pipfile", "environment.yml"):
        if (root / py_manifest).is_file():
            profile.manifests.append(py_manifest)
            ecosystems.add("python")

    if any(f.suffix == ".py" for f in files):
        ecosystems.add("python")

    # Node manifests
    pkg_json = root / "package.json"
    has_npm_test = False
    if pkg_json.is_file():
        profile.manifests.append("package.json")
        ecosystems.add("node")
        node_deps, engines, has_npm_test = _parse_package_json(pkg_json)
        profile.declared_node_deps = node_deps
        profile.node_engines = engines

    # Go & Rust & Shell
    if (root / "go.mod").is_file():
        profile.manifests.append("go.mod")
        ecosystems.add("go")
    if (root / "Cargo.toml").is_file():
        profile.manifests.append("Cargo.toml")
        ecosystems.add("rust")
    if (root / "Makefile").is_file():
        profile.manifests.append("Makefile")
    if any(f.suffix in {".sh", ".ps1", ".bat", ".cmd"} for f in files):
        ecosystems.add("shell")

    profile.ecosystems = sorted(ecosystems)
    profile.declared_python_deps = sorted(py_deps)

    # Suggested install & test commands
    if "python" in ecosystems:
        if "pyproject.toml" in profile.manifests or "setup.py" in profile.manifests:
            profile.suggested_install_commands.append("python -m pip install -e .")
        elif "requirements.txt" in profile.manifests:
            profile.suggested_install_commands.append("python -m pip install -r requirements.txt")

        has_tests_dir = (root / "tests").is_dir() or any(
            f.name.startswith("test_") and f.suffix == ".py" for f in files
        )
        if has_tests_dir:
            if "pytest" in py_deps or (root / "pytest.ini").is_file():
                profile.suggested_test_commands.append("python -m pytest")
            else:
                profile.suggested_test_commands.append("python -m unittest discover -s tests -v")

    if "node" in ecosystems:
        if (root / "package-lock.json").is_file():
            profile.suggested_install_commands.append("npm ci")
        else:
            profile.suggested_install_commands.append("npm install")
        if has_npm_test:
            profile.suggested_test_commands.append("npm test")

    if "go" in ecosystems:
        profile.suggested_install_commands.append("go mod download")
        profile.suggested_test_commands.append("go test ./...")

    if "rust" in ecosystems:
        profile.suggested_install_commands.append("cargo fetch")
        profile.suggested_test_commands.append("cargo test")

    return profile
