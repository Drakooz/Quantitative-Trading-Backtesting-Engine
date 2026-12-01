#!/usr/bin/env python
"""
Simple launcher script for the Quantitative Trading Backtesting Engine.
Run this to quickly start the dashboard or run a backtest.
"""

import sys
import subprocess
from pathlib import Path


def print_banner():
    print("""
+==============================================================================+
|       QUANTITATIVE TRADING BACKTESTING ENGINE                               |
|                                                                            |
|   A comprehensive backtesting framework for quantitative strategies        |
+==============================================================================+
    """)


def print_menu():
    print("""
Available commands:
  1. dashboard     - Launch interactive Streamlit dashboard
  2. backtest      - Run a backtest from command line
  3. test          - Run unit tests
  4. install       - Install/update dependencies
  5. help          - Show this help message
    """)


def run_dashboard(port=8501):
    """Launch the Streamlit dashboard."""
    dashboard_path = Path(__file__).parent / "src" / "dashboard.py"
    cmd = [sys.executable, "-m", "streamlit", "run", str(dashboard_path),
           "--server.port", str(port), "--server.headless", "true"]
    print(f"[LAUNCH] Launching dashboard on http://localhost:{port}")
    print("   Press Ctrl+C to stop\n")
    try:
        subprocess.run(cmd)
    except KeyboardInterrupt:
        print("\n[EXIT] Dashboard stopped")


def run_cli_backtest(args):
    """Run CLI backtest."""
    cli_path = Path(__file__).parent / "src" / "cli.py"
    cmd = [sys.executable, str(cli_path)] + args
    subprocess.run(cmd)


def run_tests():
    """Run unit tests."""
    test_path = Path(__file__).parent / "tests"
    cmd = [sys.executable, "-m", "pytest", str(test_path), "-v"]
    subprocess.run(cmd)


def install_deps():
    """Install dependencies."""
    req_path = Path(__file__).parent / "requirements.txt"
    cmd = [sys.executable, "-m", "pip", "install", "-r", str(req_path), "--upgrade"]
    subprocess.run(cmd)


def main():
    print_banner()

    if len(sys.argv) < 2:
        print_menu()
        choice = input("Enter command (1-5): ").strip().lower()
    else:
        choice = sys.argv[1].lower()

    # Map numeric choices to commands
    choice_map = {
        '1': 'dashboard',
        '2': 'backtest',
        '3': 'test',
        '4': 'install',
        '5': 'help',
        'dashboard': 'dashboard',
        'backtest': 'backtest',
        'test': 'test',
        'install': 'install',
        'help': 'help',
    }

    command = choice_map.get(choice)

    if command == 'dashboard':
        port = 8501
        if len(sys.argv) > 2 and sys.argv[2].isdigit():
            port = int(sys.argv[2])
        run_dashboard(port)

    elif command == 'backtest':
        # Pass remaining args to CLI
        cli_args = sys.argv[2:] if len(sys.argv) > 2 else ['--help']
        run_cli_backtest(cli_args)

    elif command == 'test':
        run_tests()

    elif command == 'install':
        install_deps()

    elif command == 'help':
        print_menu()
        print("""
CLI Backtest Examples:
  python run_backtest.py backtest --symbol SPY --strategy moving_average
  python run_backtest.py backtest --symbols AAPL,MSFT --strategy rsi --compare-benchmark
  python run_backtest.py backtest --symbol BTC-USD --strategy breakout --params '{"lookback_period": 20}'

Dashboard:
  python run_backtest.py dashboard
  python run_backtest.py dashboard 8502  # Custom port

Tests:
  python run_backtest.py test

Install:
  python run_backtest.py install
        """)

    else:
        print(f"[ERROR] Unknown command: {choice}")
        print_menu()
        sys.exit(1)


if __name__ == "__main__":
    main()