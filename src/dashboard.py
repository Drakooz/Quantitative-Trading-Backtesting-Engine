"""
Interactive Dashboard for Quantitative Trading Backtesting Engine

Built with Streamlit and Plotly for interactive visualization.
"""

import streamlit as st
import pandas as pd
import numpy as np
import plotly.graph_objects as go
from plotly.subplots import make_subplots
import yaml
import yfinance as yf
from concurrent.futures import ThreadPoolExecutor
import logging
from datetime import datetime, timedelta
from typing import Dict, List, Optional, Any
import sys
from pathlib import Path

# Add src to path
sys.path.append(str(Path(__file__).parent))

from data_loader import DataLoader
from strategies import (
    MovingAverageStrategy, RSIStrategy, BreakoutStrategy,
    BollingerBandsStrategy, create_strategy, load_strategies_from_config
)
from backtest_engine import BacktestEngine, BacktestResult

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Page configuration
st.set_page_config(
    page_title="Quantitative Trading Backtesting Engine",
    layout="wide",
    initial_sidebar_state="collapsed"
)

# Keep native Streamlit controls and their theme colors.
st.markdown("""
<style>
    .block-container { max-width: 1280px; padding-top: 2.8rem; padding-bottom: 3rem; }
    [data-testid="stMetric"] { border: 1px solid currentColor; border-radius: .7rem;
                               padding: .75rem 1rem; }
    h1, h2, h3 { letter-spacing: -.025em; }
    @media (max-width: 640px) { .block-container { padding-top: 2rem; } }
</style>
""", unsafe_allow_html=True)

STRATEGY_NAMES = {
    "moving_average": "Moving average crossover",
    "rsi": "RSI mean reversion",
    "breakout": "Price breakout",
    "bollinger": "Bollinger Bands",
}


WATCHLIST = {
    "US stocks": ("AAPL", "MSFT", "NVDA", "AMZN", "TSLA"),
    "Crypto / USD": ("BTC-USD", "ETH-USD", "SOL-USD", "XRP-USD"),
}
QUOTE_REFRESH_SECONDS = 60


def latest_watch_price(symbol: str) -> Optional[tuple[float, pd.Timestamp]]:
    """Return the raw close and UTC start time of the latest usable one-minute bar."""
    try:
        history = yf.Ticker(symbol).history(
            period="5d", interval="1m", auto_adjust=False, actions=False,
            prepost=False, timeout=4,
        )
        if history.empty or "Close" not in history or not isinstance(history.index, pd.DatetimeIndex):
            return None
        # Do not guess which timezone a vendor's timestamps are in.
        if history.index.tz is None:
            return None
        close = pd.to_numeric(history["Close"], errors="coerce")
        close = close[close.index.notna() & np.isfinite(close) & (close > 0)].sort_index()
        if not close.empty:
            return float(close.iloc[-1]), close.index[-1].tz_convert("UTC")
    except Exception as exc:
        logger.info("Watchlist price unavailable for %s (%s)", symbol, type(exc).__name__)
    return None


@st.cache_data(ttl=QUOTE_REFRESH_SECONDS, show_spinner=False)
def fetch_watch_prices() -> dict:
    symbols = tuple(symbol for group in WATCHLIST.values() for symbol in group)
    with ThreadPoolExecutor(max_workers=5) as pool:
        return dict(zip(symbols, pool.map(latest_watch_price, symbols)))


def render_watch_prices() -> None:
    auto = hasattr(st, "fragment")
    if st.button("Refresh prices", help="Request the latest available stock and crypto prices from Yahoo Finance."):
        fetch_watch_prices.clear()
    previous = st.session_state.get("last_watch_prices", {})
    fetched = fetch_watch_prices()
    now = pd.Timestamp.now(tz="UTC")
    current = {}
    tables = []
    incomplete = False
    for group, symbols in WATCHLIST.items():
        rows = []
        for symbol in symbols:
            quote, prior = fetched.get(symbol), previous.get(symbol)
            if not quote or (prior and quote[1] < prior[1]):
                quote = prior
                status = "Last available" if quote else ""
                incomplete = True
            else:
                status = "Older price" if now - quote[1] >= pd.Timedelta(minutes=20) else "Recent bar"
            if quote:
                current[symbol] = quote
            rows.append({
                "Symbol": symbol,
                "Price (USD)": f"${quote[0]:,.2f}" if quote else "Unavailable",
                "Bar start (UTC)": quote[1].strftime("%d %b %H:%M") if quote else "",
                "Status": status,
            })
        tables.append((group, rows))
    st.session_state["last_watch_prices"] = current
    if incomplete:
        st.info("Some prices could not be refreshed. Last available prices are shown where possible.")
    for column, (group, rows) in zip(st.columns(2), tables):
        with column:
            st.markdown(f"**{group}**")
            st.dataframe(pd.DataFrame(rows), hide_index=True, use_container_width=True)
    refresh = " Refreshes about once a minute while open." if auto else ""
    st.caption(
        "Yahoo Finance: latest available one-minute bar close, not a streaming quote. "
        "US stocks show regular-session prices, including the last session when markets are closed."
        + refresh
    )


