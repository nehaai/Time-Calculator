"""Entry point for PyInstaller — launches the native desktop app."""

import sys
import os

# Ensure the timecalc package is importable
if getattr(sys, 'frozen', False):
    base = os.path.dirname(sys.executable)
    sys.path.insert(0, base)

from timecalc.app import main

if __name__ == "__main__":
    main()
