"""Safe, deterministic compatibility auto-fixer with unified diff preview and backup."""

from __future__ import annotations

import difflib
import re
import shutil
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path

from .auditor import AuditReport, audit_project
from .detector import ProjectProfile, detect_project

OPEN_CALL_RE = re.compile(
    r"""(?P<prefix>\bopen\s*\([^()\n]*?)(?P<close>\))"""
)
TMP_LITERAL_RE = re.compile(r"""(["'])/tmp/([A-Za-z0-9_./-]+)\1""")


@dataclass
class FileFix:
    file: str
    description: str
    diff: str
    applied: bool = False

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass
class FixReport:
    dry_run: bool
    backup_dir: str | None
    fixes: list[FileFix] = field(default_factory=list)
    score_before: int = 0
    score_after: int = 0

    def to_dict(self) -> dict:
        return {
            "dry_run": self.dry_run,
            "backup_dir": self.backup_dir,
            "score_before": self.score_before,
            "score_after": self.score_after,
            "fixes": [f.to_dict() for f in self.fixes],
        }


def _make_diff(rel_path: str, old_text: str, new_text: str) -> str:
    return "".join(
        difflib.unified_diff(
            old_text.splitlines(keepends=True),
            new_text.splitlines(keepends=True),
            fromfile=f"a/{rel_path}",
            tofile=f"b/{rel_path}",
        )
    )


def _fix_open_encoding(text: str) -> str:
    def _repl(match: re.Match[str]) -> str:
        prefix = match.group("prefix")
        if "encoding=" in prefix:
            return match.group(0)
        # Skip binary mode calls like open(p, "rb") or open(p, "wb")
        if re.search(r"""["'][rwxat+]*b[rwxat+]*["']""", prefix):
            return match.group(0)
        return f'{prefix}, encoding="utf-8")'

    return OPEN_CALL_RE.sub(_repl, text)


def _fix_tmp_paths(text: str) -> str:
    if not TMP_LITERAL_RE.search(text):
        return text
    updated = TMP_LITERAL_RE.sub(r'os.path.join(tempfile.gettempdir(), "\2")', text)
    if updated != text:
        needed: list[str] = []
        if not re.search(r"^\s*import\s+os\b", updated, re.MULTILINE):
            needed.append("import os")
        if not re.search(r"^\s*import\s+tempfile\b", updated, re.MULTILINE):
            needed.append("import tempfile")
        if needed:
            updated = "\n".join(needed) + "\n" + updated
    return updated


def apply_fixes(
    root: Path,
    dry_run: bool = True,
    profile: ProjectProfile | None = None,
    audit: AuditReport | None = None,
) -> FixReport:
    """Compute (and optionally apply) deterministic compatibility fixes."""
    root = root.resolve()
    profile = profile or detect_project(root)
    audit = audit or audit_project(root, profile=profile)

    proposed: dict[Path, tuple[str, str, list[str]]] = {}  # path -> (old_text, new_text, descriptions)
    binary_crlf_fixes: dict[Path, tuple[bytes, bytes]] = {}

    # 1. Missing Python dependencies -> requirements.txt
    if audit.missing_python_deps:
        req_path = root / "requirements.txt"
        old_req = req_path.read_text(encoding="utf-8", errors="replace") if req_path.is_file() else ""
        existing_lines = old_req.splitlines()
        additions: list[str] = []
        for dep in audit.missing_python_deps:
            if dep == "pywin32":
                additions.append('pywin32; sys_platform == "win32"')
            else:
                additions.append(dep)
        new_lines = existing_lines + [a for a in additions if a not in existing_lines]
        new_req = "\n".join(new_lines).rstrip() + "\n"
        if new_req != old_req:
            proposed[req_path] = (old_req, new_req, [f"Declare missing Python dependencies: {', '.join(audit.missing_python_deps)}"])

    # 2. Text-mode open() encoding & hardcoded /tmp/... in Python files
    files_for_enc = {f.file for f in audit.findings if f.rule_id == "WOMM-ENC-001"}
    files_for_tmp = {f.file for f in audit.findings if f.rule_id == "WOMM-PATH-004" and f.file.endswith(".py")}
    for rel in sorted(files_for_enc | files_for_tmp):
        fpath = root / rel
        if not fpath.is_file():
            continue
        old_text = fpath.read_text(encoding="utf-8", errors="replace")
        new_text = old_text
        descs: list[str] = []
        if rel in files_for_enc:
            candidate = _fix_open_encoding(new_text)
            if candidate != new_text:
                new_text = candidate
                descs.append("Add explicit encoding='utf-8' to text-mode open() calls")
        if rel in files_for_tmp:
            candidate = _fix_tmp_paths(new_text)
            if candidate != new_text:
                new_text = candidate
                descs.append("Replace hardcoded /tmp/ literals with tempfile.gettempdir()")
        if new_text != old_text:
            proposed[fpath] = (old_text, new_text, descs)

    # 3. CRLF shell scripts + .gitattributes
    crlf_files = sorted({f.file for f in audit.findings if f.rule_id == "WOMM-CRLF-001"})
    for rel in crlf_files:
        fpath = root / rel
        if fpath.is_file():
            raw = fpath.read_bytes()
            fixed = raw.replace(b"\r\n", b"\n")
            if fixed != raw:
                binary_crlf_fixes[fpath] = (raw, fixed)

    if crlf_files and not (root / ".gitattributes").is_file():
        ga_path = root / ".gitattributes"
        ga_content = "* text=auto\n*.sh text eol=lf\n*.bash text eol=lf\n*.ps1 text eol=crlf\n*.bat text eol=crlf\n"
        proposed[ga_path] = ("", ga_content, ["Create .gitattributes to enforce LF for shell scripts"])

    # Backup directory when applying
    backup_dir: Path | None = None
    if not dry_run and (proposed or binary_crlf_fixes):
        stamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
        backup_dir = root / ".womm-backup" / stamp
        backup_dir.mkdir(parents=True, exist_ok=True)

    fixes: list[FileFix] = []
    for fpath, (old_text, new_text, descs) in proposed.items():
        rel = fpath.relative_to(root).as_posix()
        diff = _make_diff(rel, old_text, new_text)
        applied = False
        if not dry_run:
            if backup_dir and fpath.is_file():
                bdest = backup_dir / rel
                bdest.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(fpath, bdest)
            fpath.parent.mkdir(parents=True, exist_ok=True)
            fpath.write_text(new_text, encoding="utf-8", newline="\n")
            applied = True
        fixes.append(FileFix(file=rel, description="; ".join(descs), diff=diff, applied=applied))

    for fpath, (_raw, fixed) in binary_crlf_fixes.items():
        rel = fpath.relative_to(root).as_posix()
        applied = False
        if not dry_run:
            if backup_dir and fpath.is_file():
                bdest = backup_dir / rel
                bdest.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(fpath, bdest)
            fpath.write_bytes(fixed)
            applied = True
        fixes.append(
            FileFix(
                file=rel,
                description="Normalize CRLF (\\r\\n) line endings to LF (\\n)",
                diff=f"--- a/{rel} (CRLF)\n+++ b/{rel} (LF)\n",
                applied=applied,
            )
        )

    score_after = audit.score
    if not dry_run and fixes:
        re_audit = audit_project(root)
        score_after = re_audit.score

    return FixReport(
        dry_run=dry_run,
        backup_dir=str(backup_dir) if backup_dir else None,
        fixes=fixes,
        score_before=audit.score,
        score_after=score_after,
    )
