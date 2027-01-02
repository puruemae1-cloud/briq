#!/usr/bin/env python3
"""Compatibility wrapper so older notes that call youtube-drafts/publish_guard.py still work."""
from pathlib import Path
import runpy
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
runpy.run_path(str(ROOT / "scripts" / "publish_guard.py"), run_name="__main__")
