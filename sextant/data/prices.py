"""Price history + derived technical/risk/quant stats via yfinance.

One fetch, one snapshot — Technicals, Risk, and Quant each read the same
TechnicalSnapshot through a different lens (trend/momentum vs. volatility/
drawdown vs. return-distribution statistics), so we don't hit yfinance
multiple times for the same ticker.

Defensive by design: a bad ticker or a thin history should degrade the
snapshot (fields left None), never crash the run.
"""
from __future__ import annotations

import time
from dataclasses import dataclass

import yfinance as yf

_SPY_CACHE: dict = {}


def _fetch_history(ticker: str, attempts: int = 3):
    """Yahoo's chart endpoint intermittently returns an empty frame under rapid
    successive calls (observed even for liquid tickers like AAPL); a short
    retry clears it almost every time. Returns None if all attempts come up empty."""
    for i in range(attempts):
        hist = yf.Ticker(ticker).history(period="1y", interval="1d", auto_adjust=True)
        if hist is not None and not hist.empty and "Close" in hist:
            return hist
        if i < attempts - 1:
            time.sleep(1.2 * (i + 1))
    return None


@dataclass
class TechnicalSnapshot:
    ticker: str
    last: float | None = None
    change_1d_pct: float | None = None
    change_5d_pct: float | None = None
    change_1m_pct: float | None = None
    change_3m_pct: float | None = None
    change_6m_pct: float | None = None
    change_1y_pct: float | None = None
    sma20: float | None = None
    sma50: float | None = None
    sma200: float | None = None
    rsi14: float | None = None
    high_52w: float | None = None
    low_52w: float | None = None
    pct_off_52w_high: float | None = None
    avg_volume_20d: float | None = None
    avg_volume_3m: float | None = None
    realized_vol_annualized_pct: float | None = None
    max_drawdown_1y_pct: float | None = None
    beta_vs_spy_1y: float | None = None
    sharpe_1y: float | None = None
    skew_1y: float | None = None
    kurtosis_1y: float | None = None
    autocorr_lag1: float | None = None
    price_percentile_rank_1y: float | None = None
    best_day_pct_1y: float | None = None
    worst_day_pct_1y: float | None = None
    error: str | None = None

    def trend_label(self) -> str:
        if self.last is None or self.sma50 is None or self.sma200 is None:
            return "unknown"
        if self.last > self.sma50 > self.sma200:
            return "uptrend (above 50d & 200d, 50d above 200d)"
        if self.last < self.sma50 < self.sma200:
            return "downtrend (below 50d & 200d, 50d below 200d)"
        return "mixed / transitioning"

    def as_prompt_block(self) -> str:
        def pct(v: float | None) -> str:
            return "n/a" if v is None else f"{v:+.1f}%"

        def num(v: float | None, fmt: str = "{:.2f}") -> str:
            return "n/a" if v is None else fmt.format(v)

        if self.error:
            return f"{self.ticker}: price data unavailable ({self.error})"

        lines = [
            f"Last close: ${num(self.last)}",
            f"Change — 1d {pct(self.change_1d_pct)} | 5d {pct(self.change_5d_pct)} | "
            f"1m {pct(self.change_1m_pct)} | 3m {pct(self.change_3m_pct)} | "
            f"6m {pct(self.change_6m_pct)} | 1y {pct(self.change_1y_pct)}",
            f"SMA20 ${num(self.sma20)} | SMA50 ${num(self.sma50)} | SMA200 ${num(self.sma200)} "
            f"→ {self.trend_label()}",
            f"RSI(14): {num(self.rsi14, '{:.1f}')}",
            f"52w range: ${num(self.low_52w)} - ${num(self.high_52w)} "
            f"({pct(self.pct_off_52w_high)} off high)",
            f"Avg volume: 20d {num(self.avg_volume_20d, '{:,.0f}')}, "
            f"3m {num(self.avg_volume_3m, '{:,.0f}')}",
            f"Realized volatility (annualized, 3m): {num(self.realized_vol_annualized_pct, '{:.1f}')}%",
            f"Max drawdown (1y): {num(self.max_drawdown_1y_pct, '{:.1f}')}%",
            f"Beta vs SPY (1y): {num(self.beta_vs_spy_1y, '{:.2f}')}",
        ]
        return "\n".join(lines)

    def as_quant_prompt_block(self) -> str:
        def pct(v: float | None) -> str:
            return "n/a" if v is None else f"{v:+.1f}%"

        def num(v: float | None, fmt: str = "{:.2f}") -> str:
            return "n/a" if v is None else fmt.format(v)

        if self.error:
            return f"{self.ticker}: price data unavailable ({self.error})"

        persistence = "n/a"
        if self.autocorr_lag1 is not None:
            if self.autocorr_lag1 > 0.05:
                persistence = "momentum-leaning (positive autocorrelation)"
            elif self.autocorr_lag1 < -0.05:
                persistence = "mean-reversion-leaning (negative autocorrelation)"
            else:
                persistence = "no meaningful persistence (~random walk)"

        lines = [
            f"Sharpe ratio (1y, annualized, rf=0): {num(self.sharpe_1y)}",
            f"Return distribution (1y daily): skew {num(self.skew_1y)} | "
            f"excess kurtosis {num(self.kurtosis_1y)}",
            f"Lag-1 daily-return autocorrelation: {num(self.autocorr_lag1, '{:.3f}')} → {persistence}",
            f"Current price percentile rank within its own 1y range: "
            f"{num(self.price_percentile_rank_1y, '{:.0f}')}%",
            f"Best single day (1y): {pct(self.best_day_pct_1y)} | "
            f"Worst single day (1y): {pct(self.worst_day_pct_1y)}",
            f"Realized volatility (annualized, 3m): {num(self.realized_vol_annualized_pct, '{:.1f}')}%",
            f"Beta vs SPY (1y): {num(self.beta_vs_spy_1y, '{:.2f}')}",
        ]
        return "\n".join(lines)


