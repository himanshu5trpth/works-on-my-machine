"""Command-line interface for Works on My Machine (/womm)."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

from . import __app_name__, __tagline__, __version__
from .auditor import audit_project
from .ci_generator import DEFAULT_OS_MATRIX, generate_ci_workflow
from .detector import detect_project
from .fixer import apply_fixes
from .hosts import HOST_TARGETS, install_for_host
from .readme_tester import test_readme_instructions
from .reporter import render_report
from .sandbox import run_docker_linux_sandbox, run_local_sandbox
from .target import resolve_target
from .voice import PHASE_LINES


def _log(msg: str, verbose: bool) -> None:
    if verbose:
        print(f"[womm] {msg}", file=sys.stderr)


def _load_config(config_path: str | None) -> dict[str, Any]:
    if not config_path:
        return {}
    p = Path(config_path)
    if not p.is_file():
        raise FileNotFoundError(f"Config file not found: {p}")
    data = json.loads(p.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError("Config file must contain a JSON object.")
    return data


def _find_demo_project() -> Path:
    candidates = [Path.cwd() / "examples" / "broken-local-app"]
    here = Path(__file__).resolve()
    candidates.extend(parent / "examples" / "broken-local-app" for parent in here.parents)
    for candidate in candidates:
        if candidate.is_dir():
            return candidate
    raise FileNotFoundError("Bundled demo project examples/broken-local-app not found.")


def _write_or_print(content: str, output_path: str | None) -> None:
    if output_path:
        out = Path(output_path)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(content, encoding="utf-8", newline="\n")
    else:
        sys.stdout.write(content)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="womm",
        description=f"Works on My Machine (/womm) — {__tagline__}",
    )
    parser.add_argument("--version", action="version", version=f"{__app_name__} {__version__}")

    def add_common_flags(sub: argparse.ArgumentParser) -> None:
        sub.add_argument("--config", help="Path to JSON configuration file")
        sub.add_argument("--output", "-o", help="Write report output to a file instead of stdout")
        sub.add_argument(
            "--format",
            "-f",
            choices=("text", "json", "markdown", "html"),
            default="text",
            help="Output format (default: text)",
        )
        sub.add_argument("--verbose", "-v", action="store_true", help="Print progress messages to stderr")
        sub.add_argument("--keep-temp", action="store_true", help="Keep temporary clone/sandbox folders")

    subparsers = parser.add_subparsers(dest="command", required=True)

    # inspect
    p_inspect = subparsers.add_parser("inspect", help="Detect ecosystems, manifests, and install/test commands")
    p_inspect.add_argument("target", nargs="?", default=".", help="Local path, GitHub URL, or owner/repo")
    add_common_flags(p_inspect)

    # audit
    p_audit = subparsers.add_parser("audit", help="Scan for hardcoded paths, missing deps, and OS hazards")
    p_audit.add_argument("target", nargs="?", default=".", help="Local path, GitHub URL, or owner/repo")
    add_common_flags(p_audit)

    # sandbox
    p_sandbox = subparsers.add_parser("sandbox", help="Install and test in a fresh isolated environment")
    p_sandbox.add_argument("target", nargs="?", default=".", help="Local path, GitHub URL, or owner/repo")
    p_sandbox.add_argument("--offline", action="store_true", help="Skip network installs inside sandbox")
    p_sandbox.add_argument("--docker", action="store_true", help="Also run a fresh Linux Docker container check")
    add_common_flags(p_sandbox)

    # readme-test
    p_readme = subparsers.add_parser("readme-test", help="Execute safe README instructions inside an isolated copy")
    p_readme.add_argument("target", nargs="?", default=".", help="Local path, GitHub URL, or owner/repo")
    p_readme.add_argument("--offline", action="store_true", help="Skip network install commands in README")
    add_common_flags(p_readme)

    # fix
    p_fix = subparsers.add_parser("fix", help="Preview or apply safe compatibility fixes with backup")
    p_fix.add_argument("target", nargs="?", default=".", help="Local path to fix")
    p_fix.add_argument("--dry-run", action="store_true", help="Preview unified diffs without editing files")
    add_common_flags(p_fix)

    # ci-gen
    p_ci = subparsers.add_parser("ci-gen", help="Generate a 3-OS GitHub Actions compatibility workflow")
    p_ci.add_argument("target", nargs="?", default=".", help="Local path, GitHub URL, or owner/repo")
    p_ci.add_argument("--dry-run", action="store_true", help="Print workflow without writing to disk")
    p_ci.add_argument(
        "--os-matrix",
        default=",".join(DEFAULT_OS_MATRIX),
        help="Comma-separated runner list (default: ubuntu-latest,macos-latest,windows-latest)",
    )
    add_common_flags(p_ci)

    # run (full pipeline)
    p_run = subparsers.add_parser("run", help="Run full pipeline: inspect, audit, sandbox, readme-test, ci-gen, report")
    p_run.add_argument("target", nargs="?", default=".", help="Local path, GitHub URL, or owner/repo")
    p_run.add_argument("--offline", action="store_true", help="Run without network package installs")
    p_run.add_argument("--docker", action="store_true", help="Also run Linux Docker container sandbox")
    p_run.add_argument("--apply-fixes", action="store_true", help="Apply safe auto-fixes (otherwise dry-run preview)")
    p_run.add_argument("--write-ci", action="store_true", help="Write generated GitHub Actions workflow to repo")
    p_run.add_argument("--dry-run", action="store_true", help="Keep fix and CI steps read-only")
    p_run.add_argument(
        "--os-matrix",
        default=",".join(DEFAULT_OS_MATRIX),
        help="Comma-separated runner list",
    )
    add_common_flags(p_run)

    # demo
    p_demo = subparsers.add_parser("demo", help="Run an offline end-to-end demo on the bundled broken sample app")
    add_common_flags(p_demo)

    # install-host
    p_host = subparsers.add_parser("install-host", help="Install portable /womm skill into an AI host workspace")
    p_host.add_argument("host", choices=sorted(HOST_TARGETS.keys()), help="Target host platform")
    p_host.add_argument("--workspace", default=".", help="Target workspace directory")
    p_host.add_argument("--dry-run", action="store_true", help="Preview install path without copying files")

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.command == "install-host":
        dest = install_for_host(args.host, Path(args.workspace), dry_run=args.dry_run)
        prefix = "[dry-run] Would install" if args.dry_run else "Installed"
        print(f"{prefix} /womm skill for {args.host} at: {dest}")
        return 0

    cfg = _load_config(getattr(args, "config", None))
    verbose = bool(getattr(args, "verbose", False) or cfg.get("verbose", False))
    fmt = getattr(args, "format", None) or cfg.get("format", "text")
    output_path = getattr(args, "output", None) or cfg.get("output")
    keep_temp = bool(getattr(args, "keep_temp", False) or cfg.get("keep_temp", False))
    offline = bool(getattr(args, "offline", False) or cfg.get("offline", False))

    if args.command == "demo":
        demo_dir = _find_demo_project()
        _log("Running offline demo against bundled examples/broken-local-app", verbose)
        profile = detect_project(demo_dir)
        audit = audit_project(demo_dir, profile=profile)
        sb = run_local_sandbox(demo_dir, profile=profile, offline=True)
        readme = test_readme_instructions(demo_dir, offline=True)
        fix = apply_fixes(demo_dir, dry_run=True, profile=profile, audit=audit)
        ci = generate_ci_workflow(demo_dir, profile=profile, dry_run=True)
        payload = {
            "profile": profile.to_dict(),
            "audit": audit.to_dict(),
            "sandboxes": [sb.to_dict()],
            "readme": readme.to_dict(),
            "fix": fix.to_dict(),
            "ci": ci.to_dict(),
        }
        _write_or_print(render_report(payload, fmt=fmt), output_path)
        return 0

    resolved = resolve_target(args.target, verbose=verbose)
    try:
        payload: dict[str, Any] = {}
        _log(PHASE_LINES["inspect"], verbose)
        profile = detect_project(resolved.path)
        payload["profile"] = profile.to_dict()

        if args.command == "inspect":
            _write_or_print(render_report(payload, fmt=fmt), output_path)
            return 0

        if args.command == "audit":
            _log(PHASE_LINES["audit"], verbose)
            audit = audit_project(resolved.path, profile=profile)
            payload["audit"] = audit.to_dict()
            _write_or_print(render_report(payload, fmt=fmt), output_path)
            return 0

        if args.command == "sandbox":
            _log(PHASE_LINES["sandbox"], verbose)
            sandboxes = [run_local_sandbox(resolved.path, profile=profile, offline=offline, keep_temp=keep_temp).to_dict()]
            if getattr(args, "docker", False):
                sandboxes.append(run_docker_linux_sandbox(resolved.path, profile=profile, offline=offline).to_dict())
            payload["sandboxes"] = sandboxes
            _write_or_print(render_report(payload, fmt=fmt), output_path)
            return 0 if all(s["passed"] for s in sandboxes) else 1

        if args.command == "readme-test":
            _log(PHASE_LINES["readme"], verbose)
            readme = test_readme_instructions(resolved.path, offline=offline, keep_temp=keep_temp)
            payload["readme"] = readme.to_dict()
            _write_or_print(render_report(payload, fmt=fmt), output_path)
            return 0 if readme.failed == 0 else 1

        if args.command == "fix":
            _log(PHASE_LINES["fix"], verbose)
            audit = audit_project(resolved.path, profile=profile)
            fix = apply_fixes(resolved.path, dry_run=bool(args.dry_run), profile=profile, audit=audit)
            payload["audit"] = audit.to_dict()
            payload["fix"] = fix.to_dict()
            _write_or_print(render_report(payload, fmt=fmt), output_path)
            return 0

        if args.command == "ci-gen":
            _log(PHASE_LINES["ci"], verbose)
            runners = [r.strip() for r in args.os_matrix.split(",") if r.strip()]
            ci = generate_ci_workflow(resolved.path, profile=profile, os_matrix=runners, dry_run=bool(args.dry_run))
            payload["ci"] = ci.to_dict()
            if fmt == "text" and args.dry_run:
                _write_or_print(ci.yaml_content, output_path)
            else:
                _write_or_print(render_report(payload, fmt=fmt), output_path)
            return 0

        if args.command == "run":
            _log(PHASE_LINES["audit"], verbose)
            audit = audit_project(resolved.path, profile=profile)
            payload["audit"] = audit.to_dict()

            _log(PHASE_LINES["sandbox"], verbose)
            sandboxes = [run_local_sandbox(resolved.path, profile=profile, offline=offline, keep_temp=keep_temp).to_dict()]
            if getattr(args, "docker", False):
                sandboxes.append(run_docker_linux_sandbox(resolved.path, profile=profile, offline=offline).to_dict())
            payload["sandboxes"] = sandboxes

            _log(PHASE_LINES["readme"], verbose)
            readme = test_readme_instructions(resolved.path, offline=offline, keep_temp=keep_temp)
            payload["readme"] = readme.to_dict()

            _log(PHASE_LINES["fix"], verbose)
            fix_dry = bool(args.dry_run) or not bool(args.apply_fixes)
            fix = apply_fixes(resolved.path, dry_run=fix_dry, profile=profile, audit=audit)
            payload["fix"] = fix.to_dict()

            _log(PHASE_LINES["ci"], verbose)
            runners = [r.strip() for r in args.os_matrix.split(",") if r.strip()]
            ci_dry = bool(args.dry_run) or not bool(args.write_ci)
            ci = generate_ci_workflow(resolved.path, profile=profile, os_matrix=runners, dry_run=ci_dry)
            payload["ci"] = ci.to_dict()

            _log(PHASE_LINES["report"], verbose)
            _write_or_print(render_report(payload, fmt=fmt), output_path)
            return 0
    finally:
        resolved.cleanup(keep_temp=keep_temp)

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
