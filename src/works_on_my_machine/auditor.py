"""Static portability and compatibility auditor.

Finds hardcoded paths, undeclared dependencies, OS-only APIs/commands,
encoding hazards, CRLF shell scripts, and case-sensitivity collisions.
"""

from __future__ import annotations

import ast
import json
import re
import sys
from dataclasses import asdict, dataclass, field
from pathlib import Path

from .detector import ProjectProfile, detect_project, iter_project_files
from .voice import verdict_for_score

TEXT_EXTENSIONS = {
    ".py", ".js", ".ts", ".jsx", ".tsx", ".mjs", ".cjs",
    ".sh", ".bash", ".zsh", ".ps1", ".bat", ".cmd",
    ".json", ".toml", ".yaml", ".yml", ".ini", ".cfg", ".env",
    ".txt", ".md", ".go", ".rs", ".rb", ".java", ".c", ".cpp", ".h",
    ".dockerfile",
}

DEFAULT_IMPORT_MAP = {
    "cv2": "opencv-python",
    "pil": "pillow",
    "yaml": "pyyaml",
    "sklearn": "scikit-learn",
    "bs4": "beautifulsoup4",
    "dotenv": "python-dotenv",
    "dateutil": "python-dateutil",
    "crypto": "pycryptodome",
    "jose": "python-jose",
    "jwt": "pyjwt",
    "serial": "pyserial",
    "usb": "pyusb",
    "git": "gitpython",
    "magic": "python-magic",
    "docx": "python-docx",
    "pptx": "python-pptx",
    "fitz": "pymupdf",
    "google": "google-api-python-client",
    "attr": "attrs",
    "wx": "wxpython",
    "win32api": "pywin32",
    "win32con": "pywin32",
    "win32gui": "pywin32",
    "pythoncom": "pywin32",
}

POSIX_ONLY_IMPORTS = {"fcntl", "termios", "tty", "pty", "pwd", "grp", "resource", "syslog", "posix"}
WINDOWS_ONLY_IMPORTS = {"msvcrt", "winreg", "winsound", "win32api", "win32con", "win32gui", "pythoncom"}

NODE_BUILTINS = {
    "assert", "buffer", "child_process", "cluster", "console", "constants", "crypto",
    "dgram", "dns", "domain", "events", "fs", "http", "http2", "https", "inspector",
    "module", "net", "os", "path", "perf_hooks", "process", "punycode", "querystring",
    "readline", "repl", "stream", "string_decoder", "timers", "tls", "tty", "url",
    "util", "v8", "vm", "worker_threads", "zlib",
}

HARDCODED_PATH_PATTERNS = [
    ("WOMM-PATH-001", "high", re.compile(r"""(?<![A-Za-z0-9_])(/Users/[A-Za-z0-9_.-]+(?:/[^\s"'`]+)?)"""),
     "Hardcoded macOS user home path", "Use pathlib.Path.home() or an environment variable instead."),
    ("WOMM-PATH-002", "high", re.compile(r"""(?<![A-Za-z0-9_])(/home/[A-Za-z0-9_.-]+(?:/[^\s"'`]+)?)"""),
     "Hardcoded Linux user home path", "Use pathlib.Path.home() or an environment variable instead."),
    ("WOMM-PATH-003", "high", re.compile(r"""([A-Za-z]:\\(?:Users|Documents and Settings)\\[^\s"'`]+)"""),
     "Hardcoded Windows user path", "Use pathlib.Path.home() or os.path.expanduser('~') instead."),
    ("WOMM-PATH-004", "medium", re.compile(r"""(["'])(/tmp/[A-Za-z0-9_./-]+)\1"""),
     "Hardcoded POSIX /tmp path", "Use tempfile.gettempdir() so Windows and custom TMPDIR work."),
]

POSIX_SHELL_RE = re.compile(r"""\b(?:rm\s+-rf|chmod\s+\+x|export\s+[A-Z_][A-Z0-9_]*=)""")
JS_IMPORT_RE = re.compile(r"""(?:import\s+.*?\s+from\s+|require\s*\(\s*)["']([^"']+)["']""")

SEVERITY_WEIGHTS = {"high": 12, "medium": 6, "low": 2}


