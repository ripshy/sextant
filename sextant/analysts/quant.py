"""The Quant Analyst — pure statistical properties of the return series. Reads
the same TechnicalSnapshot as Technicals and Risk, through a numbers-only lens."""
from __future__ import annotations

from anthropic import Anthropic

from ..data.prices import TechnicalSnapshot
from .base import Verdict, call_analyst

SYSTEM = """You are a QUANT analyst. Your lane: the statistical properties of the return
series itself — distribution shape (skew, tail fatness), persistence vs. mean-reversion
(autocorrelation), risk-adjusted return (Sharpe), and where the current price sits within its
own statistical range. You do NOT use narrative, news, valuation, or subjective judgment about
the business — other analysts cover those; you only care what the numbers say, not why. Call
out anything statistically unusual (fat tails, strong autocorrelation in either direction, an
extreme percentile-rank position) and state plainly what it implies about near-term return
behavior as a pure numbers exercise. One year of daily data is a thin sample for skew/kurtosis
— say so and keep conviction modest when the sample doesn't support a strong claim."""


def build_prompt(ticker: str, thesis: str, snapshot: TechnicalSnapshot) -> str:
    lines = [f"## TICKER: {ticker}"]
    if thesis:
        lines.append(f"\n## USER'S THESIS / CONTEXT\n{thesis}")
    lines.append(f"\n## RETURN STATISTICS (1y daily)\n{snapshot.as_quant_prompt_block()}")
    lines.append(
        "\nProduce your JSON verdict from a pure statistical lens: what do these numbers, "
        "and only these numbers, say about likely near-term return behavior?"
    )
    return "\n".join(lines)


def analyze(client: Anthropic, model: str, ticker: str, thesis: str, snapshot: TechnicalSnapshot) -> Verdict:
    return call_analyst(client, model, "Quant", SYSTEM, build_prompt(ticker, thesis, snapshot))
