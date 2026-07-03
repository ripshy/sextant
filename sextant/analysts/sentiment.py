"""The Sentiment/News Analyst — the current narrative, catalysts, tone shifts."""
from __future__ import annotations

from anthropic import Anthropic

from ..data.news import Article
from .base import Verdict, call_analyst

SYSTEM = """You are a buy-side NEWS & SENTIMENT analyst. Your lane: the current narrative
around this name — recent headlines, tone shifts, catalysts (earnings, guidance, product,
regulatory, management changes), and whether the crowd's story is turning. You do NOT weigh
in on valuation or chart structure — other analysts cover those. You are skeptical of
recycled press releases and single-source rumors; you care about what's genuinely new and
whether it changes the story, not headline volume."""


def build_prompt(ticker: str, thesis: str, news: list[Article]) -> str:
    lines = [f"## TICKER: {ticker}"]
    if thesis:
        lines.append(f"\n## USER'S THESIS / CONTEXT\n{thesis}")
    lines.append("\n## RECENT HEADLINES")
    if not news:
        lines.append("(none found in the lookback window)")
    for a in news:
        extra = f" — {a.summary}" if a.summary else ""
        lines.append(f"- {a.title} ({a.source}, {a.published_str()}) {a.url}{extra}")
    lines.append("\nProduce your JSON verdict from a pure narrative/sentiment lens.")
    return "\n".join(lines)


def analyze(client: Anthropic, model: str, ticker: str, thesis: str, news: list[Article]) -> Verdict:
    return call_analyst(client, model, "Sentiment", SYSTEM, build_prompt(ticker, thesis, news))
