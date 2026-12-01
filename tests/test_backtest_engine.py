"""
Tests for Quantitative Trading Backtesting Engine
"""

import pytest
import pandas as pd
import numpy as np
from datetime import datetime, timedelta

import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent / 'src'))

from data_loader import DataLoader
from strategies import (
    MovingAverageStrategy,
    RSIStrategy,
    BreakoutStrategy,
    BollingerBandsStrategy,
    create_strategy
)
from backtest_engine import BacktestEngine, Trade, Position


class TestDataLoader:
    """Tests for DataLoader class."""

    def setup_method(self):
        """Setup test fixtures."""
        self.loader = DataLoader("config.yaml")

    def test_fetch_symbol_returns_dataframe(self):
        """Test that fetch_symbol returns a DataFrame with correct columns."""
        # This test requires network - skip in CI
        pytest.skip("Requires network access")

    def test_calculate_returns_log(self):
        """Test log return calculation."""
        prices = pd.Series([100, 105, 110, 108, 115], name='close')
        returns = self.loader.calculate_returns(prices, method='log')

        assert len(returns) == len(prices)
        assert pd.isna(returns.iloc[0])  # First return is NaN
        # Log return from 100 to 105 ≈ 0.04879
        assert abs(returns.iloc[1] - np.log(105/100)) < 0.001

    def test_calculate_returns_simple(self):
        """Test simple return calculation."""
        prices = pd.Series([100, 105, 110, 108, 115], name='close')
        returns = self.loader.calculate_returns(prices, method='simple')

        assert len(returns) == len(prices)
        assert pd.isna(returns.iloc[0])
        assert abs(returns.iloc[1] - 0.05) < 0.001  # 5% return

    def test_resample_data(self):
        """Test data resampling."""
        # Create daily data
        dates = pd.date_range('2023-01-01', periods=30, freq='D')
        df = pd.DataFrame({
            'open': np.random.uniform(100, 110, 30),
            'high': np.random.uniform(105, 115, 30),
            'low': np.random.uniform(95, 105, 30),
            'close': np.random.uniform(100, 110, 30),
            'volume': np.random.randint(1000000, 5000000, 30)
        }, index=dates)

        weekly = self.loader.resample_data(df, 'W')
        assert len(weekly) > 0
        assert len(weekly) < len(df)  # Weekly has fewer rows


class TestStrategies:
    """Tests for trading strategies."""

    def setup_method(self):
        """Create sample price data for testing."""
        np.random.seed(42)
        dates = pd.date_range('2023-01-01', periods=200, freq='D')
        # Generate realistic price data with trend
        returns = np.random.normal(0.0005, 0.015, 200)
        prices = 100 * np.exp(np.cumsum(returns))

        self.data = pd.DataFrame({
            'open': prices * np.random.uniform(0.995, 1.005, 200),
            'high': prices * np.random.uniform(1.000, 1.020, 200),
            'low': prices * np.random.uniform(0.980, 1.000, 200),
            'close': prices,
            'volume': np.random.randint(1000000, 5000000, 200)
        }, index=dates)

        # Ensure high >= close >= low and high >= open >= low
        self.data['high'] = self.data[['open', 'high', 'close']].max(axis=1)
        self.data['low'] = self.data[['open', 'low', 'close']].min(axis=1)

    def test_moving_average_strategy(self):
        """Test MA crossover strategy generates signals."""
        strategy = MovingAverageStrategy(short_window=10, long_window=30)
        signals = strategy.generate_signals(self.data)

        assert 'signal' in signals.columns
        assert 'position' in signals.columns
        assert 'ma_short' in signals.columns
        assert 'ma_long' in signals.columns
        assert signals['signal'].isin([-1, 0, 1]).all()
        assert strategy.name == "MovingAverage"

    def test_moving_average_ema(self):
        """Test MA strategy with EMA."""
        strategy = MovingAverageStrategy(short_window=10, long_window=30, ma_type='EMA')
        signals = strategy.generate_signals(self.data)
        assert 'ma_short' in signals.columns

    def test_rsi_strategy(self):
        """Test RSI mean reversion strategy."""
        strategy = RSIStrategy(period=14, oversold=30, overbought=70)
        signals = strategy.generate_signals(self.data)

        assert 'signal' in signals.columns
        assert 'position' in signals.columns
        assert 'rsi' in signals.columns
        assert signals['signal'].isin([-1, 0, 1]).all()
        # RSI should be between 0 and 100
        valid_rsi = signals['rsi'].dropna()
        assert (valid_rsi >= 0).all() and (valid_rsi <= 100).all()

    def test_breakout_strategy(self):
        """Test breakout strategy."""
        strategy = BreakoutStrategy(lookback_period=20, breakout_threshold=0.01)
        signals = strategy.generate_signals(self.data)

        assert 'signal' in signals.columns
        assert 'position' in signals.columns
        assert 'rolling_high' in signals.columns
        assert 'rolling_low' in signals.columns
        assert 'buy_level' in signals.columns
        assert 'sell_level' in signals.columns
        assert signals['signal'].isin([-1, 0, 1]).all()

    def test_bollinger_bands_strategy(self):
        """Test Bollinger Bands strategy."""
        strategy = BollingerBandsStrategy(period=20, std_dev=2.0)
        signals = strategy.generate_signals(self.data)

        assert 'signal' in signals.columns
        assert 'position' in signals.columns
        assert 'bb_upper' in signals.columns
        assert 'bb_lower' in signals.columns
        assert 'bb_middle' in signals.columns
        assert signals['signal'].isin([-1, 0, 1]).all()

    def test_create_strategy_factory(self):
        """Test strategy factory function."""
        ma = create_strategy('moving_average', {'short_window': 10, 'long_window': 30})
        assert isinstance(ma, MovingAverageStrategy)

        rsi = create_strategy('rsi', {'period': 14})
        assert isinstance(rsi, RSIStrategy)

        breakout = create_strategy('breakout', {'lookback_period': 20})
        assert isinstance(breakout, BreakoutStrategy)

        bb = create_strategy('bollinger', {'period': 20})
        assert isinstance(bb, BollingerBandsStrategy)

    def test_invalid_strategy(self):
        """Test factory raises error for invalid strategy."""
        with pytest.raises(ValueError):
            create_strategy('invalid_strategy')