watch_prices_panel = st.fragment(run_every=QUOTE_REFRESH_SECONDS)(render_watch_prices) if hasattr(st, "fragment") else render_watch_prices


@st.cache_data(ttl=3600)
def load_config():
    """Load configuration from YAML."""
    with open("config.yaml", 'r') as f:
        return yaml.safe_load(f)


@st.cache_data(ttl=3600)
def fetch_data(symbols: List[str], start: str, end: str, interval: str = "1d") -> Dict[str, pd.DataFrame]:
    """Fetch and cache market data."""
    loader = DataLoader()
    return loader.fetch_multiple(symbols, start=start, end=end, interval=interval, show_progress=False)


def run_backtest_for_symbol(
    symbol: str,
    data: pd.DataFrame,
    strategy_name: str,
    strategy_params: Dict,
    initial_capital: float,
    commission: float,
    slippage_bps: float
) -> BacktestResult:
    """Run backtest for a single symbol with given strategy."""
    # Create strategy
    strategy = create_strategy(strategy_name, strategy_params)
    signals = strategy.generate_signals(data)

    # Run backtest
    engine = BacktestEngine()
    engine.initial_capital = initial_capital
    engine.commission_per_trade = commission
    engine.slippage_rate = slippage_bps / 10000

    result = engine.run_backtest(
        data, signals,
        symbol=symbol,
        strategy_name=f"{strategy_name}_{symbol}"
    )
    return result


def plot_equity_curve(result: BacktestResult, benchmark_equity: Optional[pd.Series] = None) -> go.Figure:
    """Plot equity curve with drawdown."""
    fig = make_subplots(
        rows=2, cols=1,
        shared_xaxes=True,
        vertical_spacing=0.05,
        row_heights=[0.7, 0.3],
        subplot_titles=('Equity Curve', 'Drawdown')
    )

    # Equity curve
    fig.add_trace(
        go.Scatter(
            x=result.equity_curve.index,
            y=result.equity_curve.values,
            mode='lines',
            name='Strategy',
            line=dict(color='#1f77b4', width=2),
            hovertemplate='Date: %{x}<br>Equity: $%{y:,.2f}<extra></extra>'
        ),
        row=1, col=1
    )

    # Benchmark
    if benchmark_equity is not None:
        fig.add_trace(
            go.Scatter(
                x=benchmark_equity.index,
                y=benchmark_equity.values,
                mode='lines',
                name='Benchmark',
                line=dict(color='#ff7f0e', width=2, dash='dash'),
                hovertemplate='Date: %{x}<br>Equity: $%{y:,.2f}<extra></extra>'
            ),
            row=1, col=1
        )

    # Drawdown
    drawdown_pct = (result.drawdown_curve / result.equity_curve.expanding().max()) * 100
    fig.add_trace(
        go.Scatter(
            x=drawdown_pct.index,
            y=drawdown_pct.values,
            mode='lines',
            name='Drawdown %',
            fill='tozeroy',
            line=dict(color='#d62728', width=1),
            hovertemplate='Date: %{x}<br>Drawdown: %{y:.2f}%<extra></extra>'
        ),
        row=2, col=1
    )

    fig.update_layout(
        height=600,
        showlegend=True,
        hovermode='x unified',
        template='plotly_white',
        margin=dict(l=50, r=50, t=80, b=50)
    )

    fig.update_yaxes(title_text="Equity ($)", row=1, col=1)
    fig.update_yaxes(title_text="Drawdown (%)", row=2, col=1)
    fig.update_xaxes(title_text="Date", row=2, col=1)

    return fig


