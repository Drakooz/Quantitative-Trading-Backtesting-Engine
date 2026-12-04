#!/usr/bin/env python
"""
Command Line Interface for Quantitative Trading Backtesting Engine

Usage:
    python -m src.cli --symbol SPY --strategy moving_average --start 2023-01-01 --end 2023-12-31
    python -m src.cli --symbols AAPL,MSFT,GOOGL --strategy rsi --compare-benchmark
    python -m src.cli --dashboard  # Launch Streamlit dashboard
"""

import argparse
import sys
import yaml
import pandas as pd
from pathlib import Path
from datetime import datetime
from typing import List, Optional

# Add src to path
sys.path.insert(0, str(Path(__file__).parent))

from data_loader import DataLoader
from strategies import create_strategy
from backtest_engine import BacktestEngine


def parse_args() -> argparse.Namespace:
    """Parse command line arguments."""
    parser = argparse.ArgumentParser(
        description="Quantitative Trading Backtesting Engine",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=(
            "Examples:\n"
            "  # Single symbol backtest\n"
            "  python -m src.cli --symbol SPY --strategy moving_average --start 2023-01-01 --end 2023-12-31\n\n"
            "  # Multiple symbols\n"
            "  python -m src.cli --symbols AAPL,MSFT,GOOGL --strategy rsi\n\n"
            "  # With custom parameters\n"
            '  python -m src.cli --symbol BTC-USD --strategy breakout --params \'{"lookback_period": 20, "breakout_threshold": 0.02}\'\n\n'
            "  # Launch dashboard\n"
            "  python -m src.cli --dashboard\n\n"
            "  # Compare with benchmark\n"
            "  python -m src.cli --symbol SPY --strategy moving_average --compare-benchmark"
        )
    )

    # Data arguments
    data_group = parser.add_argument_group('Data Options')
    data_group.add_argument('--symbol', type=str, help='Single symbol to backtest (e.g., SPY, BTC-USD)')
    data_group.add_argument('--symbols', type=str, help='Comma-separated list of symbols')
    data_group.add_argument('--start', type=str, default='2023-01-01', help='Start date (YYYY-MM-DD)')
    data_group.add_argument('--end', type=str, default=None, help='End date (YYYY-MM-DD, default: today)')
    data_group.add_argument('--interval', type=str, default='1d', choices=['1d', '1h', '15m', '5m'],
                           help='Data interval')
    data_group.add_argument('--no-cache', action='store_true', help='Force refresh data (ignore cache)')

    # Strategy arguments
    strategy_group = parser.add_argument_group('Strategy Options')
    strategy_group.add_argument('--strategy', type=str,
                               choices=['moving_average', 'ma', 'rsi', 'breakout', 'bollinger', 'bb'],
                               help='Strategy to use (required unless --dashboard)')
    strategy_group.add_argument('--params', type=str, default='{}',
                               help='JSON string of strategy parameters')
    strategy_group.add_argument('--config', type=str, default='config.yaml',
                               help='Path to config file')

    # Backtest arguments
    bt_group = parser.add_argument_group('Backtest Options')
    bt_group.add_argument('--capital', type=float, default=100000, help='Initial capital')
    bt_group.add_argument('--commission', type=float, default=0.001, help='Commission per trade (0.001 = 0.1%%)')
    bt_group.add_argument('--slippage', type=int, default=5, help='Slippage in basis points')
    bt_group.add_argument('--position-size', type=float, default=1.0, help='Position size as fraction of capital')
    bt_group.add_argument('--max-positions', type=int, default=1, help='Max concurrent positions')
    bt_group.add_argument('--allow-short', action='store_true', help='Allow short positions')

    # Analysis arguments
    analysis_group = parser.add_argument_group('Analysis Options')
    analysis_group.add_argument('--benchmark', type=str, default='SPY', help='Benchmark symbol for comparison')
    analysis_group.add_argument('--compare-benchmark', action='store_true', help='Compare with benchmark')
    analysis_group.add_argument('--output', type=str, help='Output file for results (CSV/JSON)')
    analysis_group.add_argument('--verbose', '-v', action='store_true', help='Verbose output')

    # Dashboard
    parser.add_argument('--dashboard', action='store_true', help='Launch Streamlit dashboard')
    parser.add_argument('--port', type=int, default=8501, help='Dashboard port')

    return parser.parse_args()


