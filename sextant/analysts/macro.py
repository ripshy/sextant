"""The Macro/Sector Analyst — where this name sits in its sector and the
macro backdrop. Leans more on the model's own trained knowledge of the sector
and competitive landscape than on fetched data, since Sextant doesn't pull a
full peer-comp dataset — it's told what sector/industry Yahoo assigns and the
same recent headlines the Sentiment analyst sees, then reasons from there."""
from __future__ import annotations

from anthropic import Anthropic

from ..data.fundamentals import FundamentalSnapshot
from ..data.news import Article
from .base import Verdict, call_analyst

SYSTEM = """You are a buy-side MACRO/SECTOR analyst. Your lane: where this company sits
within its sector and competitive landscape, sector-level tailwinds/headwinds, cyclicality,
and how the current macro backdrop (rates, consumer health, capex cycles, regulation as
relevant) is likely to help or hurt this specific business relative to its peers. You do NOT
weigh in on this company's own valuation multiples or its chart — other analysts cover those.
Name specific peers or sector dynamics where relevant rather than speaking in generalities."""


def build_prompt(ticker: str, thesis: str, fundamentals: FundamentalSnapshot, news: list[Article]) -> str:
    lines = [f"## TICKER: {ticker}"]
    if thesis:
        lines.append(f"\n## USER'S THESIS / CONTEXT\n{thesis}")
    lines.append(
        f"\n## SECTOR CLASSIFICATION\nSector: {fundamentals.sector or 'n/a'}\n"
        f"Industry: {fundamentals.industry or 'n/a'}"
    )
    lines.append("\n## RECENT HEADLINES (may include sector-relevant items)")
    if not news:
        lines.append("(none found in the lookback window)")
    for a in news[:10]:
        lines.append(f"- {a.title} ({a.source}, {a.published_str()})")
    lines.append(
        "\nProduce your JSON verdict from a pure sector/macro lens: how is this company "
        "positioned within its sector right now, and what macro forces most affect it?"
    )
    return "\n".join(lines)


def analyze(
    client: Anthropic, model: str, ticker: str, thesis: str,
    fundamentals: FundamentalSnapshot, news: list[Article],
) -> Verdict:
    return call_analyst(client, model, "Macro", SYSTEM, build_prompt(ticker, thesis, fundamentals, news))