def plot_price_with_signals(data: pd.DataFrame, signals: pd.DataFrame, strategy_name: str) -> go.Figure:
    """Plot price chart with buy/sell signals."""
    fig = go.Figure()

    # Candlestick chart
    fig.add_trace(
        go.Candlestick(
            x=data.index,
            open=data['open'],
            high=data['high'],
            low=data['low'],
            close=data['close'],
            name='Price',
            increasing_line_color='#00cc00',
            decreasing_line_color='#ff0000'
        )
    )

    # Buy signals
    buy_signals = signals[signals['position'] == 2]
    if len(buy_signals) > 0:
        fig.add_trace(
            go.Scatter(
                x=buy_signals.index,
                y=data.loc[buy_signals.index, 'low'] * 0.99,
                mode='markers',
                marker=dict(symbol='triangle-up', size=12, color='#00cc00'),
                name='Buy Signal',
                hovertemplate='Buy<br>Date: %{x}<br>Price: $%{y:.2f}<extra></extra>'
            )
        )

    # Sell signals
    sell_signals = signals[signals['position'] == -2]
    if len(sell_signals) > 0:
        fig.add_trace(
            go.Scatter(
                x=sell_signals.index,
                y=data.loc[sell_signals.index, 'high'] * 1.01,
                mode='markers',
                marker=dict(symbol='triangle-down', size=12, color='#ff0000'),
                name='Sell Signal',
                hovertemplate='Sell<br>Date: %{x}<br>Price: $%{y:.2f}<extra></extra>'
            )
        )

    # Add strategy indicators if available
    if 'ma_short' in signals.columns and 'ma_long' in signals.columns:
        fig.add_trace(
            go.Scatter(
                x=signals.index,
                y=signals['ma_short'],
                mode='lines',
                name=f'MA Short',
                line=dict(color='#1f77b4', width=1),
                opacity=0.7
            )
        )
        fig.add_trace(
            go.Scatter(
                x=signals.index,
                y=signals['ma_long'],
                mode='lines',
                name=f'MA Long',
                line=dict(color='#ff7f0e', width=1),
                opacity=0.7
            )
        )

    if 'rsi' in signals.columns:
        # RSI will be plotted in separate subplot
        pass

    if 'bb_upper' in signals.columns and 'bb_lower' in signals.columns:
        fig.add_trace(
            go.Scatter(
                x=signals.index,
                y=signals['bb_upper'],
                mode='lines',
                name='BB Upper',
                line=dict(color='rgba(128,128,128,0.5)', width=1, dash='dash')
            )
        )
        fig.add_trace(
            go.Scatter(
                x=signals.index,
                y=signals['bb_lower'],
                mode='lines',
                name='BB Lower',
                line=dict(color='rgba(128,128,128,0.5)', width=1, dash='dash'),
                fill='tonexty',
                fillcolor='rgba(128,128,128,0.1)'
            )
        )

    fig.update_layout(
        title=f"{strategy_name} - Price & Signals",
        height=500,
        xaxis_rangeslider_visible=False,
        template='plotly_white',
        hovermode='x unified',
        margin=dict(l=50, r=50, t=80, b=50)
    )

    fig.update_yaxes(title_text="Price ($)")

    return fig


def plot_rsi(signals: pd.DataFrame) -> go.Figure:
    """Plot RSI indicator."""
    if 'rsi' not in signals.columns:
        return go.Figure()

    fig = go.Figure()

    fig.add_trace(
        go.Scatter(
            x=signals.index,
            y=signals['rsi'],
            mode='lines',
            name='RSI',
            line=dict(color='#9467bd', width=2)
        )
    )

    # Overbought/oversold lines
    fig.add_hline(y=70, line_dash="dash", line_color="red", annotation_text="Overbought (70)")
    fig.add_hline(y=30, line_dash="dash", line_color="green", annotation_text="Oversold (30)")
    fig.add_hline(y=50, line_dash="dot", line_color="gray")

    fig.update_layout(
        title="RSI Indicator",
        height=300,
        template='plotly_white',
        yaxis=dict(range=[0, 100]),
        margin=dict(l=50, r=50, t=50, b=50)
    )

    return fig


