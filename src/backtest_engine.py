"""
Backtesting Engine Module for Quantitative Trading Backtesting Engine

Handles portfolio simulation, trade execution, and performance metrics calculation.
"""

import numpy as np
import pandas as pd
from typing import Dict, List, Optional, Tuple, Union, Any
from dataclasses import dataclass, field
from datetime import datetime
import logging
import yaml
from copy import deepcopy

logger = logging.getLogger(__name__)


@dataclass
class Trade:
    """Represents a single trade."""
    entry_date: pd.Timestamp
    exit_date: Optional[pd.Timestamp]
    symbol: str
    side: str  # 'LONG' or 'SHORT'
    entry_price: float
    exit_price: Optional[float]
    quantity: float
    commission: float
    slippage: float
    pnl: float = 0.0
    pnl_pct: float = 0.0
    duration_days: int = 0
    is_open: bool = True

    def close(self, exit_date: pd.Timestamp, exit_price: float, commission: float, slippage: float):
        """Close the trade and calculate P&L."""
        self.exit_date = exit_date
        self.exit_price = exit_price
        self.is_open = False
        self.duration_days = (exit_date - self.entry_date).days

        # Calculate P&L
        if self.side == 'LONG':
            gross_pnl = (exit_price - self.entry_price) * self.quantity
        else:
            gross_pnl = (self.entry_price - exit_price) * self.quantity

        total_costs = commission + slippage
        self.pnl = gross_pnl - total_costs
        self.pnl_pct = self.pnl / (self.entry_price * self.quantity) if self.entry_price > 0 else 0


@dataclass
class Position:
    """Represents an open position."""
    symbol: str
    side: str
    quantity: float
    entry_price: float
    entry_date: pd.Timestamp
    stop_loss: Optional[float] = None
    take_profit: Optional[float] = None


@dataclass
class BacktestResult:
    """Container for backtest results."""
    strategy_name: str
    symbol: str
    start_date: pd.Timestamp
    end_date: pd.Timestamp
    initial_capital: float
    final_capital: float
    total_return: float
    total_return_pct: float
    annualized_return: float
    sharpe_ratio: float
    sortino_ratio: float
    max_drawdown: float
    max_drawdown_pct: float
    max_drawdown_duration: int
    win_rate: float
    profit_factor: float
    total_trades: int
    winning_trades: int
    losing_trades: int
    avg_win: float
    avg_loss: float
    avg_trade_duration: float
    equity_curve: pd.Series
    drawdown_curve: pd.Series
    trades: List[Trade]
    monthly_returns: pd.Series
    benchmark_comparison: Optional[Dict] = None

    def to_dict(self) -> Dict:
        """Convert to dictionary for serialization."""
        return {
            'strategy_name': self.strategy_name,
            'symbol': self.symbol,
            'start_date': str(self.start_date),
            'end_date': str(self.end_date),
            'initial_capital': self.initial_capital,
            'final_capital': self.final_capital,
            'total_return': self.total_return,
            'total_return_pct': self.total_return_pct,
            'annualized_return': self.annualized_return,
            'sharpe_ratio': self.sharpe_ratio,
            'sortino_ratio': self.sortino_ratio,
            'max_drawdown': self.max_drawdown,
            'max_drawdown_pct': self.max_drawdown_pct,
            'max_drawdown_duration': self.max_drawdown_duration,
            'win_rate': self.win_rate,
            'profit_factor': self.profit_factor,
            'total_trades': self.total_trades,
            'winning_trades': self.winning_trades,
            'losing_trades': self.losing_trades,
            'avg_win': self.avg_win,
            'avg_loss': self.avg_loss,
            'avg_trade_duration': self.avg_trade_duration,
        }


