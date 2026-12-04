# Quantitative Trading Backtesting Engine

A comprehensive, production-ready backtesting framework for quantitative trading strategies with interactive dashboard.

## Features

### Data Management
- **Multi-asset support**: Stocks (via Yahoo Finance) and Cryptocurrencies
- **Flexible timeframes**: Daily, hourly, 15-minute, 5-minute intervals
- **Automatic caching**: Parquet-based caching for fast repeated runs
- **Date alignment**: Automatic synchronization of multi-symbol data

### Trading Strategies
| Strategy | Description | Key Parameters |
|----------|-------------|----------------|
| **Moving Average Crossover** | Trend following with SMA/EMA crossovers | Short/Long windows, MA type |
| **RSI Mean Reversion** | Buy oversold, sell overbought | Period, oversold/overbought levels |
| **Breakout/Donchian** | Volatility breakout with stops | Lookback, threshold, stop-loss, take-profit |
| **Bollinger Bands** | Mean reversion at band touches | Period, standard deviations |

### Performance Analytics
- **Risk-Adjusted Returns**: Sharpe Ratio, Sortino Ratio
- **Drawdown Analysis**: Maximum drawdown, duration, recovery
- **Trade Statistics**: Win rate, profit factor, avg win/loss, trade duration
- **Benchmark Comparison**: Alpha, Beta, Correlation, Information Ratio, Up/Down Capture
- **Rolling Metrics**: Time-varying Sharpe and drawdown

### Realistic Simulation
- **Transaction Costs**: Configurable commission per trade
- **Slippage**: Basis-point slippage model
- **Position Sizing**: Fractional capital allocation
- **Risk Management**: Stop-loss, take-profit, max positions

### Interactive Dashboard
Built with **Streamlit** and **Plotly**:
- Equity curves with benchmark comparison
- Price charts with buy/sell signals
- Monthly returns heatmap
- Trade P&L distribution
- Rolling performance metrics
- Export results to CSV/JSON

## Quick Start

### Installation

```bash
# Clone or navigate to the project
cd quant-backtest-engine

# Create virtual environment (recommended)
python -m venv .venv
source .venv/bin/activate  # Windows: .venv\Scripts\activate

# Install dependencies
pip install -r requirements.txt
```

### Run a Backtest (CLI)

```bash
# Simple moving average backtest on SPY
python -m src.cli --symbol SPY --strategy moving_average --start 2023-01-01 --end 2023-12-31

# RSI strategy on multiple stocks with benchmark comparison
python -m src.cli --symbols AAPL,MSFT,GOOGL --strategy rsi --compare-benchmark

# Breakout strategy on crypto with custom parameters
python -m src.cli --symbol BTC-USD --strategy breakout --params '{"lookback_period": 20, "breakout_threshold": 0.02}'

# Save results to CSV
python -m src.cli --symbol SPY --strategy moving_average --output results.csv
```

### Launch Interactive Dashboard

```bash
python -m src.cli --dashboard
# Or directly with Streamlit:
streamlit run src/dashboard.py --server.address 127.0.0.1
```

Then open http://localhost:8501 in your browser.

## Project Structure

```
quant-backtest-engine/
├── config.yaml              # Configuration file
├── requirements.txt         # Python dependencies
├── README.md               # This file
├── src/
│   ├── __init__.py         # Package exports
│   ├── cli.py              # Command-line interface
│   ├── data_loader.py      # Data fetching & caching
│   ├── strategies.py       # Trading strategies
│   ├── backtest_engine.py  # Backtesting engine
│   └── dashboard.py        # Streamlit dashboard
├── tests/
│   └── test_backtest_engine.py  # Unit tests
├── data/
│   └── cache/              # Cached market data (auto-created)
└── notebooks/              # Jupyter notebooks for research
```

## Configuration

Edit `config.yaml` to customize:

```yaml
data:
  default_start_date: "2020-01-01"
  default_end_date: "2024-12-31"
  crypto_symbols: ["BTC-USD", "ETH-USD", "SOL-USD"]
  stock_symbols: ["SPY", "QQQ", "AAPL", "MSFT", "NVDA"]

backtest:
  initial_capital: 100000
  commission_per_trade: 0.001    # 0.1%
  slippage_bps: 5                # 5 basis points
  risk_free_rate: 0.02           # 2% annual
  benchmark_symbol: "SPY"

strategies:
  moving_average:
    short_window: 20
    long_window: 50
    type: "SMA"
  rsi:
    period: 14
    oversold: 30
    overbought: 70
  breakout:
    lookback_period: 20
    breakout_threshold: 0.02
    stop_loss_pct: 0.05
    take_profit_pct: 0.10
```

## Python API Usage

