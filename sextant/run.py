"""Sextant — a per-ticker research desk. Six analysts (fundamentals,
technicals, sentiment, macro, risk, quant) each file an independent verdict;
the lead strategist synthesizes them into one memo, explicitly calling out
where the desk disagrees.

Usage:
    python -m sextant.run AAPL
    python -m sextant.run AAPL MSFT --thesis "Long-term AI infra compounder play"
    python -m sextant.run NVDA --model claude-haiku-4-5
"""
from __future__ import annotations

import argparse
import sys

# Windows consoles often default to a codepage (cp1252/cp437) that can't encode
# the emoji/arrows in our reports; force UTF-8 so `python -m sextant.run` doesn't
# crash mid-report on a plain Windows terminal.
for _stream in (sys.stdout, sys.stderr):
    if hasattr(_stream, "reconfigure"):
        _stream.reconfigure(encoding="utf-8", errors="replace")

from anthropic import Anthropic

from .config import get_client, get_settings
from .desk import run_desk


def _cli_progress(ticker: str):
    def on_progress(event: str, payload: dict) -> None:
        if event == "fetch_start":
            print(f"[{ticker}] pulling price history, fundamentals, and news...", file=sys.stderr)
        elif event == "analysts_start":
            print(f"[{ticker}] desk convening — {len(payload['names'])} analysts...", file=sys.stderr)
        elif event == "lead_start":
            print(f"[{ticker}] lead synthesizing...", file=sys.stderr)
        elif event == "saved":
            print(f"[{ticker}] saved -> {payload['path']}", file=sys.stderr)

    return on_progress


def run_one(
    client: Anthropic, model: str, lead_model: str, ticker: str, thesis: str,
    news_days: int, max_headlines: int, out_dir: str = "reports",
) -> str:
    result = run_desk(
        client, model, lead_model, ticker, thesis, news_days, max_headlines, out_dir,
        on_progress=_cli_progress(ticker.upper()),
    )
    return result["content"]


def main() -> None:
    parser = argparse.ArgumentParser(description="Sextant — per-ticker analyst desk")
    parser.add_argument("tickers", nargs="+", help="one or more tickers, e.g. AAPL MSFT")
    parser.add_argument("--thesis", default="", help="your thesis/context, fed to every analyst")
    parser.add_argument("--model", default=None, help="override the analyst model")
    parser.add_argument("--lead-model", default=None, help="override the lead synthesis model")
    parser.add_argument("--news-days", type=int, default=None, help="news lookback window in days")
    parser.add_argument("--out", default="reports", help="output directory for saved reports")
    args = parser.parse_args()

    settings = get_settings()
    model = args.model or settings.model
    lead_model = args.lead_model or settings.synthesis_model()
    news_days = args.news_days or settings.news_lookback_days
    client = get_client()

    for ticker in args.tickers:
        content = run_one(
            client, model, lead_model, ticker, args.thesis, news_days, settings.max_headlines, args.out,
        )
        print("\n" + content + "\n")


if __name__ == "__main__":
    main()
