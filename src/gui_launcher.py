#!/usr/bin/env python
"""
GUI Launcher for Quantitative Trading Backtesting Engine

A simple Tkinter-based frontend that provides easy access to:
- CLI backtesting
- Interactive Streamlit dashboard
- Configuration management
"""

import tkinter as tk
from tkinter import ttk, messagebox, filedialog
import subprocess
import sys
import os
import threading
import json
import yaml
from pathlib import Path
from datetime import datetime


THEME = {
    "bg": "#0C1322", "surface": "#111B2C", "panel": "#162235",
    "input": "#0E192B", "border": "#344660", "text": "#EAF1FC",
    "muted": "#A9BBD4", "accent": "#67E8F9", "accent_dim": "#16394A",
    "accent_hover": "#A5F3FC", "accent_pressed": "#3BC5DA",
    "success": "#86EFAC", "warning": "#FCD675", "error": "#FDA4AF",
}


def app_paths():
    """Return read-only resources and a writable working directory."""
    if not getattr(sys, "frozen", False):
        project = Path(__file__).resolve().parent.parent
        return project, project
    bundle = Path(sys._MEIPASS)
    local_data = os.environ.get("LOCALAPPDATA") or os.environ.get("XDG_DATA_HOME")
    user_dir = Path(local_data) if local_data else Path.home() / ".local" / "share"
    return bundle, user_dir / "QuantBacktestEngine"


def initialize_config():
    bundle, work_dir = app_paths()
    work_dir.mkdir(parents=True, exist_ok=True)
    config = work_dir / "config.yaml"
    if bundle != work_dir:
        try:
            # Exclusive creation keeps subsequent launches from replacing edits.
            default = (bundle / "config.yaml").read_bytes()
            with config.open("xb") as destination:
                destination.write(default)
        except FileExistsError:
            pass
    return config


def child_command(mode, args):
    if getattr(sys, "frozen", False):
        return [sys.executable, mode, *args]
    module = {"--backtest-child": "src.cli", "--dashboard-child": "streamlit"}[mode]
    return [sys.executable, "-m", module, *args]


