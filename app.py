#!/usr/bin/env python3
"""Root-level convenience launcher delegating to irctc-whatsapp-bot/app.py."""
from __future__ import annotations

import runpy
import sys
from pathlib import Path

TARGET = Path(__file__).resolve().parent / "irctc-whatsapp-bot" / "app.py"

if __name__ == "__main__":
    sys.argv[0] = str(TARGET)
    runpy.run_path(str(TARGET), run_name="__main__")
