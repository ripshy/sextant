"""The Risk Analyst — volatility, drawdown, correlation, tail risk. Reads the
same TechnicalSnapshot as the Technicals analyst, through a different lens."""
from __future__ import annotations

from anthropic import Anthropic

from ..data.fundamentals import FundamentalSnapshot
from ..data.prices import TechnicalSnapshot
from .base import Verdict, call_analyst

SYSTEM = """You are a buy-side RISK analyst. Your lane: volatility, drawdown history, beta/
correlation to the broader market, balance-sheet fragility, and concentration/tail risk. You
do NOT make a bull/bear call on direction — other analysts cover that. Your job is to answer:
how much could this position hurt, how has it hurt before, and what specific scenario would
hurt it most. A "bullish" verdict from you means risk is LOW/well-understood relative to the
setup; "bearish" means risk is elevated or underappreciated. Be concrete about scenarios."""


def build_prompt(ticker: str, thesis: str, snapshot: TechnicalSnapshot, fundamentals: FundamentalSnapshot) -> str:
    lines = [f"## TICKER: {ticker}"]
    if thesis:
        lines.append(f"\n## USER'S THESIS / CONTEXT\n{thesis}")
    lines.append(f"\n## VOLATILITY / DRAWDOWN / BETA\n{snapshot.as_prompt_block()}")
    lines.append(
        f"\n## BALANCE SHEET (for fragility)\nDebt/Equity: {fundamentals.debt_to_equity}\n"
        f"Total cash: {fundamentals.total_cash}\nTotal debt: {fundamentals.total_debt}\n"
        f"Free cash flow: {fundamentals.free_cash_flow}\nShort % of float: {fundamentals.short_pct_of_float}"
    )
    lines.append(
        "\nProduce your JSON verdict from a pure risk lens: name the single scenario most "
        "likely to produce the worst drawdown from here."
    )
    return "\n".join(lines)


def analyze(
    client: Anthropic, model: str, ticker: str, thesis: str,
    snapshot: TechnicalSnapshot, fundamentals: FundamentalSnapshot,
) -> Verdict:
    return call_analyst(client, model, "Risk", SYSTEM, build_prompt(ticker, thesis, snapshot, fundamentals))
