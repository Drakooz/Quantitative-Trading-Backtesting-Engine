"""
Trading Strategies Module for Quantitative Trading Backtesting Engine

Implements Moving Average Crossover, RSI Mean Reversion, and Breakout strategies.
"""

import numpy as np
import pandas as pd
from typing import Dict, List, Optional, Tuple, Union
from abc import ABC, abstractmethod
import logging
from dataclasses import dataclass
import yaml

logger = logging.getLogger(__name__)


@dataclass
class Signal:
    """Trading signal representation."""
    date: pd.Timestamp
    symbol: str
    action: str  # 'BUY', 'SELL', 'HOLD'
    price: float
    quantity: float = 0.0
    strategy: str = ""
    metadata: Dict = None

    def __post_init__(self):
        if self.metadata is None:
            self.metadata = {}


class BaseStrategy(ABC):
    """Abstract base class for trading strategies."""

    def __init__(self, name: str, params: Dict = None):
        self.name = name
        self.params = params or {}

    @abstractmethod
    def generate_signals(self, data: pd.DataFrame) -> pd.DataFrame:
        """
        Generate trading signals from price data.

        Args:
            data: DataFrame with OHLCV columns

        Returns:
            DataFrame with signals column (-1, 0, 1 for sell, hold, buy)
        """
        pass

    def _validate_data(self, data: pd.DataFrame) -> bool:
        """Validate that data has required columns."""
        required = ['open', 'high', 'low', 'close', 'volume']
        return all(col in data.columns for col in required)


class MovingAverageStrategy(BaseStrategy):
    """
    Moving Average Crossover Strategy.

    Generates buy signals when short MA crosses above long MA,
    sell signals when short MA crosses below long MA.
    """

    def __init__(
        self,
        short_window: int = 20,
        long_window: int = 50,
        ma_type: str = "SMA",
        type: str = None,  # Alias for ma_type for config compatibility
        name: str = "MovingAverage"
    ):
        # Support both 'ma_type' and 'type' parameter names
        if type is not None:
            ma_type = type
        super().__init__(name, {
            'short_window': short_window,
            'long_window': long_window,
            'ma_type': ma_type
        })
        self.short_window = short_window
        self.long_window = long_window
        self.ma_type = ma_type.upper()

    def _calculate_ma(self, series: pd.Series, window: int) -> pd.Series:
        """Calculate moving average based on type."""
        if self.ma_type == "EMA":
            return series.ewm(span=window, adjust=False).mean()
        else:  # SMA
            return series.rolling(window=window, min_periods=1).mean()

    def generate_signals(self, data: pd.DataFrame) -> pd.DataFrame:
        """Generate MA crossover signals."""
        if not self._validate_data(data):
            raise ValueError("Data must contain OHLCV columns")

        df = data.copy()
        close = df['close']

        # Calculate moving averages
        df['ma_short'] = self._calculate_ma(close, self.short_window)
        df['ma_long'] = self._calculate_ma(close, self.long_window)

        # Generate signals
        df['signal'] = 0
        df.loc[df['ma_short'] > df['ma_long'], 'signal'] = 1   # Buy
        df.loc[df['ma_short'] < df['ma_long'], 'signal'] = -1  # Sell

        # Calculate position changes (entry/exit points)
        df['position'] = df['signal'].diff()

        # Metadata
        df['strategy'] = self.name
        df['ma_short_val'] = df['ma_short']
        df['ma_long_val'] = df['ma_long']

        return df


