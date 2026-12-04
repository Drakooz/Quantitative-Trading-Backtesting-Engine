# -*- mode: python ; coding: utf-8 -*-
import sys
from pathlib import Path

from PyInstaller.utils.hooks import collect_all, copy_metadata

root = Path(SPECPATH).resolve()
streamlit_data, streamlit_binaries, streamlit_modules = collect_all("streamlit")

a = Analysis(
    [str(root / "src" / "gui_launcher.py")],
    pathex=[str(root / "src")],
    binaries=streamlit_binaries,
    datas=streamlit_data + copy_metadata("streamlit") + [
        (str(root / "config.yaml"), "."),
        (str(root / "src" / "dashboard.py"), "src"),
    ],
    hiddenimports=streamlit_modules + ["plotly", "plotly.graph_objects", "plotly.subplots"],
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz, a.scripts, [],
    exclude_binaries=True,
    name="QuantBacktestEngine",
    console=True,
    hide_console="hide-early" if sys.platform == "win32" else None,
    upx=False,
)

coll = COLLECT(
    exe, a.binaries, a.datas,
    strip=False,
    upx=False,
    name="QuantBacktestEngine",
)
