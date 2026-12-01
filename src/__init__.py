"""
Quantitative Trading Backtesting Engine

A comprehensive backtesting framework for quantitative trading strategies.
"""

__version__ = "1.0.0"
__author__ = "Quant Trading Engine"

from .data_loader import DataLoader, load_config
from .strategies import (
    BaseStrategy,
    MovingAverageStrategy,
    RSIStrategy,
    BreakoutStrategy,
    BollingerBandsStrategy,
    create_strategy,
    load_strategies_from_config,
    Signal
)
from .backtest_engine import (
    BacktestEngine,
    BacktestResult,
    Trade,
    Position,
    load_engine_config
)

__all__ = [
    'DataLoader',
    'load_config',
    'BaseStrategy',
    'MovingAverageStrategy',
    'RSIStrategy',
    'BreakoutStrategy',
    'BollingerBandsStrategy',
    'create_strategy',
    'load_strategies_from_config',
    'Signal',
    'BacktestEngine',
    'BacktestResult',
    'Trade',
    'Position',
    'load_engine_config',
]