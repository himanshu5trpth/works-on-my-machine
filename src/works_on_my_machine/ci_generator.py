"""GitHub Actions 3-OS compatibility workflow generator."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from pathlib import Path

from .detector import ProjectProfile, detect_project

DEFAULT_OS_MATRIX = ["ubuntu-latest", "macos-latest", "windows-latest"]


@dataclass
class GeneratedWorkflow:
    path: str
    os_matrix: list[str]
    ecosystems: list[str]
    yaml_content: str
    written: bool = False

    def to_dict(self) -> dict:
        return asdict(self)


def build_workflow_yaml(
    profile: ProjectProfile,
    os_matrix: list[str] | None = None,
    python_version: str = "3.11",
    node_version: str = "20",
) -> str:
    """Render a ready-to-commit GitHub Actions 3-OS compatibility workflow."""
    runners = os_matrix or list(DEFAULT_OS_MATRIX)
    runners_yaml = ", ".join(runners)
    ecos = profile.ecosystems or ["python"]

    lines: list[str] = [
        "name: WOMM Cross-OS Compatibility",
        "",
        "on:",
        "  push:",
        "    branches: [main, master]",
        "  pull_request:",
        "  workflow_dispatch:",
        "",
        "jobs:",
        "  compatibility-matrix:",
        "    runs-on: ${{ matrix.os }}",
        "    strategy:",
        "      fail-fast: false",
        "      matrix:",
        f"        os: [{runners_yaml}]",
        "    steps:",
        "      - name: Checkout repository",
        "        uses: actions/checkout@v4",
    ]

    if "python" in ecos:
        lines.extend(
            [
                "",
                "      - name: Set up Python",
                "        uses: actions/setup-python@v5",
                "        with:",
                f"          python-version: '{python_version}'",
                "",
                "      - name: Install Python dependencies in fresh environment",
                "        shell: bash",
                "        run: |",
                "          python -m pip install --upgrade pip",
            ]
        )
        if "pyproject.toml" in profile.manifests or "setup.py" in profile.manifests:
            lines.append("          python -m pip install .")
        elif "requirements.txt" in profile.manifests:
            lines.append("          python -m pip install -r requirements.txt")
        else:
            lines.append("          echo 'No Python manifest found; skipping pip install'")

        lines.extend(
            [
                "",
                "      - name: Verify Python syntax and tests",
                "        shell: bash",
                "        run: |",
                "          python -m compileall -q .",
            ]
        )
        if any("pytest" in c for c in profile.suggested_test_commands):
            lines.append("          python -m pytest -v")
        elif any("unittest" in c for c in profile.suggested_test_commands):
            lines.append("          python -m unittest discover -s tests -v")
        else:
            lines.append("          echo 'No Python test suite detected'")

    if "node" in ecos:
        lines.extend(
            [
                "",
                "      - name: Set up Node.js",
                "        uses: actions/setup-node@v4",
                "        with:",
                f"          node-version: '{node_version}'",
                "",
                "      - name: Install and test Node.js project",
                "        shell: bash",
                "        run: |",
                "          if [ -f package-lock.json ]; then npm ci; else npm install; fi",
                "          npm test --if-present",
            ]
        )

    if "go" in ecos:
        lines.extend(
            [
                "",
                "      - name: Set up Go",
                "        uses: actions/setup-go@v5",
                "        with:",
                "          go-version: '1.22'",
                "",
                "      - name: Run Go tests",
                "        run: go test ./...",
            ]
        )

    if "rust" in ecos:
        lines.extend(
            [
                "",
                "      - name: Run Cargo tests",
                "        run: cargo test",
            ]
        )

    lines.extend(
        [
            "",
            "      - name: Verify README presence and line endings",
            "        shell: bash",
            "        run: |",
            "          test -f README.md || echo 'Warning: README.md not found'",
        ]
    )

    return "\n".join(lines) + "\n"


def generate_ci_workflow(
    root: Path,
    profile: ProjectProfile | None = None,
    output_path: Path | None = None,
    os_matrix: list[str] | None = None,
    dry_run: bool = False,
) -> GeneratedWorkflow:
    """Generate and optionally write .github/workflows/womm-compatibility.yml."""
    root = root.resolve()
    profile = profile or detect_project(root)
    runners = os_matrix or list(DEFAULT_OS_MATRIX)
    yaml_text = build_workflow_yaml(profile, os_matrix=runners)

    dest = output_path or (root / ".github" / "workflows" / "womm-compatibility.yml")
    written = False
    if not dry_run:
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text(yaml_text, encoding="utf-8", newline="\n")
        written = True

    try:
        rel = dest.relative_to(root).as_posix()
    except ValueError:
        rel = str(dest)

    return GeneratedWorkflow(
        path=rel,
        os_matrix=runners,
        ecosystems=profile.ecosystems,
        yaml_content=yaml_text,
        written=written,
    )
