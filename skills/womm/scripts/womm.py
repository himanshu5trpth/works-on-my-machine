#!/usr/bin/env python3
"""Portable skill launcher for Works on My Machine (/womm)."""

from __future__ import annotations

import sys
from pathlib import Path

HERE = Path(__file__).resolve()
for parent in HERE.parents:
    src = parent / "src"
    if (src / "works_on_my_machine").is_dir():
        if str(src) not in sys.path:
            sys.path.insert(0, str(src))
        break

from works_on_my_machine.cli import main

if __name__ == "__main__":
    raise SystemExit(main())
