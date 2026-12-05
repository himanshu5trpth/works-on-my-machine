"""Compatibility report renderers: text, json, markdown, and self-contained offline HTML."""

from __future__ import annotations

import html
import json
from typing import Any

from .voice import BANNER


def render_text(payload: dict[str, Any]) -> str:
    """Render a terminal-friendly compatibility report."""
    lines: list[str] = [BANNER, "=" * 68]

    profile = payload.get("profile")
    if profile:
        lines.append(f"Project:    {profile.get('name')} ({profile.get('root')})")
        lines.append(f"Ecosystems: {', '.join(profile.get('ecosystems') or ['unknown'])}")
        lines.append(f"Manifests:  {', '.join(profile.get('manifests') or ['none'])}")
        lines.append("")

    audit = payload.get("audit")
    if audit:
        lines.append(f"Portability Score: {audit['score']}/100 — {audit['tier']}")
        lines.append(f"Verdict:           {audit['commentary']}")
        lines.append("OS Readiness:")
        for os_name, status in (audit.get("os_readiness") or {}).items():
            lines.append(f"  - {os_name.capitalize():<8}: {status}")
        if audit.get("missing_python_deps"):
            lines.append(f"Missing Python deps: {', '.join(audit['missing_python_deps'])}")
        if audit.get("missing_node_deps"):
            lines.append(f"Missing Node deps:   {', '.join(audit['missing_node_deps'])}")
        findings = audit.get("findings") or []
        lines.append(f"\nAudit Findings ({len(findings)}):")
        if not findings:
            lines.append("  None! Zero portability landmines detected.")
        for f in findings:
            lines.append(f"  [{f['severity'].upper():<6}] {f['rule_id']} {f['file']}:{f['line']} — {f['message']}")
            lines.append(f"           Fix: {f['suggestion']}")
        lines.append("")

    sandboxes = payload.get("sandboxes") or []
    if sandboxes:
        lines.append("Isolated Sandbox Runs:")
        for sb in sandboxes:
            badge = "PASS" if sb["passed"] else "FAIL"
            lines.append(f"  [{badge}] {sb['environment']} (Python {sb['python_version']})")
            for step in sb.get("steps") or []:
                st = "SKIP" if step.get("skipped") else ("PASS" if step["exit_code"] == 0 else f"FAIL({step['exit_code']})")
                lines.append(f"    - [{st}] {step['command']} ({step['duration_sec']}s)")
        lines.append("")

    readme = payload.get("readme")
    if readme:
        lines.append(f"README Verification ({readme['readme_file']}):")
        lines.append(f"  {readme['verdict']}")
        for r in readme.get("results") or []:
            extra = f" — {r['reason']}" if r.get("reason") else ""
            lines.append(f"  [{r['status']:<4}] L{r['line']}: {r['command']}{extra}")
        lines.append("")

    fix = payload.get("fix")
    if fix:
        mode = "DRY-RUN PREVIEW" if fix["dry_run"] else "APPLIED"
        lines.append(f"Auto-Fix ({mode}): {len(fix.get('fixes') or [])} file(s)")
        if not fix["dry_run"]:
            lines.append(f"  Score change: {fix['score_before']}/100 -> {fix['score_after']}/100")
            if fix.get("backup_dir"):
                lines.append(f"  Backup saved: {fix['backup_dir']}")
        for item in fix.get("fixes") or []:
            lines.append(f"  - {item['file']}: {item['description']}")
        lines.append("")

    ci = payload.get("ci")
    if ci:
        status = "written" if ci.get("written") else "preview"
        lines.append(f"GitHub Actions Workflow ({status}): {ci['path']}")
        lines.append(f"  Matrix: {', '.join(ci.get('os_matrix') or [])}")

    return "\n".join(lines).rstrip() + "\n"


def render_json(payload: dict[str, Any]) -> str:
    """Render machine-readable JSON report."""
    return json.dumps(payload, indent=2) + "\n"