@dataclass
class AuditFinding:
    rule_id: str
    severity: str
    category: str
    file: str
    line: int
    message: str
    suggestion: str
    affected_os: list[str] = field(default_factory=list)
    snippet: str = ""
    autofixable: bool = False

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass
class AuditReport:
    project_name: str
    score: int
    tier: str
    commentary: str
    os_readiness: dict[str, str]
    findings: list[AuditFinding] = field(default_factory=list)
    missing_python_deps: list[str] = field(default_factory=list)
    missing_node_deps: list[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "project_name": self.project_name,
            "score": self.score,
            "tier": self.tier,
            "commentary": self.commentary,
            "os_readiness": self.os_readiness,
            "missing_python_deps": self.missing_python_deps,
            "missing_node_deps": self.missing_node_deps,
            "findings": [f.to_dict() for f in self.findings],
        }


def _load_import_map(extra_catalog: Path | None = None) -> dict[str, str]:
    mapping = dict(DEFAULT_IMPORT_MAP)
    if extra_catalog and extra_catalog.is_file():
        try:
            data = json.loads(extra_catalog.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                mapping.update({k.lower(): str(v).lower() for k, v in data.items()})
        except Exception:
            pass
    return mapping


def _collect_local_py_modules(root: Path, files: list[Path]) -> set[str]:
    names: set[str] = set()
    for f in files:
        if f.suffix == ".py":
            rel = f.relative_to(root)
            names.add(f.stem)
            if len(rel.parts) >= 2:
                names.add(rel.parts[0])
                if rel.parts[0] == "src" and len(rel.parts) >= 3:
                    names.add(rel.parts[1])
    return names


def _check_python_file(
    rel_path: str,
    text: str,
    local_modules: set[str],
    declared_py: set[str],
    import_map: dict[str, str],
    findings: list[AuditFinding],
    missing_py: set[str],
) -> None:
    try:
        tree = ast.parse(text, filename=rel_path)
    except SyntaxError:
        return

    stdlib = set(sys.stdlib_module_names) | {"__future__", "typing_extensions"}
    lines = text.splitlines()

    for node in ast.walk(tree):
        # 1. Imports
        if isinstance(node, (ast.Import, ast.ImportFrom)):
            if isinstance(node, ast.ImportFrom) and node.level > 0:
                continue
            mod_names = (
                [alias.name.split(".")[0] for alias in node.names]
                if isinstance(node, ast.Import)
                else ([node.module.split(".")[0]] if node.module else [])
            )
            for mod in mod_names:
                mod_lower = mod.lower()
                if mod_lower in POSIX_ONLY_IMPORTS:
                    findings.append(
                        AuditFinding(
                            rule_id="WOMM-OS-001",
                            severity="high",
                            category="os-specific",
                            file=rel_path,
                            line=getattr(node, "lineno", 1),
                            message=f"POSIX-only module '{mod}' imported unconditionally.",
                            suggestion="Guard with `if sys.platform != 'win32':` or use a cross-platform alternative.",
                            affected_os=["windows"],
                            snippet=lines[node.lineno - 1].strip() if node.lineno <= len(lines) else "",
                        )
                    )
                elif mod_lower in WINDOWS_ONLY_IMPORTS:
                    findings.append(
                        AuditFinding(
                            rule_id="WOMM-OS-002",
                            severity="high",
                            category="os-specific",
                            file=rel_path,
                            line=getattr(node, "lineno", 1),
                            message=f"Windows-only module '{mod}' imported unconditionally.",
                            suggestion="Guard with `if sys.platform == 'win32':` and add environment markers.",
                            affected_os=["linux", "macos"],
                            snippet=lines[node.lineno - 1].strip() if node.lineno <= len(lines) else "",
                        )
                    )

                if mod in stdlib or mod in local_modules or mod.startswith("_"):
                    continue
                pkg = import_map.get(mod_lower, mod_lower).replace("_", "-")
                if pkg not in declared_py and mod_lower.replace("_", "-") not in declared_py:
                    missing_py.add(pkg)
                    findings.append(
                        AuditFinding(
                            rule_id="WOMM-DEP-001",
                            severity="high",
                            category="missing-dependency",
                            file=rel_path,
                            line=getattr(node, "lineno", 1),
                            message=f"Undeclared Python dependency '{pkg}' (imported as '{mod}').",
                            suggestion=f"Add '{pkg}' to requirements.txt or pyproject.toml.",
                            affected_os=["linux", "macos", "windows"],
                            snippet=lines[node.lineno - 1].strip() if node.lineno <= len(lines) else "",
                            autofixable=True,
                        )
                    )

        # 2. open(...) without encoding in text mode
        elif isinstance(node, ast.Call):
            func_name = ""
            if isinstance(node.func, ast.Name):
                func_name = node.func.id
            elif isinstance(node.func, ast.Attribute):
                func_name = node.func.attr

            if func_name == "open":
                kw_names = {kw.arg for kw in node.keywords}
                mode_val = "r"
                if len(node.args) >= 2 and isinstance(node.args[1], ast.Constant) and isinstance(node.args[1].value, str):
                    mode_val = node.args[1].value
                for kw in node.keywords:
                    if kw.arg == "mode" and isinstance(kw.value, ast.Constant) and isinstance(kw.value.value, str):
                        mode_val = kw.value.value
                if "b" not in mode_val and "encoding" not in kw_names:
                    findings.append(
                        AuditFinding(
                            rule_id="WOMM-ENC-001",
                            severity="medium",
                            category="encoding",
                            file=rel_path,
                            line=getattr(node, "lineno", 1),
                            message="Text-mode open() call omits explicit encoding='utf-8'.",
                            suggestion="Pass encoding='utf-8' so Windows (cp1252) does not crash on UTF-8 text.",
                            affected_os=["windows"],
                            snippet=lines[node.lineno - 1].strip() if node.lineno <= len(lines) else "",
                            autofixable=True,
                        )
                    )

            # 3. os.fork / os.getuid
            if isinstance(node.func, ast.Attribute) and isinstance(node.func.value, ast.Name):
                if node.func.value.id == "os" and node.func.attr in {"fork", "getuid", "geteuid", "chown"}:
                    findings.append(
                        AuditFinding(
                            rule_id="WOMM-OS-003",
                            severity="high",
                            category="os-specific",
                            file=rel_path,
                            line=getattr(node, "lineno", 1),
                            message=f"os.{node.func.attr}() is not available on Windows.",
                            suggestion="Use multiprocessing/subprocess or guard with platform checks.",
                            affected_os=["windows"],
                            snippet=lines[node.lineno - 1].strip() if node.lineno <= len(lines) else "",
                        )
                    )


def _check_js_file(
    rel_path: str,
    text: str,
    declared_node: set[str],
    findings: list[AuditFinding],
    missing_node: set[str],
) -> None:
    for idx, line in enumerate(text.splitlines(), start=1):
        for match in JS_IMPORT_RE.finditer(line):
            spec = match.group(1)
            if spec.startswith(".") or spec.startswith("/") or spec.startswith("node:"):
                continue
            pkg = "/".join(spec.split("/")[:2]) if spec.startswith("@") else spec.split("/")[0]
            if pkg in NODE_BUILTINS:
                continue
            if declared_node and pkg not in declared_node:
                missing_node.add(pkg)
                findings.append(
                    AuditFinding(
                        rule_id="WOMM-DEP-002",
                        severity="high",
                        category="missing-dependency",
                        file=rel_path,
                        line=idx,
                        message=f"Undeclared Node.js dependency '{pkg}'.",
                        suggestion=f"Add '{pkg}' to package.json dependencies.",
                        affected_os=["linux", "macos", "windows"],
                        snippet=line.strip(),
                    )
                )


def audit_project(
    root: Path,
    profile: ProjectProfile | None = None,
    import_map_path: Path | None = None,
) -> AuditReport:
    """Run all static portability and compatibility checks on a repository."""
    root = root.resolve()
    profile = profile or detect_project(root)
    files = iter_project_files(root)
    import_map = _load_import_map(import_map_path)
    local_py_modules = _collect_local_py_modules(root, files)
    declared_py = set(profile.declared_python_deps)
    declared_node = set(profile.declared_node_deps)

    findings: list[AuditFinding] = []
    missing_py: set[str] = set()
    missing_node: set[str] = set()

    # Case-sensitivity collision check (critical for macOS/Windows -> Linux)
    seen_lower: dict[str, str] = {}
    for f in files:
        rel = f.relative_to(root).as_posix()
        key = rel.lower()
        if key in seen_lower and seen_lower[key] != rel:
            findings.append(
                AuditFinding(
                    rule_id="WOMM-CASE-001",
                    severity="high",
                    category="filesystem",
                    file=rel,
                    line=1,
                    message=f"Case-only filename collision with '{seen_lower[key]}'.",
                    suggestion="Rename one file so case-insensitive macOS/Windows and case-sensitive Linux agree.",
                    affected_os=["linux", "macos", "windows"],
                )
            )
        else:
            seen_lower[key] = rel

    # Per-file checks
    for f in files:
        rel = f.relative_to(root).as_posix()
        ext = f.suffix.lower()

        # CRLF check for shell scripts
        if ext in {".sh", ".bash", ".zsh"}:
            try:
                raw_bytes = f.read_bytes()
            except OSError:
                continue
            if b"\r\n" in raw_bytes:
                findings.append(
                    AuditFinding(
                        rule_id="WOMM-CRLF-001",
                        severity="high",
                        category="line-endings",
                        file=rel,
                        line=1,
                        message="Shell script uses Windows CRLF (\\r\\n) line endings.",
                        suggestion="Convert to LF and enforce `*.sh text eol=lf` in .gitattributes.",
                        affected_os=["linux", "macos"],
                        autofixable=True,
                    )
                )

        if ext not in TEXT_EXTENSIONS and f.name.lower() not in {"dockerfile", "makefile"}:
            continue

        try:
            text = f.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue

        # Hardcoded path scans (skip documentation markdown examples of paths? Keep code/config/scripts)
        if ext != ".md":
            for idx, line in enumerate(text.splitlines(), start=1):
                for rule_id, sev, regex, msg, sug in HARDCODED_PATH_PATTERNS:
                    m = regex.search(line)
                    if m:
                        findings.append(
                            AuditFinding(
                                rule_id=rule_id,
                                severity=sev,
                                category="hardcoded-path",
                                file=rel,
                                line=idx,
                                message=f"{msg}: {m.group(0)}",
                                suggestion=sug,
                                affected_os=["linux", "macos", "windows"],
                                snippet=line.strip(),
                                autofixable=(rule_id == "WOMM-PATH-004" and ext == ".py"),
                            )
                        )
                if ext in {".py", ".js", ".ts"} and POSIX_SHELL_RE.search(line):
                    findings.append(
                        AuditFinding(
                            rule_id="WOMM-OS-004",
                            severity="medium",
                            category="os-specific",
                            file=rel,
                            line=idx,
                            message="POSIX-only shell command embedded in source code.",
                            suggestion="Use pathlib/shutil/os.environ instead of POSIX shell commands.",
                            affected_os=["windows"],
                            snippet=line.strip(),
                        )
                    )

        if ext == ".py":
            _check_python_file(rel, text, local_py_modules, declared_py, import_map, findings, missing_py)
        elif ext in {".js", ".ts", ".jsx", ".tsx", ".mjs", ".cjs"}:
            _check_js_file(rel, text, declared_node, findings, missing_node)

    # Deduplicate identical (rule_id, file, line, message)
    deduped: list[AuditFinding] = []
    seen_keys: set[tuple[str, str, int, str]] = set()
    for item in findings:
        key = (item.rule_id, item.file, item.line, item.message)
        if key not in seen_keys:
            seen_keys.add(key)
            deduped.append(item)

    penalty = sum(SEVERITY_WEIGHTS.get(f.severity, 3) for f in deduped)
    score = max(0, min(100, 100 - penalty))
    tier, commentary = verdict_for_score(score)

    # Per-OS readiness summary
    os_readiness: dict[str, str] = {}
    for target_os in ("linux", "macos", "windows"):
        os_high = sum(1 for f in deduped if target_os in f.affected_os and f.severity == "high")
        os_med = sum(1 for f in deduped if target_os in f.affected_os and f.severity == "medium")
        if os_high > 0:
            os_readiness[target_os] = f"FAIL ({os_high} high, {os_med} medium)"
        elif os_med > 0:
            os_readiness[target_os] = f"WARN ({os_med} medium)"
        else:
            os_readiness[target_os] = "PASS"

    return AuditReport(
        project_name=profile.name,
        score=score,
        tier=tier,
        commentary=commentary,
        os_readiness=os_readiness,
        findings=deduped,
        missing_python_deps=sorted(missing_py),
        missing_node_deps=sorted(missing_node),
    )
