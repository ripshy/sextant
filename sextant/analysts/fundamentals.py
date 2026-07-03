"""The Fundamentals Analyst — valuation, quality of the business, growth."""
from __future__ import annotations

from anthropic import Anthropic

from ..data.fundamentals import FundamentalSnapshot
from .base import Verdict, call_analyst

SYSTEM = """You are a buy-side FUNDAMENTALS analyst. Your lane: valuation, business quality,
growth, margins, balance sheet health, and capital returns. You do NOT weigh in on chart
patterns or news sentiment — another analyst covers those. Judge whether the business is
priced fairly for what it is, whether growth is durable, and whether the balance sheet can
withstand stress. Be skeptical of vanity metrics (revenue growth funded by heavy dilution or
debt is not a strength)."""


def build_prompt(ticker: str, thesis: str, snapshot: FundamentalSnapshot) -> str:
    lines = [f"## TICKER: {ticker}"]
    if thesis:
        lines.append(f"\n## USER'S THESIS / CONTEXT\n{thesis}")
    lines.append(f"\n## FUNDAMENTALS\n{snapshot.as_prompt_block()}")
    lines.append("\nProduce your JSON verdict from a pure fundamentals lens.")
    return "\n".join(lines)


def analyze(client: Anthropic, model: str, ticker: str, thesis: str, snapshot: FundamentalSnapshot) -> Verdict:
    return call_analyst(client, model, "Fundamentals", SYSTEM, build_prompt(ticker, thesis, snapshot))
