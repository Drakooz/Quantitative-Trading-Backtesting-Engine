"""Exercise the desktop buttons against their real local child processes."""
import contextlib
import os
from pathlib import Path
import shutil
import socket
import sys
import time
import tkinter as tk
from urllib.error import URLError
from urllib.request import urlopen

import numpy as np
import pandas as pd
import pytest

PROJECT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT / "src"))
import gui_launcher
from data_loader import cache_filename


@pytest.fixture
def launcher(monkeypatch, tmp_path):
    try:
        root = tk.Tk()
    except tk.TclError as exc:
        pytest.skip(f"GUI test requires a Tk display: {exc}")
    shutil.copyfile(PROJECT / "config.yaml", tmp_path / "config.yaml")
    monkeypatch.setattr(gui_launcher, "app_paths", lambda: (PROJECT, tmp_path))
    monkeypatch.setenv("PYTHONPATH", os.pathsep.join([str(PROJECT), os.environ.get("PYTHONPATH", "")]))
    app = gui_launcher.BacktestLauncher(root)
    root.geometry("820x620")
    root.update()
    try:
        yield app
    finally:
        proc = app.current_process
        if proc and proc.poll() is None:
            proc.kill()
        root.destroy()


def wait_for(root, condition, seconds=15):
    """Poll from Tk's event loop so the worker can post completion callbacks."""
    deadline = time.monotonic() + seconds
    outcome = []

    def poll():
        try:
            if condition():
                outcome.append(True)
                root.quit()
                return
            if time.monotonic() >= deadline:
                outcome.append(False)
                root.quit()
                return
        except Exception as exc:
            outcome.append(exc)
            root.quit()
            return
        root.after(40, poll)

    root.after(0, poll)
    root.mainloop()
    if isinstance(outcome[0], Exception):
        raise outcome[0]
    assert outcome[0], "Timed out waiting for the launcher"


def test_compact_backtest_form_and_output(launcher, tmp_path):
    app = launcher
    assert [app.notebook.tab(i, "text") for i in range(4)] == [
        "Overview", "Backtest", "Configuration", "Output log",
    ]
    app.notebook.select(1)
    app.root.update()
    assert app.run_btn.winfo_viewable()
    assert app.run_btn.winfo_rooty() + app.run_btn.winfo_height() <= app.root.winfo_rooty() + app.root.winfo_height()
    app.strategy_var.set("rsi")
    app.on_strategy_change()
    assert "period" in app.strat_param_vars
    app.strategy_var.set("moving_average")
    app.on_strategy_change()
    assert "short_window" in app.strat_param_vars

    start, end = "2023-01-01", "2023-06-01"
    dates = pd.date_range(start, end, freq="B", inclusive="left")
    close = 100 + 10 * np.sin(np.arange(len(dates)) / 7)
    bars = pd.DataFrame(
        {"open": close, "high": close + 1, "low": close - 1, "close": close, "volume": 1000},
        index=dates,
    )
    cache = tmp_path / "data" / "cache"
    cache.mkdir(parents=True)
    bars.to_parquet(cache / cache_filename("TEST", start, end, "1d"))
    output = tmp_path / "results.csv"
    app.symbols_var.set("TEST")
    app.start_date_var.set(start)
    app.end_date_var.set(end)
    app.interval_var.set("1d")
    app.compare_benchmark_var.set(False)
    app.output_var.set(str(output))
    app.run_btn.invoke()
    assert app.dashboard_btn.instate(["disabled"])
    wait_for(app.root, lambda: app.status_var.get() == "Ready")
    log = app.log_text.get("1.0", tk.END)
    assert output.exists(), log
    assert "Total Return:" in log
    assert app.dashboard_btn.instate(["!disabled"])


def test_dashboard_button_launches_and_stops_local_server(launcher):
    app = launcher
    with contextlib.closing(socket.socket()) as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    app.dashboard_port.set(str(port))
    app.open_browser.set(False)
    app.dashboard_btn.invoke()

    def healthy():
        try:
            with urlopen(f"http://127.0.0.1:{port}/_stcore/health", timeout=0.2) as response:
                return response.status == 200
        except (OSError, URLError):
            return False

    wait_for(app.root, healthy)
    assert app.run_btn.instate(["disabled"])
    assert app.stop_dashboard_btn.instate(["!disabled"])
    app.stop_dashboard_btn.invoke()
    wait_for(app.root, lambda: app.status_var.get() == "Ready")
    assert not healthy()
    assert app.run_btn.instate(["!disabled"])