def render_markdown(payload: dict[str, Any]) -> str:
    """Render a GitHub-ready Markdown compatibility report."""
    lines: list[str] = [
        "# Works on My Machine — Compatibility Report",
        "",
        "> *Congratulations. Now make it work on everyone else's.*",
        "",
    ]
    profile = payload.get("profile")
    if profile:
        lines.extend(
            [
                "## Project Summary",
                "",
                f"- **Project**: `{profile.get('name')}`",
                f"- **Ecosystems**: {', '.join(profile.get('ecosystems') or ['unknown'])}",
                f"- **Manifests**: {', '.join(profile.get('manifests') or ['none'])}",
                "",
            ]
        )

    audit = payload.get("audit")
    if audit:
        lines.extend(
            [
                f"## Portability Score: {audit['score']}/100 ({audit['tier']})",
                "",
                audit["commentary"],
                "",
                "| OS | Static Readiness |",
                "| --- | --- |",
            ]
        )
        for os_name, status in (audit.get("os_readiness") or {}).items():
            lines.append(f"| {os_name.capitalize()} | {status} |")
        lines.append("")

        findings = audit.get("findings") or []
        if findings:
            lines.extend(
                [
                    "### Findings",
                    "",
                    "| Severity | Rule | Location | Issue | Suggested Fix |",
                    "| --- | --- | --- | --- | --- |",
                ]
            )
            for f in findings:
                lines.append(
                    f"| `{f['severity']}` | `{f['rule_id']}` | `{f['file']}:{f['line']}` | {f['message']} | {f['suggestion']} |"
                )
            lines.append("")

    sandboxes = payload.get("sandboxes") or []
    if sandboxes:
        lines.extend(["## Isolated Sandbox Runs", ""])
        for sb in sandboxes:
            lines.append(f"### {sb['environment']} — **{'PASS' if sb['passed'] else 'FAIL'}**")
            lines.append("")
            for step in sb.get("steps") or []:
                st = "SKIP" if step.get("skipped") else ("PASS" if step["exit_code"] == 0 else f"FAIL ({step['exit_code']})")
                lines.append(f"- `{st}` `{step['command']}` ({step['duration_sec']}s)")
            lines.append("")

    readme = payload.get("readme")
    if readme:
        lines.extend(
            [
                f"## README Verification (`{readme['readme_file']}`)",
                "",
                readme["verdict"],
                "",
                "| Line | Status | Command | Notes |",
                "| --- | --- | --- | --- |",
            ]
        )
        for r in readme.get("results") or []:
            lines.append(f"| {r['line']} | `{r['status']}` | `{r['command']}` | {r.get('reason', '')} |")
        lines.append("")

    ci = payload.get("ci")
    if ci:
        lines.extend(
            [
                "## Generated GitHub Actions Workflow",
                "",
                f"Target path: `{ci['path']}` (`{', '.join(ci.get('os_matrix') or [])}`)",
                "",
                "```yaml",
                ci["yaml_content"].rstrip(),
                "```",
                "",
            ]
        )

    return "\n".join(lines).rstrip() + "\n"