class BacktestEngine:
    """
    Main backtesting engine for simulating trading strategies.

    Features:
    - Portfolio simulation with position management
    - Transaction costs (commission + slippage)
    - Risk management (stop-loss, take-profit)
    - Comprehensive performance metrics
    """

    def __init__(self, config_path: str = "config.yaml"):
        """Initialize backtest engine with configuration."""
        with open(config_path, 'r') as f:
            self.config = yaml.safe_load(f)

        bt_config = self.config['backtest']
        self.initial_capital = bt_config['initial_capital']
        self.commission_per_trade = bt_config['commission_per_trade']
        self.slippage_bps = bt_config['slippage_bps']
        self.risk_free_rate = bt_config['risk_free_rate']
        self.benchmark_symbol = bt_config['benchmark_symbol']

        # Convert slippage from bps to decimal
        self.slippage_rate = self.slippage_bps / 10000

    def calculate_commission(self, trade_value: float) -> float:
        """Calculate commission for a trade."""
        return trade_value * self.commission_per_trade

    def calculate_slippage(self, trade_value: float) -> float:
        """Calculate slippage cost for a trade."""
        return trade_value * self.slippage_rate

    def run_backtest(
        self,
        data: pd.DataFrame,
        signals: pd.DataFrame,
        symbol: str = "UNKNOWN",
        strategy_name: str = "Strategy",
        initial_capital: Optional[float] = None,
        position_size: float = 1.0,  # Fraction of capital per trade
        max_positions: int = 1,
        allow_short: bool = False
    ) -> BacktestResult:
        """
        Run a complete backtest simulation.

        Args:
            data: OHLCV DataFrame
            signals: DataFrame with 'signal' column (1=buy, -1=sell, 0=hold)
            symbol: Trading symbol
            strategy_name: Strategy name for reporting
            initial_capital: Starting capital (uses config default if None)
            position_size: Fraction of capital to use per position
            max_positions: Maximum concurrent positions
            allow_short: Whether to allow short positions

        Returns:
            BacktestResult with all metrics
        """
        initial_capital = initial_capital or self.initial_capital

        # Align data and signals
        df = data.copy()
        df = df.join(signals[['signal', 'position']], how='left')
        df['signal'] = df['signal'].fillna(0)
        df['position'] = df['position'].fillna(0)

        # Initialize portfolio
        cash = initial_capital
        positions: Dict[str, Position] = {}
        trades: List[Trade] = []
        equity_curve = []
        dates = df.index

        # Track daily equity
        for date in dates:
            row = df.loc[date]
            close_price = row['close']
            signal = row['signal']
            position_change = row['position']

            # Mark-to-market existing positions
            position_value = sum(
                pos.quantity * close_price if pos.side == 'LONG'
                else -pos.quantity * close_price
                for pos in positions.values()
            )
            total_equity = cash + position_value
            equity_curve.append(total_equity)

            # Process signals
            if position_change != 0 and not pd.isna(signal):
                if signal == 1:  # Buy signal
                    if len(positions) < max_positions:
                        # Calculate position size
                        trade_value = total_equity * position_size
                        quantity = trade_value / close_price

                        if quantity > 0 and cash >= trade_value:
                            commission = self.calculate_commission(trade_value)
                            slippage = self.calculate_slippage(trade_value)
                            total_cost = trade_value + commission + slippage

                            if cash >= total_cost:
                                cash -= total_cost
                                positions[symbol] = Position(
                                    symbol=symbol,
                                    side='LONG',
                                    quantity=quantity,
                                    entry_price=close_price,
                                    entry_date=date
                                )

                                # Create trade record
                                trade = Trade(
                                    entry_date=date,
                                    exit_date=None,
                                    symbol=symbol,
                                    side='LONG',
                                    entry_price=close_price,
                                    exit_price=None,
                                    quantity=quantity,
                                    commission=commission,
                                    slippage=slippage,
                                    is_open=True
                                )
                                trades.append(trade)

                elif signal == -1:  # Sell signal
                    if symbol in positions:
                        pos = positions[symbol]
                        trade_value = pos.quantity * close_price
                        commission = self.calculate_commission(trade_value)
                        slippage = self.calculate_slippage(trade_value)
                        cash += trade_value - commission - slippage

                        # Close trade
                        for trade in reversed(trades):
                            if trade.symbol == symbol and trade.is_open:
                                trade.close(date, close_price, commission, slippage)
                                break

                        del positions[symbol]

        # Close any remaining open positions at final price
        final_price = df['close'].iloc[-1]
        final_date = df.index[-1]

        for symbol, pos in list(positions.items()):
            trade_value = pos.quantity * final_price
            commission = self.calculate_commission(trade_value)
            slippage = self.calculate_slippage(trade_value)
            cash += trade_value - commission - slippage

            for trade in reversed(trades):
                if trade.symbol == symbol and trade.is_open:
                    trade.close(final_date, final_price, commission, slippage)
                    break

        # Final equity
        final_equity = cash

        # Build equity curve series
        equity_series = pd.Series(equity_curve, index=dates, name='equity')

        # Calculate metrics
        metrics = self._calculate_metrics(
            equity_series, trades, initial_capital, final_equity, df
        )

        return BacktestResult(
            strategy_name=strategy_name,
            symbol=symbol,
            start_date=df.index[0],
            end_date=df.index[-1],
            initial_capital=initial_capital,
            final_capital=final_equity,
            **metrics,
            equity_curve=equity_series,
            drawdown_curve=self._calculate_drawdown(equity_series),
            trades=trades,
            monthly_returns=self._calculate_monthly_returns(equity_series)
        )

    def _calculate_metrics(
        self,
        equity_curve: pd.Series,
        trades: List[Trade],
        initial_capital: float,
        final_capital: float,
        price_data: pd.DataFrame
    ) -> Dict:
        """Calculate comprehensive performance metrics."""
        # Basic returns
        total_return = final_capital - initial_capital
        total_return_pct = total_return / initial_capital

        # Daily returns
        daily_returns = equity_curve.pct_change().dropna()

        # Annualized return
        n_days = (equity_curve.index[-1] - equity_curve.index[0]).days
        n_years = max(n_days / 365.25, 1/365.25)
        annualized_return = (1 + total_return_pct) ** (1 / n_years) - 1

        # Sharpe Ratio
        if daily_returns.std() > 0:
            excess_returns = daily_returns - self.risk_free_rate / 252
            sharpe_ratio = np.sqrt(252) * excess_returns.mean() / daily_returns.std()
        else:
            sharpe_ratio = 0

        # Sortino Ratio (downside deviation)
        downside_returns = daily_returns[daily_returns < 0]
        if len(downside_returns) > 0 and downside_returns.std() > 0:
            sortino_ratio = np.sqrt(252) * excess_returns.mean() / downside_returns.std()
        else:
            sortino_ratio = 0

        # Maximum Drawdown
        drawdown = self._calculate_drawdown(equity_curve)
        max_drawdown = drawdown.min()
        max_drawdown_pct = max_drawdown / equity_curve.max() if equity_curve.max() > 0 else 0

        # Max drawdown duration
        max_dd_duration = self._max_drawdown_duration(drawdown)

        # Trade statistics
        closed_trades = [t for t in trades if not t.is_open]
        total_trades = len(closed_trades)
        winning_trades = len([t for t in closed_trades if t.pnl > 0])
        losing_trades = len([t for t in closed_trades if t.pnl < 0])

        win_rate = winning_trades / total_trades if total_trades > 0 else 0

        wins = [t.pnl for t in closed_trades if t.pnl > 0]
        losses = [t.pnl for t in closed_trades if t.pnl < 0]

        avg_win = np.mean(wins) if wins else 0
        avg_loss = np.mean(losses) if losses else 0

        gross_profit = sum(wins) if wins else 0
        gross_loss = abs(sum(losses)) if losses else 1
        profit_factor = gross_profit / gross_loss if gross_loss > 0 else float('inf')

        avg_duration = np.mean([t.duration_days for t in closed_trades]) if closed_trades else 0

        return {
            'total_return': total_return,
            'total_return_pct': total_return_pct,
            'annualized_return': annualized_return,
            'sharpe_ratio': sharpe_ratio,
            'sortino_ratio': sortino_ratio,
            'max_drawdown': max_drawdown,
            'max_drawdown_pct': max_drawdown_pct,
            'max_drawdown_duration': max_dd_duration,
            'win_rate': win_rate,
            'profit_factor': profit_factor,
            'total_trades': total_trades,
            'winning_trades': winning_trades,
            'losing_trades': losing_trades,
            'avg_win': avg_win,
            'avg_loss': avg_loss,
            'avg_trade_duration': avg_duration,
        }

    def _calculate_drawdown(self, equity_curve: pd.Series) -> pd.Series:
        """Calculate drawdown series."""
        running_max = equity_curve.expanding().max()
        drawdown = equity_curve - running_max
        return drawdown

    def _max_drawdown_duration(self, drawdown: pd.Series) -> int:
        """Calculate maximum drawdown duration in days."""
        in_drawdown = drawdown < 0
        if not in_drawdown.any():
            return 0

        # Find consecutive drawdown periods
        dd_groups = (in_drawdown != in_drawdown.shift()).cumsum()
        dd_durations = in_drawdown.groupby(dd_groups).sum()
        return int(dd_durations.max())

    def _calculate_monthly_returns(self, equity_curve: pd.Series) -> pd.Series:
        """Calculate monthly returns from equity curve."""
        monthly_equity = equity_curve.resample('ME').last()
        monthly_returns = monthly_equity.pct_change().dropna()
        monthly_returns.index = monthly_returns.index.to_period('M')
        return monthly_returns

    def compare_with_benchmark(
        self,
        result: BacktestResult,
        benchmark_data: pd.DataFrame
    ) -> Dict:
        """
        Compare strategy performance against benchmark.

        Args:
            result: BacktestResult from strategy
            benchmark_data: OHLCV DataFrame for benchmark

        Returns:
            Dictionary with comparison metrics
        """
        # Calculate benchmark returns
        bench_returns = benchmark_data['close'].pct_change().dropna()
        strategy_returns = result.equity_curve.pct_change().dropna()

        # Align dates
        common_dates = strategy_returns.index.intersection(bench_returns.index)
        if len(common_dates) < 2:
            return {}

        strat_aligned = strategy_returns.loc[common_dates]
        bench_aligned = bench_returns.loc[common_dates]

        # Beta and Alpha
        covariance = np.cov(strat_aligned, bench_aligned)[0, 1]
        bench_variance = np.var(bench_aligned)
        beta = covariance / bench_variance if bench_variance > 0 else 0

        strat_annual = (1 + strat_aligned.mean()) ** 252 - 1
        bench_annual = (1 + bench_aligned.mean()) ** 252 - 1
        alpha = strat_annual - (self.risk_free_rate + beta * (bench_annual - self.risk_free_rate))

        # Information Ratio
        active_returns = strat_aligned - bench_aligned
        tracking_error = active_returns.std() * np.sqrt(252)
        information_ratio = (active_returns.mean() * 252) / tracking_error if tracking_error > 0 else 0

        # Correlation
        correlation = np.corrcoef(strat_aligned, bench_aligned)[0, 1]

        # Up/Down capture ratios
        up_months = bench_aligned > 0
        down_months = bench_aligned < 0

        up_capture = (strat_aligned[up_months].mean() / bench_aligned[up_months].mean()) if up_months.any() and bench_aligned[up_months].mean() != 0 else 0
        down_capture = (strat_aligned[down_months].mean() / bench_aligned[down_months].mean()) if down_months.any() and bench_aligned[down_months].mean() != 0 else 0

        return {
            'beta': beta,
            'alpha': alpha,
            'information_ratio': information_ratio,
            'correlation': correlation,
            'up_capture_ratio': up_capture,
            'down_capture_ratio': down_capture,
            'strategy_annual_return': strat_annual,
            'benchmark_annual_return': bench_annual,
            'excess_return': strat_annual - bench_annual,
        }

    def run_multi_symbol_backtest(
        self,
        data_dict: Dict[str, pd.DataFrame],
        signals_dict: Dict[str, pd.DataFrame],
        strategy_name: str = "MultiSymbol",
        **kwargs
    ) -> Dict[str, BacktestResult]:
        """
        Run backtest on multiple symbols.

        Args:
            data_dict: Dictionary of symbol -> OHLCV DataFrame
            signals_dict: Dictionary of symbol -> signals DataFrame
            strategy_name: Base strategy name
            **kwargs: Additional arguments passed to run_backtest

        Returns:
            Dictionary of symbol -> BacktestResult
        """
        results = {}
        for symbol in data_dict:
            if symbol in signals_dict:
                try:
                    result = self.run_backtest(
                        data_dict[symbol],
                        signals_dict[symbol],
                        symbol=symbol,
                        strategy_name=f"{strategy_name}_{symbol}",
                        **kwargs
                    )
                    results[symbol] = result
                except Exception as e:
                    logger.error(f"Backtest failed for {symbol}: {e}")

        return results


