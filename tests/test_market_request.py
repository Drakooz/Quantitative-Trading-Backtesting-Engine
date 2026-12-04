from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import pytest

from src.cli import run_dashboard
from src.data_loader import cache_filename, market_request


@pytest.mark.parametrize("ticker", ["SPY", "^GSPC", "BRK-B", "EURUSD=X", "BTC-USD"])
def test_supported_symbols_have_plain_cache_names(ticker):
    name = cache_filename(ticker, "2023-01-01", "2023-06-01", "1d")
    assert len(name) == 72
    assert Path(name).name == name
    assert name.endswith(".parquet")
    assert name == cache_filename(ticker.lower(), "2023-01-01", "2023-06-01", "1d")


def test_distinct_symbols_do_not_alias():
    keys = {cache_filename(ticker, "2023-01-01", "2023-06-01", "1d")
            for ticker in ("BRK-B", "BRK.B", "BRKB")}
    assert len(keys) == 3


@pytest.mark.parametrize("inputs", [
    ("Example Company", "2023-01-01", "2023-06-01", "1d"),
    ("SPY", "2023-02-30", "2023-06-01", "1d"),
    ("SPY", "2023-06-01", "2023-01-01", "1d"),
    ("SPY", "2023-01-01", "2023-06-01", "odd"),
])
def test_invalid_market_request_is_rejected(inputs):
    with pytest.raises(ValueError):
        market_request(*inputs)


def test_cli_dashboard_binds_to_loopback_and_returns_child_status():
    with patch("subprocess.run", return_value=SimpleNamespace(returncode=2)) as run:
        assert run_dashboard(SimpleNamespace(port=8501)) == 2
    cmd = run.call_args.args[0]
    assert cmd[cmd.index("--server.address") + 1] == "127.0.0.1"
    assert cmd[cmd.index("--server.port") + 1] == "8501"