def run_cli_backtest(args: argparse.Namespace) -> int:
    """Run backtest from CLI."""
    import json

    # Load config
    with open(args.config, 'r') as f:
        config = yaml.safe_load(f)

    # Parse symbols
    if args.symbols:
        symbols = [s.strip().upper() for s in args.symbols.split(',')]
    elif args.symbol:
        symbols = [args.symbol.upper()]
    else:
        symbols = config['data']['stock_symbols'][:3]

    # Parse dates
    start_date = args.start
    end_date = args.end or datetime.now().strftime('%Y-%m-%d')

    # Parse strategy parameters
    try:
        strategy_params = json.loads(args.params)
    except json.JSONDecodeError:
        print(f"Error: Invalid JSON in --params: {args.params}")
        return 1

    # Merge with config defaults
    config_params = config['strategies'].get(args.strategy, {})
    config_params.update(strategy_params)
    strategy_params = config_params

    print(f"[BACKTEST] {args.strategy} on {len(symbols)} symbol(s)")
    print(f"   Period: {start_date} to {end_date}")
    print(f"   Capital: ${args.capital:,.2f}")
    print(f"   Commission: {args.commission*100:.3f}%")
    print(f"   Slippage: {args.slippage} bps")
    print()

    # Initialize components
    loader = DataLoader(args.config)
    engine = BacktestEngine(args.config)
    engine.initial_capital = args.capital
    engine.commission_per_trade = args.commission
    engine.slippage_rate = args.slippage / 10000

    # Fetch data
    print("[FETCH] Fetching market data...")
    data_dict = loader.fetch_multiple(
        symbols,
        start=start_date,
        end=end_date,
        interval=args.interval,
        use_cache=not args.no_cache,
        show_progress=True
    )

    if not data_dict:
        print("[ERROR] No data fetched. Check symbols and date range.")
        return 1

    # Fetch benchmark if needed
    benchmark_data = None
    if args.compare_benchmark:
        benchmark_data = loader.fetch_symbol(args.benchmark, start_date, end_date, args.interval)
        if benchmark_data.empty:
            print(f"[WARN] Could not fetch benchmark {args.benchmark}")

    # Run backtests
    results = {}
    all_trades = []

    for symbol in symbols:
        if symbol not in data_dict:
            print(f"[WARN] No data for {symbol}, skipping...")
            continue

        print(f"\n[RUN] Running backtest for {symbol}...")
        data = data_dict[symbol]

        # Create strategy and generate signals
        strategy = create_strategy(args.strategy, strategy_params)
        signals = strategy.generate_signals(data)

        # Run backtest
        result = engine.run_backtest(
            data,
            signals,
            symbol=symbol,
            strategy_name=f"{args.strategy}_{symbol}",
            initial_capital=args.capital,
            position_size=args.position_size,
            max_positions=args.max_positions,
            allow_short=args.allow_short
        )

        results[symbol] = result
        all_trades.extend([t for t in result.trades if not t.is_open])

        # Print summary
        print(f"   Total Return: {result.total_return_pct:.2%} (${result.total_return:,.2f})")
        print(f"   Annualized:   {result.annualized_return:.2%}")
        print(f"   Sharpe:       {result.sharpe_ratio:.2f}")
        print(f"   Max DD:       {result.max_drawdown_pct:.2%}")
        print(f"   Win Rate:     {result.win_rate:.2%}")
        print(f"   Trades:       {result.total_trades}")
        print(f"   Profit Factor: {result.profit_factor:.2f}")

        # Benchmark comparison
        if benchmark_data is not None and not benchmark_data.empty:
            comparison = engine.compare_with_benchmark(result, benchmark_data)
            if comparison:
                print(f"   Alpha:        {comparison['alpha']:.2%}")
                print(f"   Beta:         {comparison['beta']:.2f}")
                print(f"   Correlation:  {comparison['correlation']:.2f}")
                print(f"   Info Ratio:   {comparison['information_ratio']:.2f}")

    # Summary table
    if len(results) > 1:
        print("\n" + "="*80)
        print("SUMMARY")
        print("="*80)
        summary_data = []
        for symbol, result in results.items():
            summary_data.append({
                'Symbol': symbol,
                'Return %': f"{result.total_return_pct:.2%}",
                'Annual %': f"{result.annualized_return:.2%}",
                'Sharpe': f"{result.sharpe_ratio:.2f}",
                'Max DD %': f"{result.max_drawdown_pct:.2%}",
                'Win Rate': f"{result.win_rate:.2%}",
                'Trades': result.total_trades,
                'Profit Factor': f"{result.profit_factor:.2f}"
            })
        summary_df = pd.DataFrame(summary_data)
        print(summary_df.to_string(index=False))

    # Export results
    if args.output:
        output_path = Path(args.output)
        if output_path.suffix == '.csv':
            # Export metrics
            metrics_list = [r.to_dict() for r in results.values()]
            pd.DataFrame(metrics_list).to_csv(output_path, index=False)
            print(f"\n[SAVE] Metrics saved to {output_path}")

            # Export trades
            trades_path = output_path.with_stem(output_path.stem + '_trades')
            trades_data = []
            for t in all_trades:
                trades_data.append({
                    'symbol': t.symbol,
                    'entry_date': t.entry_date,
                    'exit_date': t.exit_date,
                    'side': t.side,
                    'entry_price': t.entry_price,
                    'exit_price': t.exit_price,
                    'quantity': t.quantity,
                    'pnl': t.pnl,
                    'pnl_pct': t.pnl_pct,
                    'duration_days': t.duration_days,
                    'commission': t.commission,
                    'slippage': t.slippage
                })
            pd.DataFrame(trades_data).to_csv(trades_path, index=False)
            print(f"[SAVE] Trades saved to {trades_path}")

        elif output_path.suffix == '.json':
            import json
            output_data = {sym: res.to_dict() for sym, res in results.items()}
            with open(output_path, 'w') as f:
                json.dump(output_data, f, indent=2, default=str)
            print(f"\n[SAVE] Results saved to {output_path}")

    return 0