def render_html(payload: dict[str, Any]) -> str:
    """Render a self-contained offline HTML compatibility dashboard."""
    profile = payload.get("profile") or {}
    audit = payload.get("audit") or {}
    readme = payload.get("readme") or {}
    sandboxes = payload.get("sandboxes") or []

    score = audit.get("score", 0)
    tier = html.escape(str(audit.get("tier", "Unknown")))
    commentary = html.escape(str(audit.get("commentary", "")))
    proj_name = html.escape(str(profile.get("name", "repository")))

    os_cards = []
    for os_name, status in (audit.get("os_readiness") or {}).items():
        cls = "pass" if status.startswith("PASS") else ("warn" if status.startswith("WARN") else "fail")
        os_cards.append(
            f'<div class="card {cls}"><strong>{html.escape(os_name.capitalize())}</strong><div>{html.escape(status)}</div></div>'
        )

    finding_rows = []
    for f in audit.get("findings") or []:
        finding_rows.append(
            "<tr>"
            f"<td><span class='pill {html.escape(f['severity'])}'>{html.escape(f['severity'])}</span></td>"
            f"<td><code>{html.escape(f['rule_id'])}</code></td>"
            f"<td><code>{html.escape(f['file'])}:{f['line']}</code></td>"
            f"<td>{html.escape(f['message'])}</td>"
            f"<td>{html.escape(f['suggestion'])}</td>"
            "</tr>"
        )

    readme_rows = []
    for r in readme.get("results") or []:
        cls = r["status"].lower()
        readme_rows.append(
            "<tr>"
            f"<td>L{r['line']}</td>"
            f"<td><span class='pill {cls}'>{html.escape(r['status'])}</span></td>"
            f"<td><code>{html.escape(r['command'])}</code></td>"
            f"<td>{html.escape(r.get('reason', ''))}</td>"
            "</tr>"
        )

    sb_items = []
    for sb in sandboxes:
        cls = "pass" if sb["passed"] else "fail"
        sb_items.append(
            f"<li><span class='pill {cls}'>{'PASS' if sb['passed'] else 'FAIL'}</span> "
            f"<strong>{html.escape(sb['environment'])}</strong> ({len(sb.get('steps') or [])} steps)</li>"
        )

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>WOMM Report — {proj_name}</title>
<style>
  body {{ font-family: system-ui, -apple-system, Segoe UI, Roboto, sans-serif; background: #0f172a; color: #e2e8f0; margin: 0; padding: 32px; }}
  .wrap {{ max-width: 1080px; margin: 0 auto; }}
  h1 {{ margin: 0 0 4px; font-size: 28px; }}
  .tag {{ color: #94a3b8; font-style: italic; margin-bottom: 24px; }}
  .hero {{ display: flex; gap: 20px; align-items: center; background: #1e293b; border-radius: 14px; padding: 20px 24px; margin-bottom: 24px; }}
  .score {{ font-size: 44px; font-weight: 800; color: #38bdf8; min-width: 120px; }}
  .grid {{ display: grid; grid-template-columns: repeat(3, 1fr); gap: 12px; margin-bottom: 24px; }}
  .card {{ background: #1e293b; border-radius: 10px; padding: 14px 16px; border-left: 5px solid #64748b; }}
  .card.pass {{ border-left-color: #22c55e; }}
  .card.warn {{ border-left-color: #f59e0b; }}
  .card.fail {{ border-left-color: #ef4444; }}
  table {{ width: 100%; border-collapse: collapse; background: #1e293b; border-radius: 10px; overflow: hidden; margin-bottom: 24px; }}
  th, td {{ text-align: left; padding: 10px 12px; border-bottom: 1px solid #334155; font-size: 13px; vertical-align: top; }}
  th {{ background: #0b1220; color: #94a3b8; text-transform: uppercase; font-size: 11px; letter-spacing: 0.05em; }}
  code {{ background: #0b1220; padding: 2px 5px; border-radius: 4px; color: #7dd3fc; }}
  .pill {{ display: inline-block; padding: 2px 8px; border-radius: 999px; font-size: 11px; font-weight: 700; text-transform: uppercase; }}
  .pill.high, .pill.fail {{ background: #7f1d1d; color: #fecaca; }}
  .pill.medium, .pill.warn, .pill.skip {{ background: #78350f; color: #fde68a; }}
  .pill.low, .pill.pass {{ background: #14532d; color: #bbf7d0; }}
</style>
</head>
<body>
<div class="wrap">
  <h1>Works on My Machine — {proj_name}</h1>
  <div class="tag">Congratulations. Now make it work on everyone else's.</div>
  <div class="hero">
    <div class="score">{score}/100</div>
    <div>
      <div style="font-size:20px;font-weight:700;">{tier}</div>
      <div style="color:#cbd5e1;margin-top:4px;">{commentary}</div>
    </div>
  </div>
  <div class="grid">{''.join(os_cards)}</div>
  <h2>Audit Findings</h2>
  <table>
    <thead><tr><th>Severity</th><th>Rule</th><th>Location</th><th>Issue</th><th>Fix</th></tr></thead>
    <tbody>{''.join(finding_rows) or '<tr><td colspan="5">No findings.</td></tr>'}</tbody>
  </table>
  <h2>Isolated Sandboxes</h2>
  <ul>{''.join(sb_items) or '<li>No sandbox run recorded.</li>'}</ul>
  <h2>README Verification</h2>
  <p>{html.escape(str(readme.get('verdict', 'Not run.')))}</p>
  <table>
    <thead><tr><th>Line</th><th>Status</th><th>Command</th><th>Notes</th></tr></thead>
    <tbody>{''.join(readme_rows) or '<tr><td colspan="4">No README commands recorded.</td></tr>'}</tbody>
  </table>
</div>
</body>
</html>
"""


def render_report(payload: dict[str, Any], fmt: str = "text") -> str:
    """Dispatch report rendering by format."""
    if fmt == "json":
        return render_json(payload)
    if fmt == "markdown":
        return render_markdown(payload)
    if fmt == "html":
        return render_html(payload)
    return render_text(payload)