def plot_monthly_returns(monthly_returns: pd.Series) -> go.Figure:
    """Plot monthly returns heatmap."""
    if monthly_returns.empty:
        return go.Figure()

    # Reshape for heatmap
    df = monthly_returns.to_frame('return')
    df['year'] = df.index.year
    df['month'] = df.index.month

    pivot = df.pivot(index='year', columns='month', values='return') * 100

    fig = go.Figure(data=go.Heatmap(
        z=pivot.values,
        x=['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun',
           'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'],
        y=pivot.index.astype(str),
        colorscale='RdYlGn',
        zmid=0,
        text=np.round(pivot.values, 2),
        texttemplate='%{text}%',
        textfont={"size": 10},
        hoverongaps=False,
        colorbar=dict(title="Return %")
    ))

    fig.update_layout(
        title="Monthly Returns (%)",
        height=400,
        template='plotly_white',
        margin=dict(l=50, r=50, t=50, b=50)
    )

    return fig


def plot_trade_distribution(trades: List) -> go.Figure:
    """Plot trade P&L distribution."""
    if not trades:
        return go.Figure()

    closed_trades = [t for t in trades if not t.is_open]
    if not closed_trades:
        return go.Figure()

    pnls = [t.pnl for t in closed_trades]
    pnl_pcts = [t.pnl_pct * 100 for t in closed_trades]

    fig = make_subplots(rows=1, cols=2, subplot_titles=('P&L Distribution ($)', 'P&L Distribution (%)'))

    fig.add_trace(
        go.Histogram(x=pnls, nbinsx=30, name='P&L $', marker_color='#1f77b4'),
        row=1, col=1
    )

    fig.add_trace(
        go.Histogram(x=pnl_pcts, nbinsx=30, name='P&L %', marker_color='#ff7f0e'),
        row=1, col=2
    )

    fig.update_layout(
        height=400,
        template='plotly_white',
        showlegend=False,
        margin=dict(l=50, r=50, t=50, b=50)
    )

    return fig


def plot_rolling_metrics(equity_curve: pd.Series, window: int = 63) -> go.Figure:
    """Plot rolling Sharpe and drawdown."""
    returns = equity_curve.pct_change().dropna()

    # Rolling Sharpe
    rolling_sharpe = returns.rolling(window).apply(
        lambda x: np.sqrt(252) * x.mean() / x.std() if x.std() > 0 else 0
    )

    # Rolling max drawdown
    rolling_max = equity_curve.rolling(window).max()
    rolling_dd = (equity_curve - rolling_max) / rolling_max * 100

    fig = make_subplots(
        rows=2, cols=1,
        shared_xaxes=True,
        vertical_spacing=0.05,
        subplot_titles=(f'Rolling Sharpe Ratio ({window}d)', f'Rolling Max Drawdown ({window}d)')
    )

    fig.add_trace(
        go.Scatter(
            x=rolling_sharpe.index,
            y=rolling_sharpe.values,
            mode='lines',
            name='Rolling Sharpe',
            line=dict(color='#1f77b4', width=1)
        ),
        row=1, col=1
    )

    fig.add_trace(
        go.Scatter(
            x=rolling_dd.index,
            y=rolling_dd.values,
            mode='lines',
            name='Rolling DD %',
            fill='tozeroy',
            line=dict(color='#d62728', width=1)
        ),
        row=2, col=1
    )

    fig.update_layout(
        height=500,
        template='plotly_white',
        showlegend=False,
        margin=dict(l=50, r=50, t=50, b=50)
    )

    fig.update_yaxes(title_text="Sharpe", row=1, col=1)
    fig.update_yaxes(title_text="Drawdown %", row=2, col=1)

    return fig


