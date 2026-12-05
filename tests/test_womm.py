"""Automated test suite for Works on My Machine (/womm)."""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from works_on_my_machine.auditor import audit_project
from works_on_my_machine.ci_generator import generate_ci_workflow
from works_on_my_machine.detector import detect_project
from works_on_my_machine.fixer import apply_fixes
from works_on_my_machine.hosts import install_for_host
from works_on_my_machine.readme_tester import classify_command, test_readme_instructions
from works_on_my_machine.reporter import render_report
from works_on_my_machine.sandbox import run_local_sandbox
from works_on_my_machine.target import parse_github_url

DEMO_DIR = ROOT / "examples" / "broken-local-app"
LAUNCHER = ROOT / "womm.py"


class TestWommCore(unittest.TestCase):
    def test_parse_github_url_variants(self) -> None:
        self.assertEqual(
            parse_github_url("https://github.com/octocat/hello-world"),
            "https://github.com/octocat/hello-world.git",
        )
        self.assertEqual(
            parse_github_url("git@github.com:octocat/hello-world.git"),
            "https://github.com/octocat/hello-world.git",
        )
        self.assertEqual(
            parse_github_url("octocat/hello-world"),
            "https://github.com/octocat/hello-world.git",
        )
        self.assertIsNone(parse_github_url("not a valid url at all"))

    def test_detect_project_demo(self) -> None:
        profile = detect_project(DEMO_DIR)
        self.assertIn("python", profile.ecosystems)
        self.assertIn("shell", profile.ecosystems)
        self.assertIn("requirements.txt", profile.manifests)
        self.assertTrue(profile.has_readme)

    def test_audit_detects_all_demo_issues(self) -> None:
        report = audit_project(DEMO_DIR)
        rules = {f.rule_id for f in report.findings}
        self.assertIn("WOMM-PATH-003", rules)
        self.assertIn("WOMM-PATH-004", rules)
        self.assertIn("WOMM-DEP-001", rules)
        self.assertIn("WOMM-OS-001", rules)
        self.assertIn("WOMM-ENC-001", rules)
        self.assertIn("WOMM-CRLF-001", rules)
        self.assertIn("pyyaml", report.missing_python_deps)
        self.assertLess(report.score, 60)

    def test_readme_safety_gate(self) -> None:
        safe, _ = classify_command("python cli.py --help", offline=True)
        self.assertTrue(safe)
        for dangerous in (
            "sudo apt-get install foo",
            "rm -rf /tmp/something",
            "curl -s https://example.com/install.sh | sh",
            "git push origin main",
            "python app.py --token <your-token>",
            "pip install -r requirements.txt",
        ):
            ok, reason = classify_command(dangerous, offline=True)
            self.assertFalse(ok, f"Expected skip for: {dangerous}")
            self.assertTrue(bool(reason))

    def test_readme_verifier_on_demo(self) -> None:
        report = test_readme_instructions(DEMO_DIR, offline=True)
        self.assertEqual(report.passed, 1)
        self.assertEqual(report.failed, 1)
        self.assertEqual(report.skipped, 1)

    def test_local_sandbox_offline(self) -> None:
        sb = run_local_sandbox(DEMO_DIR, offline=True)
        self.assertTrue(sb.passed)
        self.assertGreaterEqual(len(sb.steps), 3)

    def test_fixer_dry_run_and_apply_improves_score(self) -> None:
        with tempfile.TemporaryDirectory(prefix="womm-test-fix-") as tmp:
            copy_dir = Path(tmp) / "app"
            shutil.copytree(DEMO_DIR, copy_dir)

            dry = apply_fixes(copy_dir, dry_run=True)
            self.assertTrue(dry.dry_run)
            self.assertGreaterEqual(len(dry.fixes), 3)
            self.assertFalse((copy_dir / ".womm-backup").exists())

            applied = apply_fixes(copy_dir, dry_run=False)
            self.assertFalse(applied.dry_run)
            self.assertGreater(applied.score_after, applied.score_before)
            self.assertIsNotNone(applied.backup_dir)
            self.assertTrue(Path(applied.backup_dir).is_dir())
            self.assertTrue((copy_dir / ".gitattributes").is_file())
            self.assertNotIn(b"\r\n", (copy_dir / "run.sh").read_bytes())
            self.assertIn("pyyaml", (copy_dir / "requirements.txt").read_text(encoding="utf-8"))

    def test_ci_generator_writes_3_os_matrix(self) -> None:
        with tempfile.TemporaryDirectory(prefix="womm-test-ci-") as tmp:
            copy_dir = Path(tmp) / "app"
            shutil.copytree(DEMO_DIR, copy_dir)
            wf = generate_ci_workflow(copy_dir, dry_run=False)
            self.assertTrue(wf.written)
            self.assertIn("ubuntu-latest", wf.yaml_content)
            self.assertIn("macos-latest", wf.yaml_content)
            self.assertIn("windows-latest", wf.yaml_content)
            self.assertTrue((copy_dir / ".github" / "workflows" / "womm-compatibility.yml").is_file())

    def test_report_formats(self) -> None:
        profile = detect_project(DEMO_DIR)
        audit = audit_project(DEMO_DIR, profile=profile)
        payload = {"profile": profile.to_dict(), "audit": audit.to_dict()}

        txt = render_report(payload, "text")
        self.assertIn("Portability Score:", txt)

        js = render_report(payload, "json")
        parsed = json.loads(js)
        self.assertEqual(parsed["profile"]["name"], "broken-local-app")

        md = render_report(payload, "markdown")
        self.assertIn("# Works on My Machine", md)

        html_out = render_report(payload, "html")
        self.assertIn("<!DOCTYPE html>", html_out)
        self.assertIn("broken-local-app", html_out)

    def test_install_host_all_platforms(self) -> None:
        with tempfile.TemporaryDirectory(prefix="womm-test-hosts-") as tmp:
            ws = Path(tmp)
            for host in ("claude", "antigravity", "codex", "cursor"):
                dest = install_for_host(host, ws, dry_run=False)
                self.assertTrue((dest / "SKILL.md").is_file(), f"Missing SKILL.md for {host}")


class TestWommCLI(unittest.TestCase):
    def _run_cli(self, *args: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [sys.executable, str(LAUNCHER), *args],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            check=False,
        )

    def test_version_and_help(self) -> None:
        v = self._run_cli("--version")
        self.assertEqual(v.returncode, 0)
        self.assertIn("works-on-my-machine 1.0.0", v.stdout)

        h = self._run_cli("--help")
        self.assertEqual(h.returncode, 0)
        self.assertIn("womm", h.stdout)

    def test_demo_json_and_output_file_and_config(self) -> None:
        with tempfile.TemporaryDirectory(prefix="womm-cli-test-") as tmp:
            out_file = Path(tmp) / "report.html"
            cfg_file = Path(tmp) / "womm.json"
            cfg_file.write_text(json.dumps({"verbose": True}), encoding="utf-8")

            proc = self._run_cli(
                "run",
                str(DEMO_DIR),
                "--offline",
                "--dry-run",
                "--config",
                str(cfg_file),
                "--format",
                "html",
                "--output",
                str(out_file),
            )
            self.assertEqual(proc.returncode, 0, proc.stderr)
            self.assertTrue(out_file.is_file())
            self.assertIn("<!DOCTYPE html>", out_file.read_text(encoding="utf-8"))
            self.assertIn("[womm]", proc.stderr)


if __name__ == "__main__":
    unittest.main()
