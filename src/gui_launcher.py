#!/usr/bin/env python
"""
GUI Launcher for Quantitative Trading Backtesting Engine

A simple Tkinter-based frontend that provides easy access to:
- CLI backtesting
- Interactive Streamlit dashboard
- Configuration management
"""

import tkinter as tk
from tkinter import ttk, messagebox, filedialog, scrolledtext
import subprocess
import sys
import os
import threading
import json
import yaml
from pathlib import Path
from datetime import datetime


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
        self.root.geometry("900x700")
        self.root.minsize(800, 600)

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
        """Configure custom styles."""
        style = ttk.Style()
        style.theme_use('clam')

        # Configure colors
        style.configure('Title.TLabel', font=('Segoe UI', 16, 'bold'), foreground='#1f77b4')
        style.configure('Heading.TLabel', font=('Segoe UI', 11, 'bold'))
        style.configure('Info.TLabel', font=('Segoe UI', 9), foreground='#666666')
        style.configure('Accent.TButton', font=('Segoe UI', 10, 'bold'))
        style.configure('Log.TText', font=('Consolas', 9))

    def center_window(self):
        """Center window on screen."""
        self.root.update_idletasks()
        width = self.root.winfo_width()
        height = self.root.winfo_height()
        x = (self.root.winfo_screenwidth() // 2) - (width // 2)
        y = (self.root.winfo_screenheight() // 2) - (height // 2)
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
        """Create all UI widgets."""
        # Main container with notebook (tabs)
        self.notebook = ttk.Notebook(self.root)
        self.notebook.pack(fill=tk.BOTH, expand=True, padx=10, pady=10)

        # Tab 1: Dashboard Launcher
        self.create_dashboard_tab()

        # Tab 2: CLI Backtest Runner
        self.create_backtest_tab()

        # Tab 3: Configuration
        self.create_config_tab()

        # Tab 4: Logs/Output
        self.create_log_tab()

        # Status bar
        self.status_var = tk.StringVar(value="Ready")
        status_bar = ttk.Label(self.root, textvariable=self.status_var, relief=tk.SUNKEN, anchor=tk.W)
        status_bar.pack(fill=tk.X, side=tk.BOTTOM, padx=10, pady=(0, 10))

    def create_dashboard_tab(self):
        """Create the dashboard launcher tab."""
        frame = ttk.Frame(self.notebook, padding=20)
        self.notebook.add(frame, text="Dashboard")

        # Title
        ttk.Label(frame, text="Interactive Dashboard", style='Title.TLabel').pack(pady=(0, 10))
        ttk.Label(frame, text="Launch the Streamlit-based interactive dashboard for visual backtesting",
                  style='Info.TLabel', wraplength=600).pack(pady=(0, 20))

        # Dashboard options
        options_frame = ttk.LabelFrame(frame, text="Dashboard Options", padding=15)
        options_frame.pack(fill=tk.X, pady=10)

        # Port
        port_frame = ttk.Frame(options_frame)
        port_frame.pack(fill=tk.X, pady=5)
        ttk.Label(port_frame, text="Port:", width=15).pack(side=tk.LEFT)
        self.dashboard_port = tk.StringVar(value="8501")
        ttk.Entry(port_frame, textvariable=self.dashboard_port, width=10).pack(side=tk.LEFT, padx=5)
        ttk.Label(port_frame, text="(Default: 8501)", style='Info.TLabel').pack(side=tk.LEFT)

        # Browser option
        self.open_browser = tk.BooleanVar(value=True)
        ttk.Checkbutton(options_frame, text="Open browser automatically", variable=self.open_browser).pack(anchor=tk.W, pady=5)

        # Launch button
        btn_frame = ttk.Frame(frame)
        btn_frame.pack(pady=20)
        self.dashboard_btn = ttk.Button(btn_frame, text="Launch Dashboard", style='Accent.TButton',
                                         command=self.launch_dashboard, width=25)
        self.dashboard_btn.pack(side=tk.LEFT, padx=5)

        self.stop_dashboard_btn = ttk.Button(btn_frame, text="Stop Dashboard", command=self.stop_process,
                                              state=tk.DISABLED, width=15)
        self.stop_dashboard_btn.pack(side=tk.LEFT, padx=5)

        # Info
        info_text = (
            "The dashboard provides:\n"
            "- Interactive equity curves with benchmark comparison\n"
            "- Price charts with buy/sell signals\n"
            "- Monthly returns heatmap\n"
            "- Trade P&L distribution and analysis\n"
            "- Rolling Sharpe and drawdown metrics\n"
            "- CSV/JSON export of results"
        )
        ttk.Label(frame, text=info_text, style='Info.TLabel', justify=tk.LEFT).pack(pady=20, anchor=tk.W)

    def create_backtest_tab(self):
        """Create the CLI backtest runner tab."""
        frame = ttk.Frame(self.notebook, padding=20)
        self.notebook.add(frame, text="Run Backtest")

        # Title
        ttk.Label(frame, text="Command-Line Backtest Runner", style='Title.TLabel').pack(pady=(0, 10))
        ttk.Label(frame, text="Configure and run backtests with full parameter control",
                  style='Info.TLabel', wraplength=600).pack(pady=(0, 20))

        # Create scrollable frame for inputs
        canvas = tk.Canvas(frame)
        scrollbar = ttk.Scrollbar(frame, orient="vertical", command=canvas.yview)
        scrollable_frame = ttk.Frame(canvas)

        scrollable_frame.bind(
            "<Configure>",
            lambda e: canvas.configure(scrollregion=canvas.bbox("all"))
        )

        canvas.create_window((0, 0), window=scrollable_frame, anchor="nw")
        canvas.configure(yscrollcommand=scrollbar.set)

        canvas.pack(side="left", fill="both", expand=True)
        scrollbar.pack(side="right", fill="y")

        # Data Settings
        data_frame = ttk.LabelFrame(scrollable_frame, text="Data Settings", padding=15)
        data_frame.pack(fill=tk.X, pady=10)

        # Symbols
        ttk.Label(data_frame, text="Symbols (comma-separated):").grid(row=0, column=0, sticky=tk.W, pady=5)
        default_symbols = ",".join(self.config.get('data', {}).get('stock_symbols', ['SPY'])[:5])
        self.symbols_var = tk.StringVar(value=default_symbols)
        ttk.Entry(data_frame, textvariable=self.symbols_var, width=50).grid(row=0, column=1, sticky=tk.EW, padx=5, pady=5)

        # Date range
        ttk.Label(data_frame, text="Start Date:").grid(row=1, column=0, sticky=tk.W, pady=5)
        self.start_date_var = tk.StringVar(value=self.config.get('data', {}).get('default_start_date', '2023-01-01'))
        ttk.Entry(data_frame, textvariable=self.start_date_var, width=15).grid(row=1, column=1, sticky=tk.W, padx=5, pady=5)

        ttk.Label(data_frame, text="End Date:").grid(row=2, column=0, sticky=tk.W, pady=5)
        self.end_date_var = tk.StringVar(value=datetime.now().strftime('%Y-%m-%d'))
        ttk.Entry(data_frame, textvariable=self.end_date_var, width=15).grid(row=2, column=1, sticky=tk.W, padx=5, pady=5)

        # Interval
        ttk.Label(data_frame, text="Interval:").grid(row=3, column=0, sticky=tk.W, pady=5)
        self.interval_var = tk.StringVar(value="1d")
        ttk.Combobox(data_frame, textvariable=self.interval_var, values=["1d", "1h", "15m", "5m"], width=10, state="readonly").grid(row=3, column=1, sticky=tk.W, padx=5, pady=5)

        data_frame.columnconfigure(1, weight=1)

        # Strategy Settings
        strat_frame = ttk.LabelFrame(scrollable_frame, text="Strategy Settings", padding=15)
        strat_frame.pack(fill=tk.X, pady=10)

        ttk.Label(strat_frame, text="Strategy:").grid(row=0, column=0, sticky=tk.W, pady=5)
        self.strategy_var = tk.StringVar(value="moving_average")
        strategy_combo = ttk.Combobox(strat_frame, textvariable=self.strategy_var,
                                       values=["moving_average", "rsi", "breakout", "bollinger"], width=20, state="readonly")
        strategy_combo.grid(row=0, column=1, sticky=tk.W, padx=5, pady=5)
        strategy_combo.bind('<<ComboboxSelected>>', self.on_strategy_change)

        # Strategy parameters frame (dynamic)
        self.strat_params_frame = ttk.Frame(strat_frame)
        self.strat_params_frame.grid(row=1, column=0, columnspan=2, sticky=tk.EW, pady=10)
        self.create_strategy_params("moving_average")

        strat_frame.columnconfigure(1, weight=1)

        # Backtest Settings
        bt_frame = ttk.LabelFrame(scrollable_frame, text="Backtest Settings", padding=15)
        bt_frame.pack(fill=tk.X, pady=10)

        ttk.Label(bt_frame, text="Initial Capital:").grid(row=0, column=0, sticky=tk.W, pady=5)
        self.capital_var = tk.StringVar(value=str(self.config.get('backtest', {}).get('initial_capital', 100000)))
        ttk.Entry(bt_frame, textvariable=self.capital_var, width=15).grid(row=0, column=1, sticky=tk.W, padx=5, pady=5)

        ttk.Label(bt_frame, text="Commission (%):").grid(row=1, column=0, sticky=tk.W, pady=5)
        self.commission_var = tk.StringVar(value=str(self.config.get('backtest', {}).get('commission_per_trade', 0.001) * 100))
        ttk.Entry(bt_frame, textvariable=self.commission_var, width=15).grid(row=1, column=1, sticky=tk.W, padx=5, pady=5)

        ttk.Label(bt_frame, text="Slippage (bps):").grid(row=2, column=0, sticky=tk.W, pady=5)
        self.slippage_var = tk.StringVar(value=str(self.config.get('backtest', {}).get('slippage_bps', 5)))
        ttk.Entry(bt_frame, textvariable=self.slippage_var, width=15).grid(row=2, column=1, sticky=tk.W, padx=5, pady=5)

        ttk.Label(bt_frame, text="Position Size (0-1):").grid(row=3, column=0, sticky=tk.W, pady=5)
        self.position_size_var = tk.StringVar(value="0.95")
        ttk.Entry(bt_frame, textvariable=self.position_size_var, width=15).grid(row=3, column=1, sticky=tk.W, padx=5, pady=5)

        # Benchmark
        ttk.Label(bt_frame, text="Benchmark Symbol:").grid(row=4, column=0, sticky=tk.W, pady=5)
        self.benchmark_var = tk.StringVar(value=self.config.get('backtest', {}).get('benchmark_symbol', 'SPY'))
        ttk.Entry(bt_frame, textvariable=self.benchmark_var, width=15).grid(row=4, column=1, sticky=tk.W, padx=5, pady=5)

        self.compare_benchmark_var = tk.BooleanVar(value=True)
        ttk.Checkbutton(bt_frame, text="Compare with benchmark", variable=self.compare_benchmark_var).grid(row=5, column=0, columnspan=2, sticky=tk.W, pady=5)

        # Output
        ttk.Label(bt_frame, text="Output File (optional):").grid(row=6, column=0, sticky=tk.W, pady=5)
        output_frame = ttk.Frame(bt_frame)
        output_frame.grid(row=6, column=1, sticky=tk.EW, padx=5, pady=5)
        self.output_var = tk.StringVar()
        ttk.Entry(output_frame, textvariable=self.output_var, width=35).pack(side=tk.LEFT, fill=tk.X, expand=True)
        ttk.Button(output_frame, text="Browse", command=self.browse_output).pack(side=tk.LEFT, padx=5)

        bt_frame.columnconfigure(1, weight=1)

        # Action buttons
        btn_frame = ttk.Frame(scrollable_frame)
        btn_frame.pack(fill=tk.X, pady=20)

        self.run_btn = ttk.Button(btn_frame, text="Run Backtest", style='Accent.TButton',
                                   command=self.run_backtest, width=20)
        self.run_btn.pack(side=tk.LEFT, padx=5)

        self.stop_btn = ttk.Button(btn_frame, text="Stop", command=self.stop_process,
                                    state=tk.DISABLED, width=15)
        self.stop_btn.pack(side=tk.LEFT, padx=5)

        ttk.Button(btn_frame, text="Clear Output", command=self.clear_log, width=15).pack(side=tk.LEFT, padx=5)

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
            ttk.Label(self.strat_params_frame, text=f"{label}:").grid(row=i, column=0, sticky=tk.W, pady=3, padx=5)
            var = tk.StringVar(value=default)
            self.strat_param_vars[key] = var

            if isinstance(extra, list):  # Combobox
                ttk.Combobox(self.strat_params_frame, textvariable=var, values=extra, width=15, state="readonly").grid(row=i, column=1, sticky=tk.W, padx=5, pady=3)
            else:  # Entry with hint
                entry_frame = ttk.Frame(self.strat_params_frame)
                entry_frame.grid(row=i, column=1, sticky=tk.W, padx=5, pady=3)
                ttk.Entry(entry_frame, textvariable=var, width=15).pack(side=tk.LEFT)
                ttk.Label(entry_frame, text=f"({extra})", style='Info.TLabel').pack(side=tk.LEFT, padx=3)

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
        """Create the configuration editor tab."""
        frame = ttk.Frame(self.notebook, padding=20)
        self.notebook.add(frame, text="Configuration")

        ttk.Label(frame, text="Configuration Editor", style='Title.TLabel').pack(pady=(0, 10))
        ttk.Label(frame, text="Edit config.yaml directly. Click Save Config to keep changes.",
                  style='Info.TLabel').pack(pady=(0, 10))

        # Text editor for config
        editor_frame = ttk.Frame(frame)
        editor_frame.pack(fill=tk.BOTH, expand=True)

        self.config_text = scrolledtext.ScrolledText(editor_frame, wrap=tk.NONE, font=('Consolas', 10))
        self.config_text.pack(fill=tk.BOTH, expand=True)

        # Load current config
        with self.config_path.open("r", encoding="utf-8") as f:
            self.config_text.insert(tk.END, f.read())

        # Buttons
        btn_frame = ttk.Frame(frame)
        btn_frame.pack(fill=tk.X, pady=10)

        ttk.Button(btn_frame, text="Save Config", command=self.save_config_from_editor, style='Accent.TButton').pack(side=tk.LEFT, padx=5)
        ttk.Button(btn_frame, text="Reload", command=self.reload_config).pack(side=tk.LEFT, padx=5)
        ttk.Button(btn_frame, text="Validate YAML", command=self.validate_yaml).pack(side=tk.LEFT, padx=5)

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
        """Create the log/output tab."""
        frame = ttk.Frame(self.notebook, padding=10)
        self.notebook.add(frame, text="Output Log")

        # Log display
        self.log_text = scrolledtext.ScrolledText(frame, wrap=tk.WORD, font=('Consolas', 9), state=tk.DISABLED)
        self.log_text.pack(fill=tk.BOTH, expand=True)

        # Configure tags for colored output
        self.log_text.tag_config("INFO", foreground="#000000")
        self.log_text.tag_config("SUCCESS", foreground="#008000")
        self.log_text.tag_config("ERROR", foreground="#FF0000")
        self.log_text.tag_config("WARNING", foreground="#FFA500")
        self.log_text.tag_config("COMMAND", foreground="#0000FF")

        # Buttons
        btn_frame = ttk.Frame(frame)
        btn_frame.pack(fill=tk.X, pady=5)

        ttk.Button(btn_frame, text="Clear Log", command=self.clear_log).pack(side=tk.LEFT, padx=5)
        ttk.Button(btn_frame, text="Save Log", command=self.save_log).pack(side=tk.LEFT, padx=5)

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
        self.stop_dashboard_btn.config(state=tk.NORMAL)
        self.status_var.set("Launching dashboard...")

        self.log(f"Starting dashboard on port {port}...", "COMMAND")

        def run_dashboard():
            dashboard_path = self.src_dir / "dashboard.py"
            cmd = [sys.executable, "-m", "streamlit", "run", str(dashboard_path),
                   "--server.port", port, "--server.headless", "false"]

            if not self.open_browser.get():
                cmd.extend(["--server.headless", "true"])

            try:
                self.current_process = subprocess.Popen(
                    cmd,
                    cwd=str(self.base_dir),
                    stdout=subprocess.PIPE,
                    stderr=subprocess.STDOUT,
                    text=True,
                    bufsize=1,
                    creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)
                )

                # Read output
                for line in iter(self.current_process.stdout.readline, ''):
                    if line:
                        self.root.after(0, lambda l=line: self.log(l.strip(), "INFO"))

                self.current_process.wait()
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
        self.stop_btn.config(state=tk.NORMAL)
        self.status_var.set("Running backtest...")

        self.log(f"Running: {' '.join(cmd)}", "COMMAND")

        def run_backtest_thread():
            try:
                self.current_process = subprocess.Popen(
                    cmd,
                    cwd=str(self.base_dir),
                    stdout=subprocess.PIPE,
                    stderr=subprocess.STDOUT,
                    text=True,
                    bufsize=1,
                    creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)
                )

                for line in iter(self.current_process.stdout.readline, ''):
                    if line:
                        level = "INFO"
                        if "ERROR" in line.upper() or "FAIL" in line.upper():
                            level = "ERROR"
                        elif "WARN" in line.upper():
                            level = "WARNING"
                        elif "SUCCESS" in line.upper() or "COMPLETE" in line.upper():
                            level = "SUCCESS"
                        self.root.after(0, lambda l=line, lv=level: self.log(l.strip(), lv))

                self.current_process.wait()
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
            self.log("Process terminated by user", "WARNING")
            self.on_process_complete()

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
