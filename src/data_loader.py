"""
Data Loader Module for Quantitative Trading Backtesting Engine

Handles fetching, caching, and preprocessing of historical stock and cryptocurrency data.
"""

import os
import yaml
import pandas as pd
import numpy as np
import yfinance as yf
from datetime import datetime, timedelta
from typing import Dict, List, Optional, Union, Tuple
from pathlib import Path
import logging
from tqdm import tqdm
import warnings

warnings.filterwarnings('ignore', category=FutureWarning)

logger = logging.getLogger(__name__)


class DataLoader:
    """Handles loading and caching of financial market data."""

    def __init__(self, config_path: str = "config.yaml"):
        """Initialize DataLoader with configuration."""
        with open(config_path, 'r') as f:
            self.config = yaml.safe_load(f)

        self.cache_dir = Path(self.config['data']['cache_dir'])
        self.cache_dir.mkdir(parents=True, exist_ok=True)

        self.default_start = self.config['data']['default_start_date']
        self.default_end = self.config['data']['default_end_date']

    def _get_cache_path(self, symbol: str, start: str, end: str, interval: str = "1d") -> Path:
        """Generate cache file path for a symbol."""
        safe_symbol = symbol.replace("/", "_").replace("-", "_")
        return self.cache_dir / f"{safe_symbol}_{start}_{end}_{interval}.parquet"

    def _is_cache_valid(self, cache_path: Path, max_age_hours: int = 24) -> bool:
        """Check if cache file exists and is recent enough."""
        if not cache_path.exists():
            return False
        file_age = datetime.now() - datetime.fromtimestamp(cache_path.stat().st_mtime)
        return file_age < timedelta(hours=max_age_hours)

    def fetch_symbol(
        self,
        symbol: str,
        start: Optional[str] = None,
        end: Optional[str] = None,
        interval: str = "1d",
        use_cache: bool = True,
        force_refresh: bool = False
    ) -> pd.DataFrame:
        """
        Fetch historical data for a single symbol.

        Args:
            symbol: Ticker symbol (e.g., 'AAPL', 'BTC-USD', 'SPY')
            start: Start date in YYYY-MM-DD format
            end: End date in YYYY-MM-DD format
            interval: Data interval ('1d', '1h', '15m', etc.)
            use_cache: Whether to use cached data
            force_refresh: Force re-download even if cache exists

        Returns:
            DataFrame with OHLCV data
        """
        start = start or self.default_start
        end = end or self.default_end

        cache_path = self._get_cache_path(symbol, start, end, interval)

        if use_cache and not force_refresh and self._is_cache_valid(cache_path):
            logger.info(f"Loading {symbol} from cache")
            df = pd.read_parquet(cache_path)
            return df

        logger.info(f"Fetching {symbol} from yfinance...")
        try:
            ticker = yf.Ticker(symbol)
            df = ticker.history(start=start, end=end, interval=interval, auto_adjust=True)

            if df.empty:
                logger.warning(f"No data returned for {symbol}")
                return pd.DataFrame()

            # Standardize column names
            df.columns = [col.lower() for col in df.columns]
            df = df[['open', 'high', 'low', 'close', 'volume']].copy()
            df.index.name = 'date'

            # Ensure proper sorting
            df = df.sort_index()

            # Save to cache
            if use_cache:
                df.to_parquet(cache_path)
                logger.info(f"Cached {symbol} to {cache_path}")

            return df

        except Exception as e:
            logger.error(f"Error fetching {symbol}: {e}")
            return pd.DataFrame()

    def fetch_multiple(
        self,
        symbols: List[str],
        start: Optional[str] = None,
        end: Optional[str] = None,
        interval: str = "1d",
        use_cache: bool = True,
        show_progress: bool = True
    ) -> Dict[str, pd.DataFrame]:
        """
        Fetch data for multiple symbols.

        Args:
            symbols: List of ticker symbols
            start: Start date
            end: End date
            interval: Data interval
            use_cache: Whether to use cache
            show_progress: Show progress bar

        Returns:
            Dictionary mapping symbols to DataFrames
        """
        results = {}
        iterator = tqdm(symbols, desc="Fetching symbols") if show_progress else symbols

        for symbol in iterator:
            df = self.fetch_symbol(symbol, start, end, interval, use_cache)
            if not df.empty:
                results[symbol] = df
            else:
                logger.warning(f"Skipping {symbol} - no data available")

        return results

    def fetch_crypto(self, symbols: Optional[List[str]] = None, **kwargs) -> Dict[str, pd.DataFrame]:
        """Fetch cryptocurrency data using configured symbols."""
        symbols = symbols or self.config['data']['crypto_symbols']
        return self.fetch_multiple(symbols, **kwargs)

    def fetch_stocks(self, symbols: Optional[List[str]] = None, **kwargs) -> Dict[str, pd.DataFrame]:
        """Fetch stock data using configured symbols."""
        symbols = symbols or self.config['data']['stock_symbols']
        return self.fetch_multiple(symbols, **kwargs)

    def get_benchmark(self, symbol: Optional[str] = None, **kwargs) -> pd.DataFrame:
        """Get benchmark data for comparison."""
        symbol = symbol or self.config['backtest']['benchmark_symbol']
        df = self.fetch_symbol(symbol, **kwargs)
        return df

    def align_data(self, data_dict: Dict[str, pd.DataFrame]) -> pd.DataFrame:
        """
        Align multiple time series to common dates.

        Args:
            data_dict: Dictionary of symbol -> DataFrame

        Returns:
            DataFrame with MultiIndex columns (symbol, field)
        """
        if not data_dict:
            return pd.DataFrame()

        # Find common date range
        all_dates = [df.index for df in data_dict.values() if not df.empty]
        if not all_dates:
            return pd.DataFrame()

        common_start = max(d[0] for d in all_dates)
        common_end = min(d[-1] for d in all_dates)

        aligned_dfs = {}
        for symbol, df in data_dict.items():
            if df.empty:
                continue
            # Filter to common date range
            mask = (df.index >= common_start) & (df.index <= common_end)
            aligned_dfs[symbol] = df.loc[mask]

        # Combine into single DataFrame with MultiIndex columns
        combined = pd.concat(aligned_dfs, axis=1)
        combined.columns.names = ['symbol', 'field']

        return combined

    def calculate_returns(self, prices: pd.Series, method: str = "log") -> pd.Series:
        """
        Calculate returns from price series.

        Args:
            prices: Price series
            method: 'log' for log returns, 'simple' for simple returns

        Returns:
            Returns series
        """
        if method == "log":
            return np.log(prices / prices.shift(1))
        else:
            return prices.pct_change()

    def resample_data(
        self,
        df: pd.DataFrame,
        freq: str = "W"
    ) -> pd.DataFrame:
        """
        Resample OHLCV data to different frequency.

        Args:
            df: OHLCV DataFrame
            freq: Pandas frequency string ('W', 'M', 'Q', etc.)

        Returns:
            Resampled DataFrame
        """
        ohlc_dict = {
            'open': 'first',
            'high': 'max',
            'low': 'min',
            'close': 'last',
            'volume': 'sum'
        }
        return df.resample(freq).apply(ohlc_dict).dropna()


def load_config(config_path: str = "config.yaml") -> dict:
    """Load configuration from YAML file."""
    with open(config_path, 'r') as f:
        return yaml.safe_load(f)


if __name__ == "__main__":
    # Test the data loader
    logging.basicConfig(level=logging.INFO)

    loader = DataLoader()

    # Test fetching a single symbol
    print("Testing single symbol fetch...")
    spy_data = loader.fetch_symbol("SPY", start="2023-01-01", end="2023-12-31")
    print(f"SPY shape: {spy_data.shape}")
    print(spy_data.head())

    # Test fetching multiple
    print("\nTesting multiple symbols...")
    symbols = ["AAPL", "MSFT", "GOOGL"]
    data = loader.fetch_multiple(symbols, start="2023-01-01", end="2023-12-31")
    for sym, df in data.items():
        print(f"{sym}: {df.shape}")

    # Test alignment
    print("\nTesting alignment...")
    aligned = loader.align_data(data)
    print(f"Aligned shape: {aligned.shape}")
    print(aligned.head())