class RSIStrategy(BaseStrategy):
    """
    RSI Mean Reversion Strategy.

    Buy when RSI crosses below oversold level (default 30),
    Sell when RSI crosses above overbought level (default 70).
    Exit positions when RSI returns to neutral zone.
    """

    def __init__(
        self,
        period: int = 14,
        oversold: float = 30,
        overbought: float = 70,
        exit_oversold: float = 40,
        exit_overbought: float = 60,
        name: str = "RSI"
    ):
        super().__init__(name, {
            'period': period,
            'oversold': oversold,
            'overbought': overbought,
            'exit_oversold': exit_oversold,
            'exit_overbought': exit_overbought
        })
        self.period = period
        self.oversold = oversold
        self.overbought = overbought
        self.exit_oversold = exit_oversold
        self.exit_overbought = exit_overbought

    def _calculate_rsi(self, close: pd.Series) -> pd.Series:
        """Calculate RSI using Wilder's smoothing method."""
        delta = close.diff()
        gain = delta.where(delta > 0, 0)
        loss = -delta.where(delta < 0, 0)

        # Wilder's smoothing (used in original RSI)
        avg_gain = gain.ewm(alpha=1/self.period, adjust=False).mean()
        avg_loss = loss.ewm(alpha=1/self.period, adjust=False).mean()

        rs = avg_gain / avg_loss
        rsi = 100 - (100 / (1 + rs))
        return rsi

    def generate_signals(self, data: pd.DataFrame) -> pd.DataFrame:
        """Generate RSI mean reversion signals."""
        if not self._validate_data(data):
            raise ValueError("Data must contain OHLCV columns")

        df = data.copy()
        close = df['close']

        # Calculate RSI
        df['rsi'] = self._calculate_rsi(close)

        # Initialize signals
        df['signal'] = 0
        df['position'] = 0

        # Track position state
        in_long = False

        for i in range(1, len(df)):
            rsi_prev = df['rsi'].iloc[i-1]
            rsi_curr = df['rsi'].iloc[i]

            if pd.isna(rsi_curr) or pd.isna(rsi_prev):
                continue

            # Entry signals
            if not in_long:
                # Buy when RSI crosses below oversold
                if rsi_prev > self.oversold and rsi_curr <= self.oversold:
                    df.iloc[i, df.columns.get_loc('signal')] = 1
                    in_long = True
            else:
                # Exit long when RSI crosses above exit_oversold
                if rsi_prev < self.exit_oversold and rsi_curr >= self.exit_oversold:
                    df.iloc[i, df.columns.get_loc('signal')] = -1
                    in_long = False

        df['position'] = df['signal'].diff()
        df['strategy'] = self.name

        return df


class BreakoutStrategy(BaseStrategy):
    """
    Breakout Strategy (Donchian Channel / Volatility Breakout).

    Buy when price breaks above recent high + threshold,
    Sell when price breaks below recent low - threshold.
    Includes stop-loss and take-profit.
    """

    def __init__(
        self,
        lookback_period: int = 20,
        breakout_threshold: float = 0.02,
        stop_loss_pct: float = 0.05,
        take_profit_pct: float = 0.10,
        name: str = "Breakout"
    ):
        super().__init__(name, {
            'lookback_period': lookback_period,
            'breakout_threshold': breakout_threshold,
            'stop_loss_pct': stop_loss_pct,
            'take_profit_pct': take_profit_pct
        })
        self.lookback_period = lookback_period
        self.breakout_threshold = breakout_threshold
        self.stop_loss_pct = stop_loss_pct
        self.take_profit_pct = take_profit_pct

    def generate_signals(self, data: pd.DataFrame) -> pd.DataFrame:
        """Generate breakout signals with stop-loss and take-profit."""
        if not self._validate_data(data):
            raise ValueError("Data must contain OHLCV columns")

        df = data.copy()

        # Calculate rolling high/low
        df['rolling_high'] = df['high'].rolling(window=self.lookback_period, min_periods=1).max()
        df['rolling_low'] = df['low'].rolling(window=self.lookback_period, min_periods=1).min()

        # Breakout levels with threshold
        df['buy_level'] = df['rolling_high'] * (1 + self.breakout_threshold)
        df['sell_level'] = df['rolling_low'] * (1 - self.breakout_threshold)

        # Initialize signals
        df['signal'] = 0
        df['position'] = 0

        # Track position state
        in_long = False
        entry_price = 0.0

        for i in range(1, len(df)):
            high = df['high'].iloc[i]
            low = df['low'].iloc[i]
            close = df['close'].iloc[i]
            buy_level = df['buy_level'].iloc[i-1]  # Use previous day's level
            sell_level = df['sell_level'].iloc[i-1]

            if pd.isna(buy_level) or pd.isna(sell_level):
                continue

            if not in_long:
                # Buy breakout: price exceeds buy_level
                if high >= buy_level:
                    df.iloc[i, df.columns.get_loc('signal')] = 1
                    in_long = True
                    entry_price = max(buy_level, df['open'].iloc[i])  # Approximate fill
            else:
                # Check stop-loss
                stop_price = entry_price * (1 - self.stop_loss_pct)
                if low <= stop_price:
                    df.iloc[i, df.columns.get_loc('signal')] = -1
                    in_long = False
                    continue

                # Check take-profit
                target_price = entry_price * (1 + self.take_profit_pct)
                if high >= target_price:
                    df.iloc[i, df.columns.get_loc('signal')] = -1
                    in_long = False
                    continue

                # Optional: Exit on breakdown below rolling low
                if low <= sell_level:
                    df.iloc[i, df.columns.get_loc('signal')] = -1
                    in_long = False

        df['position'] = df['signal'].diff()
        df['strategy'] = self.name
        df['entry_price'] = entry_price if in_long else 0

        return df


