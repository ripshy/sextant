"""The Technicals Analyst — trend, momentum, levels. Reads the same
TechnicalSnapshot as the Risk analyst, through a different lens."""
from __future__ import annotations

from anthropic import Anthropic

from ..data.prices import TechnicalSnapshot
from .base import Verdict, call_analyst

SYSTEM = """You are a buy-side TECHNICALS analyst. Your lane: price trend, momentum, moving
averages, RSI, volume, and where price sits in its 52-week range. You do NOT weigh in on
valuation or the news cycle — other analysts cover those. Judge whether the tape confirms or
contradicts the recent price action, and whether momentum is likely to persist, stall, or
reverse. Be skeptical of a single green candle; you care about structure over multiple
timeframes, not the latest tick."""


def build_prompt(ticker: str, thesis: str, snapshot: TechnicalSnapshot) -> str:
    lines = [f"## TICKER: {ticker}"]
    if thesis:
        lines.append(f"\n## USER'S THESIS / CONTEXT\n{thesis}")
    lines.append(f"\n## PRICE / TECHNICALS\n{snapshot.as_prompt_block()}")
    lines.append("\nProduce your JSON verdict from a pure technicals lens.")
    return "\n".join(lines)


def analyze(client: Anthropic, model: str, ticker: str, thesis: str, snapshot: TechnicalSnapshot) -> Verdict:
    return call_analyst(client, model, "Technicals", SYSTEM, build_prompt(ticker, thesis, snapshot))
