#!/usr/bin/env python
"""
Build script for creating standalone .exe using PyInstaller
"""

import subprocess
import sys
from pathlib import Path


def build_exe():
    """Build the executable."""
    base_dir = Path(__file__).parent
    src_dir = base_dir / "src"
    main_script = src_dir / "gui_launcher.py"

    # PyInstaller command
    cmd = [
        "pyinstaller",
        "--name=QuantBacktestEngine",
        "--onefile",
        "--windowed",  # No console window
        "--icon=NONE",  # No icon for now
        "--add-data=config.yaml;.",  # Include config.yaml
        "--add-data=src;src",  # Include src package
        "--hidden-import=streamlit",
        "--hidden-import=plotly",
        "--hidden-import=pandas",
        "--hidden-import=numpy",
        "--hidden-import=yfinance",
        "--hidden-import=ta_lib",
        "--hidden-import=ccxt",
        "--hidden-import=yaml",
        "--hidden-import=tkinter",
        "--hidden-import=tkinter.ttk",
        "--hidden-import=tkinter.scrolledtext",
        "--hidden-import=tkinter.filedialog",
        "--hidden-import=tkinter.messagebox",
        "--clean",
        "--noconfirm",
        str(main_script)
    ]

    print("Building executable...")
    print(f"Command: {' '.join(cmd)}")

    result = subprocess.run(cmd, cwd=str(base_dir))

    if result.returncode == 0:
        exe_path = base_dir / "dist" / "QuantBacktestEngine.exe"
        if exe_path.exists():
            print(f"\nBuild successful!")
            print(f"Executable: {exe_path}")
            print(f"Size: {exe_path.stat().st_size / (1024*1024):.1f} MB")
        else:
            print("Build completed but executable not found!")
    else:
        print(f"\nBuild failed with return code {result.returncode}")

    return result.returncode == 0


if __name__ == "__main__":
    success = build_exe()
    sys.exit(0 if success else 1)