class BollingerBandsStrategy(BaseStrategy):
    """
    Bollinger Bands Mean Reversion Strategy.

    Buy when price touches lower band, sell when price touches upper band.
    """

    def __init__(
        self,
        period: int = 20,
        std_dev: float = 2.0,
        name: str = "BollingerBands"
    ):
        super().__init__(name, {'period': period, 'std_dev': std_dev})
        self.period = period
        self.std_dev = std_dev

    def generate_signals(self, data: pd.DataFrame) -> pd.DataFrame:
        """Generate Bollinger Bands signals."""
        if not self._validate_data(data):
            raise ValueError("Data must contain OHLCV columns")

        df = data.copy()
        close = df['close']

        # Calculate Bollinger Bands
        df['bb_middle'] = close.rolling(window=self.period, min_periods=1).mean()
        df['bb_std'] = close.rolling(window=self.period, min_periods=1).std()
        df['bb_upper'] = df['bb_middle'] + self.std_dev * df['bb_std']
        df['bb_lower'] = df['bb_middle'] - self.std_dev * df['bb_std']

        # Signals
        df['signal'] = 0
        df.loc[df['close'] <= df['bb_lower'], 'signal'] = 1   # Buy at lower band
        df.loc[df['close'] >= df['bb_upper'], 'signal'] = -1  # Sell at upper band

        df['position'] = df['signal'].diff()
        df['strategy'] = self.name

        return df


def create_strategy(strategy_name: str, config: Dict = None) -> BaseStrategy:
    """
    Factory function to create strategy instances.

    Args:
        strategy_name: Name of strategy ('moving_average', 'rsi', 'breakout', 'bollinger')
        config: Strategy parameters from config file

    Returns:
        Strategy instance
    """
    config = config or {}

    strategies = {
        'moving_average': MovingAverageStrategy,
        'ma': MovingAverageStrategy,
        'rsi': RSIStrategy,
        'breakout': BreakoutStrategy,
        'bollinger': BollingerBandsStrategy,
        'bb': BollingerBandsStrategy,
    }

    strategy_class = strategies.get(strategy_name.lower())
    if not strategy_class:
        raise ValueError(f"Unknown strategy: {strategy_name}")

    return strategy_class(**config)


def load_strategies_from_config(config_path: str = "config.yaml") -> Dict[str, BaseStrategy]:
    """Load all strategies from configuration file."""
    with open(config_path, 'r') as f:
        config = yaml.safe_load(f)

    strategies = {}
    for name, params in config.get('strategies', {}).items():
        strategies[name] = create_strategy(name, params)

    return strategies


if __name__ == "__main__":
    # Test strategies
    import yfinance as yf

    # Fetch test data
    spy = yf.Ticker("SPY")
    data = spy.history(start="2023-01-01", end="2023-12-31", auto_adjust=True)
    data.columns = [c.lower() for c in data.columns]

    print("Testing Moving Average Strategy...")
    ma_strat = MovingAverageStrategy(short_window=20, long_window=50)
    ma_signals = ma_strat.generate_signals(data)
    print(f"Buy signals: {(ma_signals['position'] == 2).sum()}")
    print(f"Sell signals: {(ma_signals['position'] == -2).sum()}")

    print("\nTesting RSI Strategy...")
    rsi_strat = RSIStrategy(period=14, oversold=30, overbought=70)
    rsi_signals = rsi_strat.generate_signals(data)
    print(f"Buy signals: {(rsi_signals['position'] == 2).sum()}")
    print(f"Sell signals: {(rsi_signals['position'] == -2).sum()}")

    print("\nTesting Breakout Strategy...")
    breakout_strat = BreakoutStrategy(lookback_period=20, breakout_threshold=0.02)
    breakout_signals = breakout_strat.generate_signals(data)
    print(f"Buy signals: {(breakout_signals['position'] == 2).sum()}")
    print(f"Sell signals: {(breakout_signals['position'] == -2).sum()}")

    print("\nAll strategies tested successfully!")