def display_metrics(result: BacktestResult, comparison: Optional[Dict] = None):
    """Display key metrics in a formatted layout."""
    col1, col2, col3, col4 = st.columns(4)

    with col1:
        st.metric(
            "Total Return",
            f"{result.total_return_pct:.2%}",
            delta=f"${result.total_return:,.2f}"
        )
        st.metric(
            "Annualized Return",
            f"{result.annualized_return:.2%}"
        )

    with col2:
        st.metric(
            "Sharpe Ratio",
            f"{result.sharpe_ratio:.2f}"
        )
        st.metric(
            "Sortino Ratio",
            f"{result.sortino_ratio:.2f}"
        )

    with col3:
        dd_color = "inverse" if result.max_drawdown_pct > 0.2 else "normal"
        st.metric(
            "Max Drawdown",
            f"{result.max_drawdown_pct:.2%}",
            delta=f"${result.max_drawdown:,.2f}",
            delta_color=dd_color
        )
        st.metric(
            "Max DD Duration",
            f"{result.max_drawdown_duration} days"
        )

    with col4:
        st.metric(
            "Win Rate",
            f"{result.win_rate:.2%}"
        )
        st.metric(
            "Profit Factor",
            f"{result.profit_factor:.2f}"
        )

    # Trade statistics
    st.subheader("Trade Statistics")
    col5, col6, col7, col8 = st.columns(4)

    with col5:
        st.metric("Total Trades", result.total_trades)
    with col6:
        st.metric("Winning Trades", result.winning_trades)
    with col7:
        st.metric("Losing Trades", result.losing_trades)
    with col8:
        st.metric("Avg Trade Duration", f"{result.avg_trade_duration:.1f} days")

    # Benchmark comparison
    if comparison:
        st.subheader("Benchmark Comparison")
        col9, col10, col11, col12 = st.columns(4)

        with col9:
            st.metric("Alpha", f"{comparison['alpha']:.2%}")
        with col10:
            st.metric("Beta", f"{comparison['beta']:.2f}")
        with col11:
            st.metric("Correlation", f"{comparison['correlation']:.2f}")
        with col12:
            st.metric("Info Ratio", f"{comparison['information_ratio']:.2f}")

        col13, col14 = st.columns(2)
        with col13:
            st.metric("Up Capture", f"{comparison['up_capture_ratio']:.2f}")
        with col14:
            st.metric("Down Capture", f"{comparison['down_capture_ratio']:.2f}")


