#!/usr/bin/env python3
"""Zero-install checkout launcher for Works on My Machine (/womm)."""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from works_on_my_machine.cli import main

if __name__ == "__main__":
    raise SystemExit(main())