def _rsi(closes, period: int = 14) -> float | None:
    if len(closes) < period + 1:
        return None
    delta = closes.diff().dropna()
    gain = delta.clip(lower=0)
    loss = -delta.clip(upper=0)
    avg_gain = gain.rolling(period).mean().iloc[-1]
    avg_loss = loss.rolling(period).mean().iloc[-1]
    if avg_loss == 0:
        return 100.0
    rs = avg_gain / avg_loss
    return float(100 - (100 / (1 + rs)))


def _pct_change(closes, bars_back: int) -> float | None:
    if len(closes) <= bars_back:
        return None
    last = closes.iloc[-1]
    base = closes.iloc[-1 - bars_back]
    if base == 0:
        return None
    return float((last - base) / base * 100.0)


def _max_drawdown_pct(closes) -> float | None:
    if closes.empty:
        return None
    running_max = closes.cummax()
    drawdown = (closes - running_max) / running_max
    return float(drawdown.min() * 100.0)


def _spy_returns_1y():
    if "returns" in _SPY_CACHE:
        return _SPY_CACHE["returns"]
    try:
        hist = _fetch_history("SPY")
        returns = hist["Close"].pct_change().dropna() if hist is not None else None
    except Exception:  # noqa: BLE001 — beta is a nice-to-have, not critical
        returns = None
    _SPY_CACHE["returns"] = returns
    return returns


def get_snapshot(ticker: str) -> TechnicalSnapshot:
    ticker = ticker.upper()
    try:
        hist = _fetch_history(ticker)
        if hist is None:
            return TechnicalSnapshot(ticker=ticker, error="no price history")

        closes = hist["Close"].dropna()
        volumes = hist["Volume"].dropna() if "Volume" in hist else None
        last = float(closes.iloc[-1])
        returns = closes.pct_change().dropna()
        realized_vol = float(returns.tail(63).std() * (252 ** 0.5) * 100.0) if len(returns) >= 5 else None

        beta = None
        spy_returns = _spy_returns_1y()
        if spy_returns is not None and len(returns) > 20:
            aligned = returns.to_frame("stock").join(spy_returns.to_frame("spy"), how="inner")
            if len(aligned) > 20 and aligned["spy"].var() > 0:
                beta = float(aligned["stock"].cov(aligned["spy"]) / aligned["spy"].var())

        high_52w = float(closes.max())
        low_52w = float(closes.min())

        sharpe = None
        skew = None
        kurtosis = None
        autocorr = None
        if len(returns) >= 20:
            ret_std = returns.std()
            if ret_std > 0:
                sharpe = float(returns.mean() / ret_std * (252 ** 0.5))
            skew = float(returns.skew())
            kurtosis = float(returns.kurtosis())
            autocorr = float(returns.autocorr(lag=1))
        price_percentile_rank = float((closes < last).sum() / len(closes) * 100.0)
        best_day = float(returns.max() * 100.0) if not returns.empty else None
        worst_day = float(returns.min() * 100.0) if not returns.empty else None

        return TechnicalSnapshot(
            ticker=ticker,
            last=last,
            change_1d_pct=_pct_change(closes, 1),
            change_5d_pct=_pct_change(closes, 5),
            change_1m_pct=_pct_change(closes, 21),
            change_3m_pct=_pct_change(closes, 63),
            change_6m_pct=_pct_change(closes, 126),
            change_1y_pct=_pct_change(closes, len(closes) - 1),
            sma20=float(closes.tail(20).mean()) if len(closes) >= 20 else None,
            sma50=float(closes.tail(50).mean()) if len(closes) >= 50 else None,
            sma200=float(closes.tail(200).mean()) if len(closes) >= 200 else None,
            rsi14=_rsi(closes),
            high_52w=high_52w,
            low_52w=low_52w,
            pct_off_52w_high=float((last - high_52w) / high_52w * 100.0),
            avg_volume_20d=float(volumes.tail(20).mean()) if volumes is not None and len(volumes) >= 20 else None,
            avg_volume_3m=float(volumes.tail(63).mean()) if volumes is not None and len(volumes) >= 5 else None,
            realized_vol_annualized_pct=realized_vol,
            max_drawdown_1y_pct=_max_drawdown_pct(closes),
            beta_vs_spy_1y=beta,
            sharpe_1y=sharpe,
            skew_1y=skew,
            kurtosis_1y=kurtosis,
            autocorr_lag1=autocorr,
            price_percentile_rank_1y=price_percentile_rank,
            best_day_pct_1y=best_day,
            worst_day_pct_1y=worst_day,
        )
    except Exception as exc:  # noqa: BLE001 — never let one ticker kill the run
        return TechnicalSnapshot(ticker=ticker, error=str(exc)[:160])
