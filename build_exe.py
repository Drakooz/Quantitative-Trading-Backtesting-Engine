#!/usr/bin/env python
"""Build the executable for the platform running this script."""

import subprocess
import sys
from pathlib import Path


def build_exe():
    root = Path(__file__).resolve().parent
    result = subprocess.run(
        [sys.executable, "-m", "PyInstaller", "--clean", "--noconfirm",
         str(root / "QuantBacktestEngine.spec")],
        cwd=root,
    )
    name = "QuantBacktestEngine.exe" if sys.platform == "win32" else "QuantBacktestEngine"
    executable = root / "dist" / name
    if result.returncode or not executable.is_file():
        return False
    print(f"Build successful: {executable}")
    return True


if __name__ == "__main__":
    sys.exit(0 if build_exe() else 1)