def load_engine_config(config_path: str = "config.yaml") -> BacktestEngine:
    """Factory function to create BacktestEngine from config."""
    return BacktestEngine(config_path)


if __name__ == "__main__":
    # Test backtest engine
    import yfinance as yf
    from strategies import MovingAverageStrategy

    logging.basicConfig(level=logging.INFO)

    # Fetch test data
    spy = yf.Ticker("SPY")
    data = spy.history(start="2023-01-01", end="2023-12-31", auto_adjust=True)
    data.columns = [c.lower() for c in data.columns]

    # Generate signals
    ma_strat = MovingAverageStrategy(short_window=20, long_window=50)
    signals = ma_strat.generate_signals(data)

    # Run backtest
    engine = BacktestEngine()
    result = engine.run_backtest(data, signals, symbol="SPY", strategy_name="MA_Crossover")

    print(f"Total Return: {result.total_return_pct:.2%}")
    print(f"Annualized Return: {result.annualized_return:.2%}")
    print(f"Sharpe Ratio: {result.sharpe_ratio:.2f}")
    print(f"Max Drawdown: {result.max_drawdown_pct:.2%}")
    print(f"Win Rate: {result.win_rate:.2%}")
    print(f"Total Trades: {result.total_trades}")
    print(f"Profit Factor: {result.profit_factor:.2f}")

    # Test benchmark comparison
    bench_data = spy.history(start="2023-01-01", end="2023-12-31", auto_adjust=True)
    bench_data.columns = [c.lower() for c in bench_data.columns]
    comparison = engine.compare_with_benchmark(result, bench_data)
    print(f"\nBenchmark Comparison:")
    print(f"  Alpha: {comparison['alpha']:.2%}")
    print(f"  Beta: {comparison['beta']:.2f}")
    print(f"  Correlation: {comparison['correlation']:.2f}")
    print(f"  Info Ratio: {comparison['information_ratio']:.2f}")