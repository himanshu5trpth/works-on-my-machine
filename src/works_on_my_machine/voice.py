"""Personality layer for Works on My Machine (/womm).

Quirky, sarcastic, and intelligent commentary paired with clear, actionable diagnostics.
"""

from __future__ import annotations

BANNER = (
    "Works on My Machine (/womm)\n"
    "Congratulations. Now make it work on everyone else's."
)

PHASE_LINES = {
    "inspect": "Inspecting the crime scene (ecosystem, manifests, and runtime assumptions)...",
    "audit": "Hunting hardcoded paths, ghost dependencies, and OS-specific landmines...",
    "sandbox": "Spinning up a fresh, amnesia-grade environment with none of your laptop's secrets...",
    "readme": "Running your README instructions literally, like a brand-new user with zero psychic powers...",
    "fix": "Applying surgical compatibility fixes (with a backup, because optimism is not a rollback plan)...",
    "ci": "Generating a 3-OS GitHub Actions matrix so Windows, macOS, and Linux can all judge you equally...",
    "report": "Compiling the verified compatibility report...",
}


def verdict_for_score(score: int) -> tuple[str, str]:
    """Return (tier_label, sarcastic_commentary) for a 0-100 portability score."""
    if score >= 90:
        return (
            "Actually Portable",
            "Suspiciously clean. This might genuinely survive another human's laptop.",
        )
    if score >= 70:
        return (
            "Mostly Civilized",
            "Close to portable, with a few classic 'it ran on Tuesday' leftovers.",
        )
    if score >= 40:
        return (
            "Works If You Squint",
            "Depends heavily on your exact username, OS quirks, or ambient global packages.",
        )
    return (
        "Certified 'Works on My Laptop'",
        "Do not ship this without also mailing your laptop to every user.",
    )


def readme_verdict(passed: int, failed: int, skipped: int) -> str:
    """Short witty verdict for README verification."""
    if failed == 0 and passed > 0:
        return f"Miracle confirmed: all {passed} runnable README command(s) passed ({skipped} gated/skipped)."
    if failed == 0 and passed == 0:
        return f"No runnable README commands found ({skipped} gated/skipped). Bold move: no instructions, no bugs."
    return (
        f"README reality check: {passed} passed, {failed} failed, {skipped} skipped. "
        "New users would have opened an issue by step 2."
    )
