"""Fundamental metrics via yfinance's `.info` blob.

`.info` is a grab-bag that Yahoo changes without notice, so every field is
read with `.get()` and the snapshot degrades gracefully rather than raising.
"""
from __future__ import annotations

from dataclasses import dataclass

import yfinance as yf


@dataclass
class FundamentalSnapshot:
    ticker: str
    company_name: str = ""
    sector: str = ""
    industry: str = ""
    market_cap: float | None = None
    trailing_pe: float | None = None
    forward_pe: float | None = None
    peg_ratio: float | None = None
    price_to_book: float | None = None
    profit_margin_pct: float | None = None
    operating_margin_pct: float | None = None
    revenue_growth_pct: float | None = None
    earnings_growth_pct: float | None = None
    return_on_equity_pct: float | None = None
    debt_to_equity: float | None = None
    free_cash_flow: float | None = None
    total_cash: float | None = None
    total_debt: float | None = None
    dividend_yield_pct: float | None = None
    analyst_target_mean: float | None = None
    analyst_recommendation: str = ""
    num_analyst_opinions: int | None = None
    short_pct_of_float: float | None = None
    error: str | None = None

    def as_prompt_block(self) -> str:
        if self.error:
            return f"{self.ticker}: fundamentals unavailable ({self.error})"

        def money(v: float | None) -> str:
            if v is None:
                return "n/a"
            for unit, div in (("T", 1e12), ("B", 1e9), ("M", 1e6)):
                if abs(v) >= div:
                    return f"${v / div:,.2f}{unit}"
            return f"${v:,.0f}"

        def pct(v: float | None) -> str:
            return "n/a" if v is None else f"{v:+.1f}%"

        def num(v, fmt: str = "{:.2f}") -> str:
            return "n/a" if v is None else fmt.format(v)

        lines = [
            f"{self.company_name or self.ticker} — {self.sector or 'n/a'} / {self.industry or 'n/a'}",
            f"Market cap: {money(self.market_cap)}",
            f"P/E: trailing {num(self.trailing_pe)} | forward {num(self.forward_pe)} | "
            f"PEG {num(self.peg_ratio)} | P/B {num(self.price_to_book)}",
            f"Margins: profit {pct(self.profit_margin_pct)} | operating {pct(self.operating_margin_pct)}",
            f"Growth: revenue {pct(self.revenue_growth_pct)} | earnings {pct(self.earnings_growth_pct)}",
            f"ROE: {pct(self.return_on_equity_pct)} | Debt/Equity: {num(self.debt_to_equity)}",
            f"Free cash flow: {money(self.free_cash_flow)} | Cash: {money(self.total_cash)} | "
            f"Debt: {money(self.total_debt)}",
            f"Dividend yield: {pct(self.dividend_yield_pct)}",
            f"Analyst target (mean): {num(self.analyst_target_mean)} | "
            f"Recommendation: {self.analyst_recommendation or 'n/a'} "
            f"({num(self.num_analyst_opinions, '{:.0f}')} analysts)",
            f"Short % of float: {pct(self.short_pct_of_float)}",
        ]
        return "\n".join(lines)


def _pct100(v) -> float | None:
    return float(v) * 100.0 if v is not None else None


def get_fundamentals(ticker: str) -> FundamentalSnapshot:
    ticker = ticker.upper()
    try:
        info = yf.Ticker(ticker).info
        if not info:
            return FundamentalSnapshot(ticker=ticker, error="no info returned")
        return FundamentalSnapshot(
            ticker=ticker,
            company_name=info.get("longName") or info.get("shortName") or ticker,
            sector=info.get("sector") or "",
            industry=info.get("industry") or "",
            market_cap=info.get("marketCap"),
            trailing_pe=info.get("trailingPE"),
            forward_pe=info.get("forwardPE"),
            peg_ratio=info.get("pegRatio") or info.get("trailingPegRatio"),
            price_to_book=info.get("priceToBook"),
            profit_margin_pct=_pct100(info.get("profitMargins")),
            operating_margin_pct=_pct100(info.get("operatingMargins")),
            revenue_growth_pct=_pct100(info.get("revenueGrowth")),
            earnings_growth_pct=_pct100(info.get("earningsGrowth")),
            return_on_equity_pct=_pct100(info.get("returnOnEquity")),
            debt_to_equity=info.get("debtToEquity"),
            free_cash_flow=info.get("freeCashflow"),
            total_cash=info.get("totalCash"),
            total_debt=info.get("totalDebt"),
            # NB: unlike the other ratios above, Yahoo now reports dividendYield already
            # scaled as a percent (0.35 == 0.35%), not a fraction — do not multiply by 100.
            dividend_yield_pct=info.get("dividendYield"),
            analyst_target_mean=info.get("targetMeanPrice"),
            analyst_recommendation=info.get("recommendationKey") or "",
            num_analyst_opinions=info.get("numberOfAnalystOpinions"),
            short_pct_of_float=_pct100(info.get("shortPercentOfFloat")),
        )
    except Exception as exc:  # noqa: BLE001 — degrade, don't crash the run
        return FundamentalSnapshot(ticker=ticker, error=str(exc)[:160])