def main():
    """Main dashboard application."""
    st.caption("QUANT / LAB    •    LOCAL ANALYTICS")
    st.title("Strategy lab")
    st.write("Run a backtest and explore how your rules performed on historical data.")
    if st.toggle(
        "Market watchlist", help="Show recent USD prices for popular stocks and cryptocurrencies."
    ):
        watch_prices_panel()
    config = load_config()
    st.header("Set up a backtest", divider="blue")

    market, rules = st.columns([1, 1])
    with market:
        with st.container(border=True):
            st.subheader("01  Market data")
            asset_class = st.selectbox("Asset class", ["Stocks", "Crypto", "Custom"],
                                       help="Choose a preset or enter your own market symbols.")
            default_symbols = {
                "Stocks": config["data"]["stock_symbols"][:5],
                "Crypto": config["data"]["crypto_symbols"][:5],
                "Custom": ["SPY"],
            }[asset_class]
            symbols_input = st.text_input("Symbols", ",".join(default_symbols),
                                          key=f'symbols_{asset_class}',
                                          help="Use commas between tickers, for example SPY,QQQ.")
            symbols = list(dict.fromkeys(s.strip().upper() for s in symbols_input.split(",") if s.strip()))
            col_start, col_end = st.columns(2)
            with col_start:
                start_date = st.date_input("From", pd.to_datetime(config["data"]["default_start_date"]),
                                           max_value=datetime.now())
            with col_end:
                end_date = st.date_input("To", pd.to_datetime(config["data"]["default_end_date"]),
                                         max_value=datetime.now())
            interval = st.selectbox("Bar interval", ["1d", "1h", "15m", "5m"],
                                    help="Use daily bars for long periods. Intraday history can be limited.")

    with rules:
        with st.container(border=True):
            st.subheader("02  Trading rules")
            strategy_name = st.selectbox("Strategy", list(STRATEGY_NAMES), format_func=STRATEGY_NAMES.get,
                                         help="Choose the rules that generate entry and exit signals.")
            # Strategy-specific parameters
            strategy_params = {}
            if strategy_name == "moving_average":
                strategy_params['short_window'] = st.number_input("Short Window", 5, 200, 20)
                strategy_params['long_window'] = st.number_input("Long Window", 10, 500, 50)
                strategy_params['ma_type'] = st.selectbox("MA Type", ["SMA", "EMA"])
            elif strategy_name == "rsi":
                strategy_params['period'] = st.number_input("RSI Period", 5, 50, 14)
                strategy_params['oversold'] = st.number_input("Oversold Level", 10, 40, 30)
                strategy_params['overbought'] = st.number_input("Overbought Level", 60, 90, 70)
                strategy_params['exit_oversold'] = st.number_input("Exit Oversold", 30, 60, 40)
                strategy_params['exit_overbought'] = st.number_input("Exit Overbought", 40, 70, 60)
            elif strategy_name == "breakout":
                strategy_params['lookback_period'] = st.number_input("Lookback Period", 5, 100, 20)
                strategy_params['breakout_threshold'] = st.number_input("Threshold (fraction)", 0.005, 0.1, 0.02, step=0.005, format="%.3f")
                strategy_params['stop_loss_pct'] = st.number_input("Stop loss (fraction)", 0.01, 0.2, 0.05, step=0.01)
                strategy_params['take_profit_pct'] = st.number_input("Take profit (fraction)", 0.02, 0.5, 0.10, step=0.01)
            elif strategy_name == "bollinger":
                strategy_params['period'] = st.number_input("BB Period", 5, 100, 20)
                strategy_params['std_dev'] = st.number_input("Std Dev Multiplier", 1.0, 3.0, 2.0, step=0.1)


    with st.expander("Run options: capital, costs and benchmark"):
        first, second, third = st.columns(3)
        initial_capital = first.number_input("Starting capital ($)", 1000, 10000000,
                                            config["backtest"]["initial_capital"], step=1000)
        commission = second.number_input("Commission (%)", 0.0, 1.0,
                                        config["backtest"]["commission_per_trade"] * 100,
                                        step=0.01, format="%.3f") / 100
        slippage_bps = third.number_input("Slippage (bps)", 0, 100, config["backtest"]["slippage_bps"])
        benchmark_symbol = st.text_input("Benchmark symbol", config["backtest"]["benchmark_symbol"],
                                         help="Used as the buy-and-hold comparison for this run.")

    run_button = st.button("Run Backtest", type="primary",
                           help="Fetch historical prices and run this strategy with the settings above.")
    if run_button and not symbols:
        st.error("Enter at least one market symbol.")
    if run_button and symbols and start_date >= end_date:
        st.error("Choose an end date after the start date.")
        run_button = False

    # Main content area
    if run_button and symbols:
        with st.spinner("Fetching data and running backtest..."):
            try:
                # Fetch data
                data_dict = fetch_data(symbols, str(start_date), str(end_date), interval)

                if not data_dict:
                    st.error("No data fetched. Please check symbols and date range.")
                    return

                # Fetch benchmark
                loader = DataLoader()
                benchmark_data = loader.fetch_symbol(benchmark_symbol, str(start_date), str(end_date), interval)

                # Run backtests
                results = {}
                all_signals = {}

                progress_bar = st.progress(0)
                for i, symbol in enumerate(symbols):
                    if symbol in data_dict:
                        result = run_backtest_for_symbol(
                            symbol,
                            data_dict[symbol],
                            strategy_name,
                            strategy_params,
                            initial_capital,
                            commission,
                            slippage_bps
                        )
                        results[symbol] = result

                        # Generate signals for plotting
                        strategy = create_strategy(strategy_name, strategy_params)
                        signals = strategy.generate_signals(data_dict[symbol])
                        all_signals[symbol] = signals

                    progress_bar.progress((i + 1) / len(symbols))

                progress_bar.empty()

                if not results:
                    st.error("No backtests completed successfully.")
                    return

                # Store in session state for persistence
                st.session_state['results'] = results
                st.session_state['data_dict'] = data_dict
                st.session_state['signals_dict'] = all_signals
                st.session_state['benchmark_data'] = benchmark_data
                st.session_state['strategy_name'] = strategy_name
                st.session_state['run_settings'] = {
                    "capital": initial_capital, "start": str(start_date), "end": str(end_date),
                    "interval": interval, "benchmark": benchmark_symbol,
                }

                st.success(f"Backtest completed for {len(results)} symbol(s)!")

            except Exception as e:
                st.error(f"Error running backtest: {str(e)}")
                logger.exception("Backtest error")

    # Display results if available
    if 'results' in st.session_state:
        results = st.session_state['results']
        data_dict = st.session_state['data_dict']
        signals_dict = st.session_state['signals_dict']
        benchmark_data = st.session_state['benchmark_data']
        strategy_name = st.session_state['strategy_name']
        settings = st.session_state['run_settings']
        st.header("Review results", divider="blue")
        st.caption(f"{STRATEGY_NAMES[strategy_name]}  •  {settings['start']} to {settings['end']}  •  "
                   f"{settings['interval']} bars  •  Benchmark: {settings['benchmark']}")

        # Symbol selector for multi-symbol results
        if len(results) > 1:
            selected_symbol = st.selectbox("Result symbol", list(results.keys()),
                                           help="Switch between completed backtests from the last run.")
        else:
            selected_symbol = list(results.keys())[0]

        result = results[selected_symbol]
        data = data_dict[selected_symbol]
        signals = signals_dict[selected_symbol]

        # Benchmark comparison
        engine = BacktestEngine()
        comparison = engine.compare_with_benchmark(result, benchmark_data)

        # Metrics
        display_metrics(result, comparison)

        st.subheader("Analysis")
        view = st.radio("Analysis view", ("Equity", "Signals", "Monthly returns", "Trades", "Rolling metrics"),
                        horizontal=True, label_visibility="collapsed",
                        help="Choose the chart or table to display. Only the selected view is rendered.")
        closed_trades = [t for t in result.trades if not t.is_open]
        if view == "Equity":
            # Benchmark equity curve
            bench_equity = None
            if not benchmark_data.empty:
                bench_returns = benchmark_data['close'].pct_change().fillna(0)
                bench_equity = settings['capital'] * (1 + bench_returns).cumprod()

            fig = plot_equity_curve(result, bench_equity)
            st.plotly_chart(fig, use_container_width=True)

        elif view == "Signals":
            fig = plot_price_with_signals(data, signals, strategy_name.replace("_", " ").title())
            st.plotly_chart(fig, use_container_width=True)

            # RSI subplot if applicable
            if 'rsi' in signals.columns:
                fig_rsi = plot_rsi(signals)
                st.plotly_chart(fig_rsi, use_container_width=True)

        elif view == "Monthly returns":
            fig = plot_monthly_returns(result.monthly_returns)
            st.plotly_chart(fig, use_container_width=True)

            # Monthly returns table
            if not result.monthly_returns.empty:
                monthly_df = result.monthly_returns.to_frame('Return')
                monthly_df['Return'] = monthly_df['Return'] * 100
                monthly_df.index = monthly_df.index.astype(str)
                st.dataframe(monthly_df, width="stretch",
                             column_config={"Return": st.column_config.NumberColumn("Return", format="%.2f%%")})

        elif view == "Trades":
            fig = plot_trade_distribution(result.trades)
            st.plotly_chart(fig, use_container_width=True)

            # Trade list
            if closed_trades:
                trade_df = pd.DataFrame([{
                    'Entry Date': t.entry_date.strftime('%Y-%m-%d'),
                    'Exit Date': t.exit_date.strftime('%Y-%m-%d') if t.exit_date else 'OPEN',
                    'Side': t.side,
                    'Entry Price': f"${t.entry_price:.2f}",
                    'Exit Price': f"${t.exit_price:.2f}" if t.exit_price else '-',
                    'Quantity': f"{t.quantity:.4f}",
                    'P&L ($)': f"${t.pnl:.2f}",
                    'P&L (%)': f"{t.pnl_pct:.2%}",
                    'Duration': f"{t.duration_days}d"
                } for t in closed_trades])

                st.dataframe(trade_df, use_container_width=True, hide_index=True)

        elif view == "Rolling metrics":
            fig = plot_rolling_metrics(result.equity_curve)
            st.plotly_chart(fig, use_container_width=True)

        # Export results
        st.subheader("Export Results")
        col_exp1, col_exp2 = st.columns(2)

        with col_exp1:
            # Export metrics as CSV
            metrics_df = pd.DataFrame([result.to_dict()])
            csv = metrics_df.to_csv(index=False)
            st.download_button(
                "Download Metrics (CSV)",
                csv,
                f"{selected_symbol}_{strategy_name}_metrics.csv",
                "text/csv",
                help="Save summary performance metrics for the selected symbol.",
                on_click="ignore",
            )

        with col_exp2:
            # Export trades as CSV
            if closed_trades:
                trades_df = pd.DataFrame([{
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
                } for t in closed_trades])
                csv_trades = trades_df.to_csv(index=False)
                st.download_button(
                    "Download Trades (CSV)",
                    csv_trades,
                    f"{selected_symbol}_{strategy_name}_trades.csv",
                    "text/csv",
                    help="Save completed trades with entry, exit, costs, and profit or loss.",
                    on_click="ignore",
                )

    else:
        with st.container(border=True):
            st.subheader("Your results will appear here")
            st.write("Choose a strategy and select **Run Backtest**. Then switch between equity, "
                     "signals, returns and trades, or download the results as CSV.")


if __name__ == "__main__":
    main()
