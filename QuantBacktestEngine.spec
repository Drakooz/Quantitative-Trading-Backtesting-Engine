# -*- mode: python ; coding: utf-8 -*-


a = Analysis(
    ['C:/Users/Thamer/quant-backtest-engine/src/gui_launcher.py'],
    pathex=[],
    binaries=[],
    datas=[('config.yaml', '.'), ('src', 'src')],
    hiddenimports=['streamlit', 'plotly', 'pandas', 'numpy', 'yfinance', 'ta_lib', 'ccxt', 'yaml', 'tkinter', 'tkinter.ttk', 'tkinter.scrolledtext', 'tkinter.filedialog', 'tkinter.messagebox'],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
    optimize=0,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name='QuantBacktestEngine',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon='NONE',
)
