"""Verify the web workspace using a deterministic local market fixture."""
from datetime import date
from pathlib import Path
import shutil
import sys

import numpy as np
import pandas as pd
from streamlit.testing.v1 import AppTest

PROJECT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT / "src"))
from data_loader import cache_filename


def test_workspace_runs_and_switches_views_without_refetching(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    shutil.copyfile(PROJECT / "config.yaml", tmp_path / "config.yaml")
    start, end = date(2023, 1, 1), date(2023, 7, 1)
    dates = pd.date_range(start, end, freq="B", inclusive="left")
    close = 100 + 10 * np.sin(np.arange(len(dates)) / 7)
    bars = pd.DataFrame(
        {"open": close, "high": close + 1, "low": close - 1, "close": close, "volume": 1000},
        index=dates,
    )
    cache = tmp_path / "data" / "cache"
    cache.mkdir(parents=True)
    for symbol in ("TEST", "SPY"):
        bars.to_parquet(cache / cache_filename(symbol, start.isoformat(), end.isoformat(), "1d"))

    page = AppTest.from_file(str(PROJECT / "src" / "dashboard.py")).run()
    assert not page.exception
    assert page.title[0].value == "Strategy lab"
    assert page.button[0].proto.help
    page.text_input[0].set_value("TEST")
    page.date_input[0].set_value(start)
    page.date_input[1].set_value(end)
    page.button[0].click().run()
    assert not page.exception
    assert not page.error
    assert page.success
    assert len(page.get("plotly_chart")) == 1
    assert page.get("download_button")[0].proto.help
    for view in ("Monthly returns", "Trades", "Signals", "Rolling metrics"):
        page.radio[0].set_value(view).run()
        assert not page.exception
        assert not page.error
        assert len(page.get("plotly_chart")) == 1


def test_watchlist_is_opt_in_and_keeps_last_prices_on_partial_failure(monkeypatch, tmp_path):
    import yfinance as yf

    monkeypatch.chdir(tmp_path)
    shutil.copyfile(PROJECT / "config.yaml", tmp_path / "config.yaml")
    calls = []
    offline = set()
    moments = pd.DatetimeIndex(["2025-11-01T15:01:00-04:00", "2025-11-01T15:00:00-04:00", "2025-11-01T15:02:00-04:00"])

    class MockTicker:
        def __init__(self, symbol):
            self.symbol = symbol

        def history(self, **kwargs):
            calls.append((self.symbol, kwargs))
            if self.symbol in offline or self.symbol == "XRP-USD":
                raise TimeoutError
            return pd.DataFrame({"Close": [110.25, 105.5, float("nan")]}, index=moments)

    monkeypatch.setattr(yf, "Ticker", MockTicker)
    page = AppTest.from_file(str(PROJECT / "src" / "dashboard.py")).run()
    assert not page.exception
    assert not calls
    page.toggle[0].set_value(True).run()
    assert not page.exception
    assert len(calls) == 9
    assert all(p["interval"] == "1m" and p["prepost"] is False for _, p in calls)
    stock, crypto = (item.value for item in page.dataframe)
    assert stock.iloc[0].to_dict() == {
        "Symbol": "AAPL",
        "Price (USD)": "$110.25",
        "Bar start (UTC)": "01 Nov 19:01",
        "Status": "Older price",
    }
    assert crypto.loc[crypto["Symbol"] == "XRP-USD", "Price (USD)"].item() == "Unavailable"
    offline.add("AAPL")
    next(button for button in page.button if button.label == "Refresh prices").click().run()
    assert not page.exception
    row = page.dataframe[0].value.iloc[0]
    assert (row["Price (USD)"], row["Status"]) == ("$110.25", "Last available")
    assert len(calls) == 18