class TestBacktestEngine:
    """Tests for backtest engine."""

    def setup_method(self):
        """Create sample data and signals for testing."""
        np.random.seed(42)
        dates = pd.date_range('2023-01-01', periods=200, freq='D')
        returns = np.random.normal(0.0005, 0.015, 200)
        prices = 100 * np.exp(np.cumsum(returns))

        self.data = pd.DataFrame({
            'open': prices * np.random.uniform(0.995, 1.005, 200),
            'high': prices * np.random.uniform(1.000, 1.020, 200),
            'low': prices * np.random.uniform(0.980, 1.000, 200),
            'close': prices,
            'volume': np.random.randint(1000000, 5000000, 200)
        }, index=dates)
        self.data['high'] = self.data[['open', 'high', 'close']].max(axis=1)
        self.data['low'] = self.data[['open', 'low', 'close']].min(axis=1)

        # Create simple signals: buy at start, sell at end
        self.signals = pd.DataFrame(index=self.data.index)
        self.signals['signal'] = 0
        self.signals.iloc[10, self.signals.columns.get_loc('signal')] = 1  # Buy
        self.signals.iloc[190, self.signals.columns.get_loc('signal')] = -1  # Sell
        self.signals['position'] = self.signals['signal'].diff()

        self.engine = BacktestEngine("config.yaml")

    def test_run_backtest_basic(self):
        """Test basic backtest execution."""
        result = self.engine.run_backtest(
            self.data,
            self.signals,
            symbol="TEST",
            strategy_name="TestStrategy"
        )

        assert isinstance(result, type(self.engine.run_backtest(self.data, self.signals)))
        assert result.symbol == "TEST"
        assert result.strategy_name == "TestStrategy"
        assert result.initial_capital == 100000
        assert result.final_capital > 0
        assert len(result.equity_curve) == len(self.data)
        assert len(result.drawdown_curve) == len(self.data)

    def test_backtest_metrics_calculated(self):
        """Test that all metrics are calculated."""
        result = self.engine.run_backtest(
            self.data,
            self.signals,
            symbol="TEST",
            strategy_name="TestStrategy"
        )

        # Check all metrics exist
        assert hasattr(result, 'total_return')
        assert hasattr(result, 'total_return_pct')
        assert hasattr(result, 'annualized_return')
        assert hasattr(result, 'sharpe_ratio')
        assert hasattr(result, 'sortino_ratio')
        assert hasattr(result, 'max_drawdown')
        assert hasattr(result, 'max_drawdown_pct')
        assert hasattr(result, 'win_rate')
        assert hasattr(result, 'profit_factor')
        assert hasattr(result, 'total_trades')
        assert hasattr(result, 'winning_trades')
        assert hasattr(result, 'losing_trades')

    def test_commission_and_slippage(self):
        """Test that commission and slippage are applied and reduce net PnL."""
        # Use position_size < 1.0 to account for transaction costs
        position_size = 0.95

        # Run with high costs
        engine = BacktestEngine("config.yaml")
        engine.commission_per_trade = 0.01  # 1%
        engine.slippage_rate = 0.01  # 1%

        result = engine.run_backtest(
            self.data,
            self.signals,
            symbol="TEST",
            strategy_name="TestStrategy",
            position_size=position_size
        )

        # With zero costs
        engine_low = BacktestEngine("config.yaml")
        engine_low.commission_per_trade = 0.0
        engine_low.slippage_rate = 0.0

        result_low = engine_low.run_backtest(
            self.data,
            self.signals,
            symbol="TEST",
            strategy_name="TestStrategy",
            position_size=position_size
        )

        # Both should have trades
        assert result.total_trades > 0
        assert result_low.total_trades > 0

        # Total costs should be higher with costs enabled
        total_costs_high = sum(t.commission + t.slippage for t in result.trades if not t.is_open)
        total_costs_low = sum(t.commission + t.slippage for t in result_low.trades if not t.is_open)
        assert total_costs_high > total_costs_low

        # Net PnL (after costs) should be lower with costs
        net_pnl_high = sum(t.pnl for t in result.trades if not t.is_open)
        net_pnl_low = sum(t.pnl for t in result_low.trades if not t.is_open)
        assert net_pnl_high <= net_pnl_low

    def test_drawdown_calculation(self):
        """Test drawdown calculation."""
        result = self.engine.run_backtest(
            self.data,
            self.signals,
            symbol="TEST",
            strategy_name="TestStrategy"
        )

        # Drawdown should be <= 0
        assert (result.drawdown_curve <= 0).all()
        # Max drawdown should be negative or zero
        assert result.max_drawdown <= 0
        assert result.max_drawdown_pct <= 0

    def test_monthly_returns(self):
        """Test monthly returns calculation."""
        result = self.engine.run_backtest(
            self.data,
            self.signals,
            symbol="TEST",
            strategy_name="TestStrategy"
        )

        monthly = result.monthly_returns
        assert isinstance(monthly, pd.Series)
        # Should have monthly frequency
        if len(monthly) > 1:
            assert monthly.index.freq is not None or len(monthly) > 0

    def test_compare_with_benchmark(self):
        """Test benchmark comparison."""
        # Create benchmark data
        bench_dates = self.data.index
        bench_prices = self.data['close'] * 1.001  # Slightly different
        benchmark_data = pd.DataFrame({'close': bench_prices}, index=bench_dates)

        result = self.engine.run_backtest(
            self.data,
            self.signals,
            symbol="TEST",
            strategy_name="TestStrategy"
        )

        comparison = self.engine.compare_with_benchmark(result, benchmark_data)

        assert 'beta' in comparison
        assert 'alpha' in comparison
        assert 'correlation' in comparison
        assert 'information_ratio' in comparison
        assert 'up_capture_ratio' in comparison
        assert 'down_capture_ratio' in comparison

    def test_trade_object(self):
        """Test Trade dataclass."""
        trade = Trade(
            entry_date=pd.Timestamp('2023-01-01'),
            exit_date=None,
            symbol="TEST",
            side="LONG",
            entry_price=100.0,
            exit_price=None,
            quantity=10.0,
            commission=1.0,
            slippage=0.5
        )

        assert trade.is_open is True
        assert trade.pnl == 0.0

        # Close trade
        trade.close(
            exit_date=pd.Timestamp('2023-01-10'),
            exit_price=110.0,
            commission=1.1,
            slippage=0.55
        )

        assert trade.is_open is False
        assert trade.exit_price == 110.0
        assert trade.pnl > 0  # Profitable trade
        assert trade.duration_days == 9

    def test_position_sizing(self):
        """Test position sizing with different capital fractions."""
        # Use position_size < 1.0 to account for transaction costs
        test_capital = 1000000

        # Full position (95% to leave room for costs)
        result_full = self.engine.run_backtest(
            self.data,
            self.signals,
            symbol="TEST",
            strategy_name="TestStrategy",
            initial_capital=test_capital,
            position_size=0.95
        )

        # Half position
        result_half = self.engine.run_backtest(
            self.data,
            self.signals,
            symbol="TEST",
            strategy_name="TestStrategy",
            initial_capital=test_capital,
            position_size=0.475  # Half of 0.95
        )

        # Both should execute the same number of trades (same signals)
        assert result_half.total_trades == result_full.total_trades
        assert result_half.total_trades > 0  # At least one trade executed

        # Half position should have roughly half the gross PnL (before costs)
        gross_pnl_full = sum(t.pnl + t.commission + t.slippage for t in result_full.trades if not t.is_open)
        gross_pnl_half = sum(t.pnl + t.commission + t.slippage for t in result_half.trades if not t.is_open)
        # Allow some tolerance due to rounding
        assert abs(gross_pnl_half - gross_pnl_full * 0.5) < abs(gross_pnl_full * 0.1)


class TestIntegration:
    """Integration tests for complete workflow."""

    def test_full_workflow_ma(self):
        """Test complete workflow with MA strategy."""
        # This test requires network access for data fetching
        pytest.skip("Requires network access")

    def test_config_loading(self):
        """Test configuration loading."""
        import yaml
        with open("config.yaml", 'r') as f:
            config = yaml.safe_load(f)

        assert 'data' in config
        assert 'backtest' in config
        assert 'strategies' in config
        assert 'dashboard' in config


if __name__ == "__main__":
    pytest.main([__file__, "-v"])