class BacktestLauncher:
    """Main GUI application for the backtesting engine."""

    def __init__(self, root):
        self.root = root
        self.root.title("Quantitative Trading Backtesting Engine")
        self.root.geometry("1080x740")
        self.root.minsize(820, 620)

        # Set up paths
        bundle, self.base_dir = app_paths()
        self.src_dir = bundle / "src"
        self.config_path = initialize_config()

        # Process handle for subprocesses
        self.current_process = None
        self.process_thread = None

        # Load config
        self.config = self.load_config()

        # Build UI
        self.setup_styles()
        self.create_widgets()
        self.center_window()

    def setup_styles(self):
        """Use native ttk controls with a consistent dark palette."""
        style = ttk.Style(self.root)
        style.theme_use("clam")
        self.root.configure(background=THEME["bg"])
        self.root.option_add("*TCombobox*Listbox.background", THEME["input"])
        self.root.option_add("*TCombobox*Listbox.foreground", THEME["text"])
        self.root.option_add("*TCombobox*Listbox.selectBackground", THEME["accent_dim"])
        self.root.option_add("*TCombobox*Listbox.selectForeground", THEME["text"])
        font = ("Segoe UI" if sys.platform == "win32" else "DejaVu Sans", 10)
        self.code_font = ("Consolas" if sys.platform == "win32" else "DejaVu Sans Mono", 10)
        c = THEME
        style.configure(".", background=c["bg"], foreground=c["text"], font=font,
                        troughcolor=c["bg"], bordercolor=c["border"], darkcolor=c["border"],
                        lightcolor=c["border"], selectbackground=c["accent_dim"], selectforeground=c["text"])
        style.configure("Surface.TFrame", background=c["surface"])
        style.configure("PanelInner.TFrame", background=c["panel"])
        style.configure("Panel.TFrame", background=c["panel"], borderwidth=1, relief="solid")
        style.configure("TSeparator", background=c["border"])
        style.configure("Title.TLabel", font=(font[0], 20, "bold"))
        style.configure("Info.TLabel", foreground=c["muted"], font=(font[0], 9))
        style.configure("Kicker.TLabel", foreground=c["accent"], font=(font[0], 9, "bold"))
        style.configure("Brand.TLabel", background=c["surface"], font=(font[0], 20, "bold"))
        style.configure("BrandKicker.TLabel", background=c["surface"], foreground=c["accent"],
                        font=(font[0], 8, "bold"))
        style.configure("Badge.TLabel", background=c["accent_dim"], foreground=c["accent"],
                        font=(font[0], 8, "bold"), padding=(8, 4))
        style.configure("Surface.TLabel", background=c["surface"])
        style.configure("SurfaceMuted.TLabel", background=c["surface"], foreground=c["muted"])
        style.configure("Panel.TLabel", background=c["panel"])
        style.configure("PanelMuted.TLabel", background=c["panel"], foreground=c["muted"], font=(font[0], 9))
        style.configure("PanelTitle.TLabel", background=c["panel"], font=(font[0], 15, "bold"))
        style.configure("PanelKicker.TLabel", background=c["panel"], foreground=c["accent"], font=(font[0], 8, "bold"))
        style.configure("TLabelframe", background=c["panel"], relief="solid", borderwidth=1)
        style.configure("TLabelframe.Label", background=c["panel"], foreground=c["text"], font=(font[0], 10, "bold"))
        style.configure("TNotebook", borderwidth=0, tabmargins=(0, 0, 0, 0))
        style.configure("TNotebook.Tab", background=c["surface"], padding=(17, 8), font=(font[0], 10, "bold"))
        style.map("TNotebook.Tab", background=[("selected", c["accent_dim"]), ("active", c["panel"])],
                  foreground=[("selected", c["accent"]), ("!selected", c["muted"])])
        style.configure("TButton", padding=(10, 7), background=c["panel"], borderwidth=1,
                        focusthickness=1, focuscolor=c["accent"])
        style.map("TButton", background=[("disabled", c["surface"]), ("pressed", c["bg"]), ("active", c["border"])],
                  foreground=[("disabled", c["muted"])])
        style.configure("Accent.TButton", background=c["accent"], foreground=c["bg"], font=(font[0], 10, "bold"))
        style.map("Accent.TButton", background=[("disabled", c["accent_dim"]), ("pressed", c["accent_pressed"]),
                                               ("active", c["accent_hover"])],
                  foreground=[("disabled", c["muted"]), ("!disabled", c["bg"])])
        for control in ("TEntry", "TCombobox"):
            style.configure(control, fieldbackground=c["input"], background=c["input"],
                            foreground=c["text"], insertcolor=c["text"], arrowcolor=c["muted"],
                            padding=(7, 4), borderwidth=1)
            style.map(control, fieldbackground=[("readonly", c["input"])],
                      bordercolor=[("focus", c["accent"])])
        style.configure("TCheckbutton", background=c["panel"], indicatorbackground=c["input"],
                        indicatormargin=(0, 2, 6, 2))
        style.map("TCheckbutton", background=[("active", c["panel"])],
                  indicatorbackground=[("selected", c["accent"]), ("!selected", c["input"])],
                  indicatorforeground=[("selected", c["bg"])])
        style.configure("TScrollbar", background=c["border"], arrowcolor=c["muted"])

    def code_box(self, parent, *, readonly=False, wrap=tk.NONE):
        frame = ttk.Frame(parent, style="Panel.TFrame")
        frame.pack(fill=tk.BOTH, expand=True)
        frame.columnconfigure(0, weight=1)
        frame.rowconfigure(0, weight=1)
        c = THEME
        box = tk.Text(frame, wrap=wrap, bg=c["input"], fg=c["text"], insertbackground=c["accent"],
                      selectbackground=c["accent_dim"], selectforeground=c["text"],
                      font=self.code_font, borderwidth=0, highlightthickness=1,
                      highlightcolor=c["accent"], highlightbackground=c["border"], padx=12, pady=10,
                      undo=not readonly, state=tk.DISABLED if readonly else tk.NORMAL)
        box.grid(row=0, column=0, sticky=tk.NSEW)
        bar = ttk.Scrollbar(frame, orient="vertical", command=box.yview)
        bar.grid(row=0, column=1, sticky=tk.NS)
        box.configure(yscrollcommand=bar.set)
        if wrap == tk.NONE:
            xbar = ttk.Scrollbar(frame, orient="horizontal", command=box.xview)
            xbar.grid(row=1, column=0, sticky=tk.EW)
            box.configure(xscrollcommand=xbar.set)
        return box

    def center_window(self):
        """Center window on screen."""
        self.root.update_idletasks()
        width = self.root.winfo_width()
        height = self.root.winfo_height()
        x = max(0, (self.root.winfo_screenwidth() - width) // 2)
        y = max(0, (self.root.winfo_screenheight() - height) // 2)
        self.root.geometry(f'{width}x{height}+{x}+{y}')

    def load_config(self):
        """Load configuration from YAML."""
        try:
            with self.config_path.open("r", encoding="utf-8") as f:
                return yaml.safe_load(f)
        except Exception as e:
            messagebox.showerror("Error", f"Failed to load config: {e}")
            return {}

    def save_config(self):
        """Save configuration to YAML."""
        try:
            with self.config_path.open("w", encoding="utf-8") as f:
                yaml.dump(self.config, f, default_flow_style=False)
        except Exception as e:
            messagebox.showerror("Error", f"Failed to save config: {e}")

    def create_widgets(self):
        """Build the shared header, tab navigation, and status strip."""
        header = ttk.Frame(self.root, style="Surface.TFrame", padding=(25, 17))
        header.pack(fill=tk.X)
        mark = tk.Canvas(header, width=46, height=46, bg=THEME["surface"], highlightthickness=0)
        mark.pack(side=tk.LEFT, padx=(0, 13))
        mark.create_rectangle(3, 3, 43, 43, fill=THEME["accent_dim"], outline=THEME["border"])
        mark.create_line(11, 32, 18, 24, 25, 28, 35, 15, fill=THEME["accent"], width=2)
        mark.create_oval(33, 13, 37, 17, fill=THEME["accent"], outline="")
        words = ttk.Frame(header, style="Surface.TFrame")
        words.pack(side=tk.LEFT)
        ttk.Label(words, text="QUANT RESEARCH", style="BrandKicker.TLabel").pack(anchor=tk.W)
        ttk.Label(words, text="Backtesting Engine", style="Brand.TLabel").pack(anchor=tk.W)
        ttk.Label(header, text="DESKTOP WORKSPACE", style="Badge.TLabel").pack(side=tk.RIGHT)
        ttk.Separator(self.root).pack(fill=tk.X)

        status = ttk.Frame(self.root, style="Surface.TFrame", padding=(25, 9))
        status.pack(side=tk.BOTTOM, fill=tk.X)
        self.status_var = tk.StringVar(value="Ready")
        ttk.Label(status, text="ENGINE", style="Badge.TLabel").pack(side=tk.LEFT, padx=(0, 9))
        ttk.Label(status, textvariable=self.status_var, style="Surface.TLabel").pack(side=tk.LEFT)
        ttk.Label(status, text="Local research workspace", style="SurfaceMuted.TLabel").pack(side=tk.RIGHT)

        self.notebook = ttk.Notebook(self.root)
        self.notebook.pack(fill=tk.BOTH, expand=True, padx=23, pady=(13, 12))
        self.notebook.enable_traversal()
        self.create_dashboard_tab()
        self.create_backtest_tab()
        self.create_config_tab()
        self.create_log_tab()

    def page_heading(self, parent, label, title, detail):
        group = ttk.Frame(parent)
        group.pack(fill=tk.X, pady=(0, 15))
        ttk.Label(group, text=label, style="Kicker.TLabel").pack(anchor=tk.W)
        ttk.Label(group, text=title, style="Title.TLabel").pack(anchor=tk.W, pady=(1, 3))
        ttk.Label(group, text=detail, style="Info.TLabel").pack(anchor=tk.W)
        return group

    def create_dashboard_tab(self):
        frame = ttk.Frame(self.notebook, padding=(4, 17, 4, 3))
        self.notebook.add(frame, text="Overview", underline=0)
        self.page_heading(frame, "01 / WORKSPACE", "Strategy dashboard",
                          "Explore equity curves, benchmark performance, and trade results in your browser.")

        grid = ttk.Frame(frame)
        grid.pack(fill=tk.BOTH, expand=True)
        grid.columnconfigure(0, minsize=310, weight=2, uniform="overview")
        grid.columnconfigure(1, minsize=330, weight=3, uniform="overview")
        grid.rowconfigure(0, weight=1)

        settings = ttk.Frame(grid, style="Panel.TFrame", padding=20)
        settings.grid(row=0, column=0, sticky=tk.NSEW, padx=(0, 10))
        ttk.Label(settings, text="BROWSER DASHBOARD", style="PanelKicker.TLabel").pack(anchor=tk.W)
        ttk.Label(settings, text="Launch settings", style="PanelTitle.TLabel").pack(anchor=tk.W, pady=(4, 5))
        ttk.Label(settings, text="The dashboard runs locally on this computer.",
                  style="PanelMuted.TLabel", wraplength=240).pack(anchor=tk.W, pady=(0, 14))
        ttk.Label(settings, text="Local port", style="Panel.TLabel").pack(anchor=tk.W)
        port = ttk.Frame(settings, style="PanelInner.TFrame")
        port.pack(fill=tk.X, pady=(5, 10))
        self.dashboard_port = tk.StringVar(value="8501")
        ttk.Entry(port, textvariable=self.dashboard_port, width=9).pack(side=tk.LEFT, padx=(0, 9))
        ttk.Label(port, text="Default: 8501", style="PanelMuted.TLabel").pack(side=tk.LEFT)
        self.open_browser = tk.BooleanVar(value=True)
        ttk.Checkbutton(settings, text="Open my browser automatically", variable=self.open_browser).pack(anchor=tk.W)
        actions = ttk.Frame(settings, style="PanelInner.TFrame")
        actions.pack(fill=tk.X, pady=(20, 0))
        self.dashboard_btn = ttk.Button(actions, text="Launch dashboard", style="Accent.TButton",
                                         command=self.launch_dashboard)
        self.dashboard_btn.pack(side=tk.LEFT)
        self.stop_dashboard_btn = ttk.Button(actions, text="Stop", command=self.stop_process, state=tk.DISABLED)
        self.stop_dashboard_btn.pack(side=tk.LEFT, padx=(8, 0))

        preview = ttk.Frame(grid, style="Panel.TFrame", padding=20)
        preview.grid(row=0, column=1, sticky=tk.NSEW, padx=(4, 0))
        ttk.Label(preview, text="ANALYSIS PREVIEW", style="PanelKicker.TLabel").pack(anchor=tk.W)
        ttk.Label(preview, text="Equity curve", style="PanelTitle.TLabel").pack(anchor=tk.W, pady=(4, 4))
        ttk.Label(preview, text="Illustration only. No market data is shown.",
                  style="PanelMuted.TLabel").pack(anchor=tk.W)
        chart = tk.Canvas(preview, bg=THEME["panel"], height=110, highlightthickness=0, takefocus=False)
        chart.pack(fill=tk.BOTH, expand=True, pady=(8, 2))
        chart.bind("<Configure>", self.draw_preview)
        ttk.Label(preview, text="Benchmark comparison  /  Drawdown  /  Trade analysis",
                  style="PanelMuted.TLabel", wraplength=300).pack(anchor=tk.W)

    def draw_preview(self, event):
        chart = event.widget
        width, height = event.width, event.height
        chart.delete("all")
        if min(width, height) < 30:
            return
        left, top, right, bottom = 4, 10, width - 5, height - 12
        def point(i, v, n):
            return left + i * (right - left) / (n - 1), bottom - v * (bottom - top)
        for y in (.0, .25, .5, .75, 1.0):
            _, height_at = point(0, y, 2)
            chart.create_line(left, height_at, right, height_at, fill=THEME["border"])
        reference = [.22, .25, .24, .32, .35, .31, .40, .38, .43, .41, .46, .53]
        equity = [.14, .25, .23, .42, .37, .52, .47, .64, .60, .79, .73, .92]
        def coords(values):
            return [v for i, sample in enumerate(values) for v in point(i, sample, len(values))]
        points = coords(equity)
        chart.create_polygon(left, bottom, *points, right, bottom, fill=THEME["accent_dim"], outline="")
        chart.create_line(*coords(reference), fill=THEME["muted"], dash=(4, 5), width=1)
        chart.create_line(*points, fill=THEME["accent"], width=2)

    def create_backtest_tab(self):
        frame = ttk.Frame(self.notebook, padding=(4, 17, 4, 3))
        self.notebook.add(frame, text="Backtest", underline=0)
        self.page_heading(frame, "02 / SIMULATION", "Run a backtest",
                          "Choose the market data, strategy, and trading assumptions for this run.")

        controls = ttk.Frame(frame, padding=(0, 8, 0, 0))
        controls.pack(side=tk.BOTTOM, fill=tk.X)
        self.run_btn = ttk.Button(controls, text="Run backtest", style="Accent.TButton", command=self.run_backtest)
        self.run_btn.pack(side=tk.LEFT)
        self.stop_btn = ttk.Button(controls, text="Stop", command=self.stop_process, state=tk.DISABLED)
        self.stop_btn.pack(side=tk.LEFT, padx=8)
        ttk.Button(controls, text="View output", command=lambda: self.notebook.select(self.log_page)).pack(side=tk.RIGHT)

        # Keep actions visible while the parameters scroll.
        canvas = tk.Canvas(frame, bg=THEME["bg"], highlightthickness=0)
        scrollbar = ttk.Scrollbar(frame, orient="vertical", command=canvas.yview)
        content = ttk.Frame(canvas)
        window = canvas.create_window((0, 0), window=content, anchor="nw")
        content.bind("<Configure>", lambda _event: canvas.configure(scrollregion=canvas.bbox("all")))
        canvas.bind("<Configure>", lambda event: canvas.itemconfigure(window, width=event.width))
        canvas.configure(yscrollcommand=scrollbar.set)
        scrollbar.pack(side=tk.RIGHT, fill=tk.Y)
        canvas.pack(side=tk.LEFT, fill=tk.BOTH, expand=True, padx=(0, 6))
        content.columnconfigure((0, 1), weight=1, uniform="setup")
        self.backtest_canvas = canvas
        self.root.bind("<MouseWheel>", self.scroll_backtest, add="+")
        self.root.bind("<Button-4>", self.scroll_backtest, add="+")
        self.root.bind("<Button-5>", self.scroll_backtest, add="+")

        data = ttk.LabelFrame(content, text="01  Market data", padding=(12, 8))
        data.grid(row=0, column=0, sticky=tk.NSEW, padx=(0, 6), pady=(0, 9))
        data.columnconfigure(1, weight=1)
        defaults = self.config.get("data", {})
        self.symbols_var = tk.StringVar(value=",".join(defaults.get("stock_symbols", ["SPY"])[:5]))
        self.start_date_var = tk.StringVar(value=defaults.get("default_start_date", "2023-01-01"))
        self.end_date_var = tk.StringVar(value=datetime.now().strftime("%Y-%m-%d"))
        self.interval_var = tk.StringVar(value="1d")
        self.field(data, "Symbols", self.symbols_var, 0)
        self.field(data, "Start (YYYY-MM-DD)", self.start_date_var, 1)
        self.field(data, "End (YYYY-MM-DD)", self.end_date_var, 2)
        self.field(data, "Interval", self.interval_var, 3, options=("1d", "1h", "15m", "5m"))

        strategy = ttk.LabelFrame(content, text="02  Strategy", padding=(12, 8))
        strategy.grid(row=0, column=1, sticky=tk.NSEW, padx=(6, 0), pady=(0, 9))
        strategy.columnconfigure(1, weight=1)
        self.strategy_var = tk.StringVar(value="moving_average")
        selector = self.field(strategy, "Strategy", self.strategy_var, 0,
                              options=("moving_average", "rsi", "breakout", "bollinger"))
        selector.bind("<<ComboboxSelected>>", self.on_strategy_change)
        self.strat_params_frame = ttk.Frame(strategy, style="PanelInner.TFrame")
        self.strat_params_frame.grid(row=1, column=0, columnspan=2, sticky=tk.EW, pady=(3, 0))
        self.create_strategy_params("moving_average")

        assumptions = ttk.LabelFrame(content, text="03  Trading assumptions", padding=(12, 8))
        assumptions.grid(row=1, column=0, columnspan=2, sticky=tk.EW)
        assumptions.columnconfigure((1, 3), weight=1, uniform="assumptions")
        cfg = self.config.get("backtest", {})
        self.capital_var = tk.StringVar(value=str(cfg.get("initial_capital", 100000)))
        self.commission_var = tk.StringVar(value=str(cfg.get("commission_per_trade", 0.001) * 100))
        self.slippage_var = tk.StringVar(value=str(cfg.get("slippage_bps", 5)))
        self.position_size_var = tk.StringVar(value="0.95")
        self.benchmark_var = tk.StringVar(value=cfg.get("benchmark_symbol", "SPY"))
        self.compare_benchmark_var = tk.BooleanVar(value=True)
        self.output_var = tk.StringVar()
        self.field(assumptions, "Initial capital", self.capital_var, 0)
        self.field(assumptions, "Commission (%)", self.commission_var, 0, col=2)
        self.field(assumptions, "Slippage (bps)", self.slippage_var, 1)
        self.field(assumptions, "Position size (0–1)", self.position_size_var, 1, col=2)
        self.field(assumptions, "Benchmark", self.benchmark_var, 2)
        ttk.Checkbutton(assumptions, text="Compare with benchmark", variable=self.compare_benchmark_var).grid(
            row=2, column=2, columnspan=2, sticky=tk.W, padx=(9, 0))
        ttk.Label(assumptions, text="Export file (optional)", style="Panel.TLabel").grid(
            row=3, column=0, sticky=tk.W, pady=3)
        output = ttk.Frame(assumptions, style="PanelInner.TFrame")
        output.grid(row=3, column=1, columnspan=3, sticky=tk.EW, padx=(9, 0), pady=3)
        ttk.Entry(output, textvariable=self.output_var).pack(side=tk.LEFT, fill=tk.X, expand=True)
        ttk.Button(output, text="Browse…", command=self.browse_output).pack(side=tk.LEFT, padx=(7, 0))

    def field(self, parent, title, variable, row, col=0, options=None):
        ttk.Label(parent, text=title, style="Panel.TLabel").grid(
            row=row, column=col, sticky=tk.W, padx=((8 if col else 0), 0), pady=3)
        if options:
            field = ttk.Combobox(parent, textvariable=variable, values=options, state="readonly", width=12)
        else:
            field = ttk.Entry(parent, textvariable=variable, width=12)
        field.grid(row=row, column=col + 1, sticky=tk.EW, padx=(9, 0), pady=3)
        return field

    def scroll_backtest(self, event):
        canvas = self.backtest_canvas
        if not canvas.winfo_ismapped() or isinstance(event.widget, ttk.Combobox):
            return
        target = event.widget
        while target is not None and target is not canvas:
            target = getattr(target, "master", None)
        if target is None:
            return
        up = getattr(event, "num", 0) == 4 or getattr(event, "delta", 0) > 0
        canvas.yview_scroll(-2 if up else 2, "units")
        return "break"

    def create_strategy_params(self, strategy_name):
        """Create strategy-specific parameter inputs."""
        # Clear existing
        for widget in self.strat_params_frame.winfo_children():
            widget.destroy()

        self.strat_param_vars = {}

        params_config = {
            "moving_average": [
                ("Short Window", "short_window", "20", "5-200"),
                ("Long Window", "long_window", "50", "10-500"),
                ("MA Type", "ma_type", "SMA", ["SMA", "EMA"]),
            ],
            "rsi": [
                ("RSI Period", "period", "14", "5-50"),
                ("Oversold Level", "oversold", "30", "10-40"),
                ("Overbought Level", "overbought", "70", "60-90"),
                ("Exit Oversold", "exit_oversold", "40", "30-60"),
                ("Exit Overbought", "exit_overbought", "60", "40-70"),
            ],
            "breakout": [
                ("Lookback Period", "lookback_period", "20", "5-100"),
                ("Breakout Threshold %", "breakout_threshold", "0.02", "0.005-0.1"),
                ("Stop Loss %", "stop_loss_pct", "0.05", "0.01-0.2"),
                ("Take Profit %", "take_profit_pct", "0.10", "0.02-0.5"),
            ],
            "bollinger": [
                ("BB Period", "period", "20", "5-100"),
                ("Std Dev Multiplier", "std_dev", "2.0", "1.0-3.0"),
            ],
        }

        params = params_config.get(strategy_name, [])
        for i, (label, key, default, extra) in enumerate(params):
            ttk.Label(self.strat_params_frame, style="Panel.TLabel", text=label).grid(row=i, column=0, sticky=tk.W, pady=3, padx=5)
            var = tk.StringVar(value=default)
            self.strat_param_vars[key] = var

            if isinstance(extra, list):  # Combobox
                ttk.Combobox(self.strat_params_frame, textvariable=var, values=extra, width=9, state="readonly").grid(row=i, column=1, sticky=tk.W, padx=5, pady=3)
            else:  # Entry with hint
                entry_frame = ttk.Frame(self.strat_params_frame, style="PanelInner.TFrame")
                entry_frame.grid(row=i, column=1, sticky=tk.W, padx=5, pady=3)
                ttk.Entry(entry_frame, textvariable=var, width=9).pack(side=tk.LEFT)
                ttk.Label(entry_frame, text=f"({extra})", style='PanelMuted.TLabel').pack(side=tk.LEFT, padx=3)

    def on_strategy_change(self, event=None):
        """Handle strategy selection change."""
        self.create_strategy_params(self.strategy_var.get())

    def browse_output(self):
        """Browse for output file."""
        filename = filedialog.asksaveasfilename(
            defaultextension=".csv",
            filetypes=[("CSV files", "*.csv"), ("JSON files", "*.json"), ("All files", "*.*")],
            initialdir=str(self.base_dir)
        )
        if filename:
            self.output_var.set(filename)

    def create_config_tab(self):
        frame = ttk.Frame(self.notebook, padding=(4, 17, 4, 3))
        self.notebook.add(frame, text="Configuration", underline=0)
        self.page_heading(frame, "03 / SETTINGS", "Configuration",
                          "Edit config.yaml, validate your changes, then save them for future runs.")

        controls = ttk.Frame(frame, padding=(0, 8, 0, 0))
        controls.pack(side=tk.BOTTOM, fill=tk.X)
        ttk.Button(controls, text="Save configuration", command=self.save_config_from_editor,
                   style="Accent.TButton").pack(side=tk.LEFT)
        ttk.Button(controls, text="Validate YAML", command=self.validate_yaml).pack(side=tk.LEFT, padx=8)
        ttk.Button(controls, text="Reload from disk", command=self.reload_config).pack(side=tk.LEFT)
        self.config_text = self.code_box(frame)
        self.config_text.insert(tk.END, self.config_path.read_text(encoding="utf-8"))

    def save_config_from_editor(self):
        """Save config from text editor."""
        try:
            content = self.config_text.get(1.0, tk.END)
            # Validate YAML
            yaml.safe_load(content)
            with self.config_path.open("w", encoding="utf-8") as f:
                f.write(content)
            self.config = yaml.safe_load(content)
            messagebox.showinfo("Success", "Configuration saved successfully!")
        except yaml.YAMLError as e:
            messagebox.showerror("YAML Error", f"Invalid YAML: {e}")

    def reload_config(self):
        """Reload config from file."""
        try:
            with self.config_path.open("r", encoding="utf-8") as f:
                content = f.read()
            self.config_text.delete(1.0, tk.END)
            self.config_text.insert(tk.END, content)
            self.config = yaml.safe_load(content)
        except Exception as e:
            messagebox.showerror("Error", f"Failed to reload: {e}")

    def validate_yaml(self):
        """Validate YAML syntax."""
        try:
            content = self.config_text.get(1.0, tk.END)
            yaml.safe_load(content)
            messagebox.showinfo("Valid", "YAML syntax is valid!")
        except yaml.YAMLError as e:
            messagebox.showerror("Invalid YAML", f"Error: {e}")

    def create_log_tab(self):
        frame = ttk.Frame(self.notebook, padding=(4, 17, 4, 3))
        self.log_page = frame
        self.notebook.add(frame, text="Output log", underline=1)
        self.page_heading(frame, "04 / OUTPUT", "Output log",
                          "See dashboard and backtest messages, then save them to a text file if needed.")
        actions = ttk.Frame(frame, padding=(0, 8, 0, 0))
        actions.pack(side=tk.BOTTOM, fill=tk.X)
        ttk.Button(actions, text="Save log", command=self.save_log).pack(side=tk.LEFT)
        ttk.Button(actions, text="Clear log", command=self.clear_log).pack(side=tk.LEFT, padx=8)
        self.log_text = self.code_box(frame, readonly=True, wrap=tk.WORD)
        for tag, tone in {"INFO": "text", "SUCCESS": "success", "ERROR": "error",
                          "WARNING": "warning", "COMMAND": "accent"}.items():
            self.log_text.tag_config(tag, foreground=THEME[tone])
        self.log("Engine ready. Run a backtest or launch the dashboard.")

    def log(self, message, level="INFO"):
        """Add message to log."""
        self.log_text.config(state=tk.NORMAL)
        timestamp = datetime.now().strftime("%H:%M:%S")
        self.log_text.insert(tk.END, f"[{timestamp}] ", "INFO")
        self.log_text.insert(tk.END, f"{message}\n", level)
        self.log_text.see(tk.END)
        self.log_text.config(state=tk.DISABLED)

    def clear_log(self):
        """Clear log display."""
        self.log_text.config(state=tk.NORMAL)
        self.log_text.delete(1.0, tk.END)
        self.log_text.config(state=tk.DISABLED)

    def save_log(self):
        """Save log to file."""
        filename = filedialog.asksaveasfilename(
            defaultextension=".txt",
            filetypes=[("Text files", "*.txt"), ("All files", "*.*")],
            initialdir=str(self.base_dir)
        )
        if filename:
            with open(filename, 'w') as f:
                f.write(self.log_text.get(1.0, tk.END))
            self.log(f"Log saved to {filename}", "SUCCESS")

    def launch_dashboard(self):
        """Launch Streamlit dashboard."""
        if self.current_process and self.current_process.poll() is None:
            messagebox.showwarning("Warning", "A process is already running!")
            return

        port = self.dashboard_port.get()
        try:
            if not 1 <= int(port) <= 65535:
                raise ValueError
        except ValueError:
            messagebox.showerror("Error", "Enter a port between 1 and 65535.")
            return

        self.dashboard_btn.config(state=tk.DISABLED)
        self.run_btn.config(state=tk.DISABLED)
        self.status_var.set("Launching dashboard...")

        self.log(f"Starting dashboard on port {port}...", "COMMAND")

        headless = "false" if self.open_browser.get() else "true"
        cmd = child_command("--dashboard-child", [
            "run", str(self.src_dir / "dashboard.py"), "--server.port", port,
            "--server.address", "127.0.0.1", "--server.headless", headless,
            "--browser.gatherUsageStats", "false", "--global.developmentMode", "false",
        ])

        def run_dashboard():
            try:
                proc = subprocess.Popen(
                    cmd,
                    cwd=str(self.base_dir),
                    stdout=subprocess.PIPE,
                    stderr=subprocess.STDOUT,
                    text=True,
                    bufsize=1,
                    creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)
                )
                self.current_process = proc
                self.root.after(0, self.stop_dashboard_btn.config, {"state": tk.NORMAL})

                # Read output
                for line in iter(proc.stdout.readline, ''):
                    if line:
                        self.root.after(0, lambda l=line: self.log(l.strip(), "INFO"))

                proc.stdout.close()
                proc.wait()
                self.root.after(0, self.on_process_complete)

            except Exception as e:
                self.root.after(0, lambda error=e: self.log(f"Error: {error}", "ERROR"))
                self.root.after(0, self.on_process_complete)

        self.process_thread = threading.Thread(target=run_dashboard, daemon=True)
        self.process_thread.start()

    def run_backtest(self):
        """Run CLI backtest."""
        if self.current_process and self.current_process.poll() is None:
            messagebox.showwarning("Warning", "A process is already running!")
            return

        # Validate inputs
        symbols = self.symbols_var.get().strip()
        if not symbols:
            messagebox.showerror("Error", "Please enter at least one symbol!")
            return

        try:
            float(self.capital_var.get())
            float(self.commission_var.get())
            int(self.slippage_var.get())
            float(self.position_size_var.get())
        except ValueError:
            messagebox.showerror("Error", "Invalid numeric values in backtest settings!")
            return

        # Build command
        cmd = child_command("--backtest-child", [])

        # Data args
        cmd.extend(["--symbols", symbols])
        cmd.extend(["--start", self.start_date_var.get()])
        cmd.extend(["--end", self.end_date_var.get()])
        cmd.extend(["--interval", self.interval_var.get()])

        # Strategy args
        cmd.extend(["--strategy", self.strategy_var.get()])

        # Build params JSON
        params = {}
        for key, var in self.strat_param_vars.items():
            val = var.get()
            # Try to convert to appropriate type
            try:
                if '.' in val:
                    params[key] = float(val)
                else:
                    params[key] = int(val)
            except ValueError:
                params[key] = val
        cmd.extend(["--params", json.dumps(params)])

        # Backtest args
        cmd.extend(["--capital", self.capital_var.get()])
        cmd.extend(["--commission", str(float(self.commission_var.get()) / 100)])
        cmd.extend(["--slippage", self.slippage_var.get()])
        cmd.extend(["--position-size", self.position_size_var.get()])

        # Benchmark
        cmd.extend(["--benchmark", self.benchmark_var.get()])
        if self.compare_benchmark_var.get():
            cmd.append("--compare-benchmark")

        # Output
        if self.output_var.get():
            cmd.extend(["--output", self.output_var.get()])

        self.run_btn.config(state=tk.DISABLED)
        self.dashboard_btn.config(state=tk.DISABLED)
        self.status_var.set("Running backtest...")

        self.log(f"Running: {' '.join(cmd)}", "COMMAND")

        def run_backtest_thread():
            try:
                proc = subprocess.Popen(
                    cmd,
                    cwd=str(self.base_dir),
                    stdout=subprocess.PIPE,
                    stderr=subprocess.STDOUT,
                    text=True,
                    bufsize=1,
                    creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)
                )
                self.current_process = proc
                self.root.after(0, self.stop_btn.config, {"state": tk.NORMAL})

                for line in iter(proc.stdout.readline, ''):
                    if line:
                        level = "INFO"
                        if "ERROR" in line.upper() or "FAIL" in line.upper():
                            level = "ERROR"
                        elif "WARN" in line.upper():
                            level = "WARNING"
                        elif "SUCCESS" in line.upper() or "COMPLETE" in line.upper():
                            level = "SUCCESS"
                        self.root.after(0, lambda l=line, lv=level: self.log(l.strip(), lv))

                proc.stdout.close()
                proc.wait()
                self.root.after(0, self.on_process_complete)

            except Exception as e:
                self.root.after(0, lambda error=e: self.log(f"Error: {error}", "ERROR"))
                self.root.after(0, self.on_process_complete)

        self.process_thread = threading.Thread(target=run_backtest_thread, daemon=True)
        self.process_thread.start()

    def stop_process(self):
        """Stop current running process."""
        if self.current_process and self.current_process.poll() is None:
            self.current_process.terminate()
            self.stop_btn.config(state=tk.DISABLED)
            self.stop_dashboard_btn.config(state=tk.DISABLED)
            self.status_var.set("Stopping process...")
            self.log("Stop requested", "WARNING")

    def on_process_complete(self):
        """Handle process completion."""
        self.run_btn.config(state=tk.NORMAL)
        self.stop_btn.config(state=tk.DISABLED)
        self.dashboard_btn.config(state=tk.NORMAL)
        self.stop_dashboard_btn.config(state=tk.DISABLED)
        self.status_var.set("Ready")
        self.current_process = None

    def on_closing(self):
        """Handle window close."""
        if self.current_process and self.current_process.poll() is None:
            if messagebox.askokcancel("Quit", "A process is running. Stop it and exit?"):
                self.current_process.terminate()
                self.root.destroy()
        else:
            self.root.destroy()


def main():
    mode = sys.argv[1] if len(sys.argv) > 1 else None
    if mode == "--check-config":
        config = initialize_config()
        if not isinstance(yaml.safe_load(config.read_text(encoding="utf-8")), dict):
            raise ValueError(f"Expected a YAML mapping in {config}")
        print(config)
        return 0

    if mode == "--backtest-child":
        sys.argv = [sys.argv[0], *sys.argv[2:]]
        from cli import main as backtest_main
        return backtest_main()
    if mode == "--dashboard-child":
        sys.argv = ["streamlit", *sys.argv[2:]]
        from streamlit.web.cli import main as streamlit_main
        return streamlit_main()

    root = tk.Tk()
    try:
        app = BacktestLauncher(root)
    except OSError as error:
        messagebox.showerror("Could not open configuration", str(error), parent=root)
        root.destroy()
        return 1
    root.protocol("WM_DELETE_WINDOW", app.on_closing)
    root.mainloop()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