```python
from src import DataLoader, MovingAverageStrategy, BacktestEngine

# Load data
loader = DataLoader()
data = loader.fetch_symbol("SPY", start="2023-01-01", end="2023-12-31")

# Create strategy
strategy = MovingAverageStrategy(short_window=20, long_window=50)
signals = strategy.generate_signals(data)

# Run backtest
engine = BacktestEngine()
result = engine.run_backtest(data, signals, symbol="SPY")

# Access results
print(f"Total Return: {result.total_return_pct:.2%}")
print(f"Sharpe Ratio: {result.sharpe_ratio:.2f}")
print(f"Max Drawdown: {result.max_drawdown_pct:.2%}")
print(f"Win Rate: {result.win_rate:.2%}")

# Compare with benchmark
bench_data = loader.fetch_symbol("SPY", start="2023-01-01", end="2023-12-31")
comparison = engine.compare_with_benchmark(result, bench_data)
print(f"Alpha: {comparison['alpha']:.2%}")
print(f"Beta: {comparison['beta']:.2f}")
```

## Running Tests

```bash
# Run all tests
pytest tests/ -v

# Run with coverage
pytest tests/ --cov=src --cov-report=html
```

## Example Output

### CLI Output
```
Backtesting moving_average on 1 symbol(s)
   Period: 2023-01-01 to 2023-12-31
   Capital: $100,000.00
   Commission: 0.100%
   Slippage: 5 bps

Running backtest for SPY...
   Total Return: 12.34% ($12,340.00)
   Annualized:   12.34%
   Sharpe:       1.45
   Max DD:       -8.23%
   Win Rate:     58.33%
   Trades:       12
   Profit Factor: 2.15
   Alpha:        2.15%
   Beta:         0.95
   Correlation:  0.92
```

### Dashboard Features
- **Equity Curve**: Strategy vs benchmark with drawdown
- **Price & Signals**: Candlestick chart with entry/exit markers
- **Monthly Returns**: Heatmap calendar view
- **Trade Analysis**: P&L histograms and trade list
- **Rolling Metrics**: 63-day rolling Sharpe and drawdown

## Extending the Engine

### Adding a New Strategy

```python
from src.strategies import BaseStrategy

class MyCustomStrategy(BaseStrategy):
    def __init__(self, param1=10, param2=20):
        super().__init__("MyCustom", {'param1': param1, 'param2': param2})
        self.param1 = param1
        self.param2 = param2

    def generate_signals(self, data: pd.DataFrame) -> pd.DataFrame:
        df = data.copy()
        # Your signal logic here
        df['signal'] = 0
        df['position'] = df['signal'].diff()
        df['strategy'] = self.name
        return df

# Register in factory (in strategies.py)
# strategies['my_custom'] = MyCustomStrategy
```

### Custom Data Source

```python
from src.data_loader import DataLoader

class CustomDataLoader(DataLoader):
    def fetch_symbol(self, symbol, start, end, interval="1d", **kwargs):
        # Your custom data fetching logic
        return your_dataframe
```

## License

MIT License - Feel free to use for personal or commercial projects.

## Contributing

1. Fork the repository
2. Create a feature branch
3. Add tests for new functionality
4. Ensure all tests pass
5. Submit a pull request

## Disclaimer

**This software is for educational and research purposes only.** Past performance does not guarantee future results. Trading involves substantial risk of loss and is not suitable for every investor. Never trade with money you cannot afford to lose.
## Desktop workspace

The app opens directly to **New backtest**. Choose data and a strategy,
then click **Run backtest**. Capital, trading costs, benchmark comparison,
and a CSV/JSON destination are under **Show run options**. Completed runs
and failures appear in **Run output** without an extra click.

**Dashboard** opens the local browser workspace for charts and CSV exports.
**Settings** edits saved defaults; reopen the app to apply them to the setup
form. Hover over a desktop button or focus it with Tab for a short explanation.

## Windows desktop build

For the [Windows release](https://github.com/Drakooz/Quantitative-Trading-Backtesting-Engine/releases/latest),
extract the entire ZIP into a folder, then open `QuantBacktestEngine.exe` inside
the extracted `QuantBacktestEngine` folder. Keep the `_internal` folder next to
the executable. The app does not unpack its dependencies on each launch.

To build from source, use 64-bit Python 3.13 and a clean virtual environment:

```powershell
py -3.13 -m venv .venv
.\.venv\Scripts\python.exe -m pip install --require-hashes -r requirements-windows.lock
.\.venv\Scripts\python.exe build_exe.py
.\dist\QuantBacktestEngine\QuantBacktestEngine.exe
```

The build writes `dist/QuantBacktestEngine-Windows-x64.zip`. To refresh
the Windows x64 lock, run `py -3.13 tools/lock_windows.py` on Windows and review
the dependency diff and audit before rebuilding.

The executable stores its settings in
`%LOCALAPPDATA%\QuantBacktestEngine\config.yaml`. Upgrading does not overwrite
these settings. The safer cache filenames are different in this release, so
the app may re-download historical prices the first time you run a backtest.

### Market watchlist

In the browser dashboard, turn on **Market watchlist** to see recent USD
prices for popular US stocks and cryptocurrencies. The watchlist is off by
default and does not affect the historical prices used in backtests. When
enabled, it refreshes about once a minute while the dashboard is open
(Streamlit 1.37+); **Refresh prices** also works manually.

Prices are the latest available one-minute bar closes from Yahoo Finance, not
streaming quotes. The table shows each bar's UTC start time. US stocks use
regular-session prices, so the last session's price may remain visible after
hours. If a refresh fails, earlier prices are marked **Last available**;
missing prices are never filled with estimates.