def run_dashboard(args: argparse.Namespace) -> int:
    """Launch Streamlit dashboard."""
    import subprocess
    import sys

    dashboard_path = Path(__file__).parent / 'dashboard.py'
    cmd = [
        sys.executable, '-m', 'streamlit', 'run',
        str(dashboard_path),
        '--server.port', str(args.port),
        '--server.address', '127.0.0.1',
        '--server.headless', 'true',
        '--browser.gatherUsageStats', 'false'
    ]

    print(f"[LAUNCH] Launching dashboard on port {args.port}...")
    print(f"   Open http://localhost:{args.port} in your browser")
    print("   Press Ctrl+C to stop")

    try:
        return subprocess.run(cmd, check=False).returncode
    except KeyboardInterrupt:
        print("\n[EXIT] Dashboard stopped")
    except FileNotFoundError:
        print("[ERROR] Streamlit not installed. Run: pip install streamlit")
        return 1

    return 0


def main() -> int:
    """Main entry point."""
    args = parse_args()

    if args.dashboard:
        return run_dashboard(args)

    if not args.strategy:
        print("[ERROR] --strategy is required (or use --dashboard)")
        return 1

    try:
        return run_cli_backtest(args)
    except ValueError as error:
        print(f"[ERROR] {error}", file=sys.stderr)
        return 1


if __name__ == '__main__':
    sys.exit(main())