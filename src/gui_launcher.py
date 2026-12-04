#!/usr/bin/env python
"""
Desktop workspace for Quantitative Trading Backtesting Engine

A Tkinter workspace for:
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
    "bg": "#EFF3F9", "surface": "#F7F9FC", "panel": "#FFFFFF",
    "input": "#F4F7FB", "border": "#CBD6E6", "text": "#18263F",
    "muted": "#50617A", "accent": "#2855D9", "accent_dim": "#E5ECFF",
    "accent_hover": "#2048BE", "accent_pressed": "#173892",
    "success": "#156246", "warning": "#884D07", "error": "#A63243",
    "rail": "#141E34", "rail_hover": "#223350", "rail_text": "#D7E3FB",
}

STRATEGIES = {
    "moving_average": ("Moving average crossover", "Compare a fast and slow moving average to follow trends."),
    "rsi": ("RSI mean reversion", "Look for reversals when momentum reaches an extreme."),
    "breakout": ("Price breakout", "Look for a move outside a recent trading range."),
    "bollinger": ("Bollinger Bands", "Look for price moves relative to volatility bands."),
}


class ButtonTip:
    """Keep one lightweight, delayed tooltip per button. Never take focus."""

    def __init__(self, widget, text):
        self.widget, self.text = widget, text
        self.timer = self.popup = None
        for event in ("<Enter>", "<FocusIn>"):
            widget.bind(event, self.schedule, add="+")
        for event in ("<Leave>", "<FocusOut>", "<ButtonPress>", "<Escape>", "<Destroy>", "<Unmap>"):
            widget.bind(event, self.hide, add="+")
        widget.tooltip = self

    def schedule(self, _event=None):
        self.hide()
        self.timer = self.widget.after(450, self.show)

    def show(self):
        self.timer = None
        widget = self.widget
        if not widget.winfo_viewable():
            return
        popup = self.popup = tk.Toplevel(widget)
        popup.withdraw()
        popup.overrideredirect(True)
        label = tk.Label(popup, text=self.text, justify=tk.LEFT, wraplength=280,
                         background=THEME["rail"], foreground="white",
                         padx=12, pady=8, borderwidth=1, relief="solid")
        label.pack()
        popup.update_idletasks()
        width, height = popup.winfo_reqwidth(), popup.winfo_reqheight()
        x = min(widget.winfo_rootx(), widget.winfo_screenwidth() - width - 8)
        below = widget.winfo_rooty() + widget.winfo_height() + 6
        y = below if below + height < widget.winfo_screenheight() else widget.winfo_rooty() - height - 6
        popup.geometry(f"+{max(0, x)}+{max(0, y)}")
        popup.deiconify()
        popup.lift()

    def hide(self, _event=None):
        if self.timer is not None:
            self.widget.after_cancel(self.timer)
            self.timer = None
        if self.popup is not None:
            self.popup.destroy()
            self.popup = None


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
        self.root.geometry("1120x760")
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
        style = ttk.Style(self.root)
        style.theme_use("clam")
        c = THEME
        self.root.configure(background=c["bg"])
        self.root.option_add("*TCombobox*Listbox.background", c["input"])
        self.root.option_add("*TCombobox*Listbox.foreground", c["text"])
        face = "Segoe UI" if sys.platform == "win32" else "DejaVu Sans"
        self.code_font = ("Consolas" if sys.platform == "win32" else "DejaVu Sans Mono", 10)
        style.configure(".", background=c["bg"], foreground=c["text"], font=(face, 10),
                        bordercolor=c["border"], lightcolor=c["border"], darkcolor=c["border"],
                        troughcolor=c["surface"], selectbackground=c["accent_dim"],
                        selectforeground=c["text"])
        for name, key in [("Rail", "rail"), ("Surface", "surface"), ("PanelInner", "panel"),
                          ("Panel", "panel")]:
            style.configure(f"{name}.TFrame", background=c[key])
        style.configure("Panel.TFrame", borderwidth=1, relief="solid")
        for name, bg, fg, size, weight in (
            ("Title", "bg", "text", 24, "bold"), ("Info", "bg", "muted", 10, "normal"),
            ("Kicker", "bg", "accent", 9, "bold"), ("RailBrand", "rail", "rail_text", 16, "bold"),
            ("RailMuted", "rail", "rail_text", 9, "normal"), ("Surface", "surface", "text", 10, "normal"),
            ("Panel", "panel", "text", 10, "normal"), ("PanelTitle", "panel", "text", 13, "bold"),
            ("PanelMuted", "panel", "muted", 9, "normal"), ("PanelKicker", "panel", "accent", 8, "bold"),
            ("Badge", "accent_dim", "accent", 9, "bold"),
        ):
            style.configure(f"{name}.TLabel", background=c[bg], foreground=c[fg],
                            font=(face, size, weight))
        style.configure("Badge.TLabel", padding=(9, 4))
        style.configure("Workspace.TNotebook", background=c["bg"], borderwidth=0)
        style.layout("Workspace.TNotebook.Tab", [])
        style.configure("TButton", padding=(11, 7), background=c["panel"], borderwidth=1,
                        focusthickness=2, focuscolor=c["accent"])
        style.map("TButton", background=[("disabled", c["surface"]), ("active", c["accent_dim"])],
                  foreground=[("disabled", c["muted"])])
        style.configure("Accent.TButton", background=c["accent"], foreground="white",
                        focuscolor="#FDBA74", font=(face, 10, "bold"))
        style.map("Accent.TButton", background=[("disabled", c["accent_dim"]),
                    ("pressed", c["accent_pressed"]), ("active", c["accent_hover"])],
                  foreground=[("disabled", c["muted"]), ("!disabled", "white")])
        for name, background in (("Rail", c["rail"]), ("RailSelected", c["rail_hover"])):
            style.configure(f"{name}.TButton", anchor=tk.W, background=background,
                            foreground=c["rail_text"], borderwidth=0, padding=(12, 11),
                            focuscolor="#FDBA74")
            style.map(f"{name}.TButton", background=[("active", c["rail_hover"])])
        for control in ("TEntry", "TCombobox"):
            style.configure(control, fieldbackground=c["input"], background=c["input"],
                            foreground=c["text"], insertcolor=c["text"], arrowcolor=c["muted"],
                            padding=(7, 4), borderwidth=1)
            style.map(control, fieldbackground=[("readonly", c["input"])],
                      bordercolor=[("focus", c["accent"])])
        style.configure("TCheckbutton", background=c["panel"], indicatorbackground=c["input"])
        style.map("TCheckbutton", background=[("active", c["panel"])])

    def button(self, parent, text, tip, **options):
        widget = ttk.Button(parent, text=text, **options)
        ButtonTip(widget, tip)
        return widget

    def checkbutton(self, parent, text, tip, **options):
        widget = ttk.Checkbutton(parent, text=text, **options)
        ButtonTip(widget, tip)
        return widget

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
        shell = ttk.Frame(self.root)
        shell.pack(fill=tk.BOTH, expand=True)
        rail = ttk.Frame(shell, style="Rail.TFrame", padding=(14, 23))
        rail.pack(side=tk.LEFT, fill=tk.Y)
        ttk.Label(rail, text="QUANT / LAB", style="RailBrand.TLabel").pack(anchor=tk.W)
        ttk.Label(rail, text="Research workspace", style="RailMuted.TLabel").pack(anchor=tk.W, pady=(3, 23))

        area = ttk.Frame(shell, padding=(18, 0, 18, 0))
        area.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        status = ttk.Frame(area, style="Surface.TFrame", padding=(10, 7))
        status.pack(side=tk.BOTTOM, fill=tk.X, pady=(7, 9))
        self.status_var = tk.StringVar(value="Ready")
        self.run_summary = tk.StringVar(value="No run yet")
        ttk.Label(status, text="ENGINE", style="Badge.TLabel").pack(side=tk.LEFT, padx=(0, 8))
        ttk.Label(status, textvariable=self.status_var, style="Surface.TLabel").pack(side=tk.LEFT)

        self.notebook = ttk.Notebook(area, style="Workspace.TNotebook", takefocus=False)
        self.notebook.pack(fill=tk.BOTH, expand=True)
        self.create_backtest_tab()
        self.create_dashboard_tab()
        self.create_log_tab()
        self.create_config_tab()
        self.nav_buttons = []
        for idx, (label, help_text) in enumerate((
            ("New backtest", "Set up market data and a strategy, then run a simulation."),
            ("Dashboard", "Open the interactive analytics dashboard in your browser."),
            ("Run output", "Review results, progress and any errors from the engine."),
            ("Settings", "Edit the saved defaults in the configuration file."),
        )):
            button = self.button(rail, label, help_text, style="Rail.TButton",
                                 command=lambda i=idx: self.notebook.select(i))
            button.pack(fill=tk.X, pady=2)
            self.nav_buttons.append(button)
        ttk.Label(rail, text="LOCAL ENGINE", style="RailMuted.TLabel").pack(side=tk.BOTTOM, anchor=tk.W)
        self.notebook.bind("<<NotebookTabChanged>>", self.highlight_navigation)
        self.highlight_navigation()

    def highlight_navigation(self, _event=None):
        selected = self.notebook.index("current")
        for idx, button in enumerate(self.nav_buttons):
            button.configure(style="RailSelected.TButton" if idx == selected else "Rail.TButton")

    def page_heading(self, parent, label, title, detail):
        group = ttk.Frame(parent)
        group.pack(fill=tk.X, pady=(0, 12))
        ttk.Label(group, text=label, style="Kicker.TLabel").pack(anchor=tk.W)
        ttk.Label(group, text=title, style="Title.TLabel").pack(anchor=tk.W, pady=(1, 3))
        hint = ttk.Label(group, text=detail, style="Info.TLabel", wraplength=530)
        hint.pack(fill=tk.X, anchor=tk.W)
        group.bind("<Configure>", lambda event: hint.configure(wraplength=max(180, event.width)))
        return group

    def page(self, name):
        frame = ttk.Frame(self.notebook, padding=(1, 19, 1, 1))
        self.notebook.add(frame, text=name)
        return frame

    def card(self, parent, number, title):
        panel = ttk.Frame(parent, style="Panel.TFrame", padding=(13, 11))
        ttk.Label(panel, text=number, style="PanelKicker.TLabel").pack(anchor=tk.W)
        ttk.Label(panel, text=title, style="PanelTitle.TLabel").pack(anchor=tk.W, pady=(1, 6))
        body = ttk.Frame(panel, style="PanelInner.TFrame")
        body.pack(fill=tk.BOTH, expand=True)
        return panel, body

    def create_dashboard_tab(self):
        frame = self.page("Dashboard")
        self.page_heading(frame, "ANALYTICS", "Explore results",
                          "Run a strategy in your browser and inspect charts, trades and exports.")
        panel, settings = self.card(frame, "BROWSER WORKSPACE", "Interactive dashboard")
        panel.pack(fill=tk.X)
        ttk.Label(settings, text="Runs locally. Nothing is published online.",
                  style="PanelMuted.TLabel").pack(anchor=tk.W, pady=(0, 10))
        port = ttk.Frame(settings, style="PanelInner.TFrame")
        port.pack(fill=tk.X, pady=(0, 9))
        self.dashboard_port = tk.StringVar(value="8501")
        ttk.Label(port, text="Local port", style="Panel.TLabel").pack(side=tk.LEFT, padx=(0, 8))
        ttk.Entry(port, textvariable=self.dashboard_port, width=9).pack(side=tk.LEFT)
        self.open_browser = tk.BooleanVar(value=True)
        self.checkbutton(settings, "Open browser automatically",
                         "Show the dashboard in your browser when it starts.",
                         variable=self.open_browser).pack(anchor=tk.W)
        actions = ttk.Frame(settings, style="PanelInner.TFrame")
        actions.pack(fill=tk.X, pady=(12, 0))
        self.dashboard_btn = self.button(actions, "Launch dashboard",
            "Start the local analytics dashboard using the port above.", style="Accent.TButton",
            command=self.launch_dashboard)
        self.dashboard_btn.pack(side=tk.LEFT)
        self.stop_dashboard_btn = self.button(actions, "Stop dashboard",
            "Shut down the local browser dashboard.", command=self.stop_process, state=tk.DISABLED)
        self.stop_dashboard_btn.pack(side=tk.LEFT, padx=(7, 0))

    def create_backtest_tab(self):
        frame = self.page("New backtest")
        self.page_heading(frame, "STRATEGY SIMULATOR", "New backtest",
                          "Pick your market data and strategy. The defaults are ready to run.")
        controls = ttk.Frame(frame, padding=(0, 8, 0, 0))
        controls.pack(side=tk.BOTTOM, fill=tk.X)
        self.run_btn = self.button(controls, "Run backtest",
            "Run the selected strategy against historical market data.", style="Accent.TButton",
            command=self.run_backtest)
        self.run_btn.pack(side=tk.LEFT)
        self.stop_btn = self.button(controls, "Stop run", "Cancel the backtest currently running.",
                                    command=self.stop_process, state=tk.DISABLED)
        self.stop_btn.pack(side=tk.LEFT, padx=7)
        self.button(controls, "View output", "Open the latest backtest results and engine messages.",
                    command=lambda: self.notebook.select(self.log_page)).pack(side=tk.RIGHT)

        canvas = tk.Canvas(frame, bg=THEME["bg"], highlightthickness=0)
        scrollbar = ttk.Scrollbar(frame, orient="vertical", command=canvas.yview)
        content = ttk.Frame(canvas)
        window = canvas.create_window((0, 0), window=content, anchor="nw")
        content.bind("<Configure>", lambda _event: canvas.configure(scrollregion=canvas.bbox("all")))
        canvas.bind("<Configure>", lambda event: canvas.itemconfigure(window, width=event.width))
        canvas.configure(yscrollcommand=scrollbar.set)
        scrollbar.pack(side=tk.RIGHT, fill=tk.Y)
        canvas.pack(side=tk.LEFT, fill=tk.BOTH, expand=True, padx=(0, 6))
        self.backtest_canvas = canvas
        for event in ("<MouseWheel>", "<Button-4>", "<Button-5>"):
            self.root.bind(event, self.scroll_backtest, add="+")
        content.columnconfigure((0, 1), weight=1, uniform="setup")

        data_card, data = self.card(content, "01 / INPUT", "Market data")
        data_card.grid(row=0, column=0, sticky=tk.NSEW, padx=(0, 5))
        data.columnconfigure(1, weight=1)
        defaults = self.config.get("data", {})
        self.symbols_var = tk.StringVar(value=",".join(defaults.get("stock_symbols", ["SPY"])[:5]))
        self.start_date_var = tk.StringVar(value=defaults.get("default_start_date", "2023-01-01"))
        self.end_date_var = tk.StringVar(value=datetime.now().strftime("%Y-%m-%d"))
        self.interval_var = tk.StringVar(value="1d")
        self.field(data, "Symbols", self.symbols_var, 0)
        self.field(data, "From", self.start_date_var, 1)
        self.field(data, "To", self.end_date_var, 2)
        self.field(data, "Interval", self.interval_var, 3, options=("1d", "1h", "15m", "5m"))
        ttk.Label(data, text="Use commas between symbols. Dates: YYYY-MM-DD.",
                  style="PanelMuted.TLabel", wraplength=175).grid(row=4, columnspan=2, sticky=tk.W, pady=(4, 0))

        strategy_card, strategy = self.card(content, "02 / RULES", "Trading strategy")
        strategy_card.grid(row=0, column=1, sticky=tk.NSEW, padx=(5, 0))
        self.strategy_var = tk.StringVar(value="moving_average")
        self.strategy_display = tk.StringVar(value=STRATEGIES["moving_average"][0])
        self.strategy_help = tk.StringVar()
        selector = ttk.Combobox(strategy, textvariable=self.strategy_display,
                                values=[label for label, _ in STRATEGIES.values()], state="readonly", width=18)
        selector.pack(fill=tk.X)
        selector.bind("<<ComboboxSelected>>", self.select_strategy)
        ttk.Label(strategy, textvariable=self.strategy_help, style="PanelMuted.TLabel",
                  wraplength=180).pack(anchor=tk.W, pady=(4, 2))
        self.strat_params_frame = ttk.Frame(strategy, style="PanelInner.TFrame")
        self.strat_params_frame.pack(fill=tk.BOTH, expand=True)
        self.strat_params_frame.columnconfigure(1, weight=1)
        self.on_strategy_change()

        options_card, options = self.card(content, "03 / OPTIONAL", "Fine-tune the run")
        options_card.grid(row=1, column=0, columnspan=2, sticky=tk.EW, pady=(10, 0))
        ttk.Label(options, text="Edit capital, costs, benchmark or export destination.",
                  style="PanelMuted.TLabel", wraplength=315).pack(anchor=tk.W)
        self.advanced_button = self.button(options, "Show run options",
            "Show or hide trading assumptions and the optional export file.",
            command=self.toggle_advanced)
        self.advanced_button.pack(anchor=tk.W, pady=(6, 0))
        self.advanced_open = False
        assumptions = self.advanced_area = ttk.Frame(options, style="PanelInner.TFrame")
        assumptions.columnconfigure(1, weight=1)
        cfg = self.config.get("backtest", {})
        self.capital_var = tk.StringVar(value=str(cfg.get("initial_capital", 100000)))
        self.commission_var = tk.StringVar(value=str(cfg.get("commission_per_trade", 0.001) * 100))
        self.slippage_var = tk.StringVar(value=str(cfg.get("slippage_bps", 5)))
        self.position_size_var = tk.StringVar(value="0.95")
        self.benchmark_var = tk.StringVar(value=cfg.get("benchmark_symbol", "SPY"))
        self.compare_benchmark_var = tk.BooleanVar(value=True)
        self.output_var = tk.StringVar()
        for row, (title, variable) in enumerate((
            ("Starting capital", self.capital_var), ("Commission (%)", self.commission_var),
            ("Slippage (bps)", self.slippage_var), ("Position size (0–1)", self.position_size_var),
            ("Benchmark symbol", self.benchmark_var),
        )):
            self.field(assumptions, title, variable, row)
        self.checkbutton(assumptions, "Compare with benchmark",
                         "Compare the strategy with a buy-and-hold investment in the benchmark.",
                         variable=self.compare_benchmark_var).grid(row=5, columnspan=2, sticky=tk.W, pady=3)
        ttk.Label(assumptions, text="Export file", style="Panel.TLabel").grid(row=6, column=0, sticky=tk.W)
        output = ttk.Frame(assumptions, style="PanelInner.TFrame")
        output.grid(row=6, column=1, sticky=tk.EW, padx=(9, 0))
        ttk.Entry(output, textvariable=self.output_var).pack(side=tk.LEFT, fill=tk.X, expand=True)
        self.button(output, "Browse…", "Choose where to save a CSV or JSON report for this run.",
                    command=self.browse_output).pack(side=tk.LEFT, padx=(7, 0))

    def toggle_advanced(self):
        self.advanced_open = not self.advanced_open
        if self.advanced_open:
            self.advanced_area.pack(fill=tk.X, pady=(8, 0))
        else:
            self.advanced_area.pack_forget()
        self.advanced_button.configure(text="Hide run options" if self.advanced_open else "Show run options")

    def select_strategy(self, _event=None):
        for key, (label, _) in STRATEGIES.items():
            if label == self.strategy_display.get():
                self.strategy_var.set(key)
                self.on_strategy_change()
                break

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
                ("Short window", "short_window", "20", "5-200"),
                ("Long window", "long_window", "50", "10-500"),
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
                ("Lookback", "lookback_period", "20", "5-100"),
                ("Threshold (fraction)", "breakout_threshold", "0.02", "0.005-0.1"),
                ("Stop loss (fraction)", "stop_loss_pct", "0.05", "0.01-0.2"),
                ("Take profit (fraction)", "take_profit_pct", "0.10", "0.02-0.5"),
            ],
            "bollinger": [
                ("BB Period", "period", "20", "5-100"),
                ("Std. dev. factor", "std_dev", "2.0", "1.0-3.0"),
            ],
        }

        params = params_config.get(strategy_name, [])
        for row, (label, key, default, choices_or_range) in enumerate(params):
            var = tk.StringVar(value=default)
            self.strat_param_vars[key] = var
            if isinstance(choices_or_range, list):
                widget = self.field(self.strat_params_frame, label, var, row, options=choices_or_range)
                ButtonTip(widget, "SMA weights each bar equally. EMA weights recent bars more.")
            else:
                widget = self.field(self.strat_params_frame, label, var, row)
                ButtonTip(widget, f"Typical value for {label.lower()}: {choices_or_range}.")

    def on_strategy_change(self, event=None):
        """Handle strategy selection change."""
        name = self.strategy_var.get()
        label, description = STRATEGIES[name]
        self.strategy_display.set(label)
        self.strategy_help.set(description)
        self.create_strategy_params(name)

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
        frame = self.page("Settings")
        self.page_heading(frame, "SAVED DEFAULTS", "Settings",
                          "Edit config.yaml. Saved defaults apply when you reopen the app.")
        controls = ttk.Frame(frame, padding=(0, 8, 0, 0))
        controls.pack(side=tk.BOTTOM, fill=tk.X)
        self.button(controls, "Save settings", "Validate and save these defaults to config.yaml.",
                    command=self.save_config_from_editor, style="Accent.TButton").pack(side=tk.LEFT)
        self.button(controls, "Validate YAML", "Check the YAML without changing the saved file.",
                    command=self.validate_yaml).pack(side=tk.LEFT, padx=7)
        self.button(controls, "Reload", "Replace the editor contents with the last saved configuration.",
                    command=self.reload_config).pack(side=tk.LEFT)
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
        frame = self.page("Run output")
        self.log_page = frame
        self.page_heading(frame, "RUN HISTORY", "Run output",
                          "See what the engine is doing and review your results.")
        ttk.Label(frame, textvariable=self.run_summary, style="Badge.TLabel").pack(anchor=tk.W, pady=(0, 7))
        actions = ttk.Frame(frame, padding=(0, 8, 0, 0))
        actions.pack(side=tk.BOTTOM, fill=tk.X)
        self.button(actions, "Save log", "Export all engine messages as a plain-text file.",
                    command=self.save_log).pack(side=tk.LEFT)
        self.button(actions, "Clear log", "Clear this view without deleting any exported files.",
                    command=self.clear_log).pack(side=tk.LEFT, padx=7)
        self.stop_output_btn = self.button(actions, "Stop process",
            "Cancel the currently running backtest or stop the local dashboard.",
            command=self.stop_process, state=tk.DISABLED)
        self.stop_output_btn.pack(side=tk.RIGHT)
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
                self.root.after(0, self.stop_output_btn.config, {"state": tk.NORMAL})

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
        self.status_var.set("Running backtest…")
        self.run_summary.set("Backtest running")
        self.notebook.select(self.log_page)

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
                self.root.after(0, self.stop_output_btn.config, {"state": tk.NORMAL})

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
                result = proc.wait()
                self.root.after(0, self.finish_backtest, result)

            except Exception as e:
                self.root.after(0, lambda error=e: self.log(f"Error: {error}", "ERROR"))
                self.root.after(0, self.finish_backtest, 1)

        self.process_thread = threading.Thread(target=run_backtest_thread, daemon=True)
        self.process_thread.start()

    def finish_backtest(self, code):
        stopped = self.status_var.get() == "Stopping process..."
        text = "Backtest stopped" if stopped else "Backtest complete" if code == 0 else "Backtest failed"
        self.run_summary.set(text)
        self.log(text, "WARNING" if stopped else "SUCCESS" if code == 0 else "ERROR")
        self.on_process_complete()

    def stop_process(self):
        """Stop current running process."""
        if self.current_process and self.current_process.poll() is None:
            self.current_process.terminate()
            self.stop_btn.config(state=tk.DISABLED)
            self.stop_dashboard_btn.config(state=tk.DISABLED)
            self.stop_output_btn.config(state=tk.DISABLED)
            self.status_var.set("Stopping process...")
            self.log("Stop requested", "WARNING")

    def on_process_complete(self):
        """Handle process completion."""
        self.run_btn.config(state=tk.NORMAL)
        self.stop_btn.config(state=tk.DISABLED)
        self.dashboard_btn.config(state=tk.NORMAL)
        self.stop_dashboard_btn.config(state=tk.DISABLED)
        self.stop_output_btn.config(state=tk.DISABLED)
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
