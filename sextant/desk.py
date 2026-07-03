"""Shared orchestration for the six-analyst desk + lead synthesis. Both the
CLI (run.py) and the web app (web/server.py) call run_desk() so there's one
source of truth for "what a run actually does" — only how progress gets
reported (stderr prints vs. websocket messages) differs.
"""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from typing import Callable

from anthropic import Anthropic

from . import lead, report
from .analysts import fundamentals as fundamentals_analyst
from .analysts import macro as macro_analyst
from .analysts import quant as quant_analyst
from .analysts import risk as risk_analyst
from .analysts import sentiment as sentiment_analyst
from .analysts import technicals as technicals_analyst
from .analysts.base import Verdict
from .lead import FinalReport

ProgressCB = Callable[[str, dict], None]


def _emit(cb: ProgressCB | None, event: str, **payload) -> None:
    if cb is not None:
        cb(event, payload)


def run_desk(
    client: Anthropic, model: str, lead_model: str, ticker: str, thesis: str,
    news_days: int, max_headlines: int, out_dir: str = "reports",
    on_progress: ProgressCB | None = None,
) -> dict:
    from .data import fundamentals as fundamentals_data
    from .data import news as news_data
    from .data import prices as prices_data

    ticker = ticker.upper()
    _emit(on_progress, "fetch_start", ticker=ticker)
    snapshot = prices_data.get_snapshot(ticker)
    fnd = fundamentals_data.get_fundamentals(ticker)
    company_name = fnd.company_name or ticker
    news = news_data.get_news(ticker, company_name, news_days, max_headlines)
    _emit(on_progress, "fetch_done", ticker=ticker, company_name=company_name)

    jobs = {
        "Fundamentals": lambda: fundamentals_analyst.analyze(client, model, ticker, thesis, fnd),
        "Technicals": lambda: technicals_analyst.analyze(client, model, ticker, thesis, snapshot),
        "Sentiment": lambda: sentiment_analyst.analyze(client, model, ticker, thesis, news),
        "Macro": lambda: macro_analyst.analyze(client, model, ticker, thesis, fnd, news),
        "Risk": lambda: risk_analyst.analyze(client, model, ticker, thesis, snapshot, fnd),
        "Quant": lambda: quant_analyst.analyze(client, model, ticker, thesis, snapshot),
    }
    _emit(on_progress, "analysts_start", names=list(jobs.keys()))
    verdicts: dict[str, Verdict] = {}
    with ThreadPoolExecutor(max_workers=6) as pool:
        futures = {pool.submit(job): name for name, job in jobs.items()}
        for fut in futures:
            name = futures[fut]
            v = fut.result()
            verdicts[name] = v
            _emit(
                on_progress, "analyst_done", name=name, verdict=v.verdict,
                conviction=v.conviction, emoji=v.emoji(), summary=v.summary,
            )
    # Preserve a stable display order regardless of completion order.
    verdicts = {name: verdicts[name] for name in jobs if name in verdicts}

    _emit(on_progress, "lead_start")
    final: FinalReport = lead.synthesize(client, lead_model, ticker, company_name, thesis, verdicts)
    _emit(
        on_progress, "lead_done", verdict=final.verdict, conviction=final.conviction,
        emoji=final.emoji(), one_liner=final.one_liner,
    )

    content = report.render_markdown(ticker, company_name, thesis, verdicts, final, model, lead_model)
    path = report.save_report(ticker, content, out_dir)
    _emit(on_progress, "saved", path=str(path))

    return {
        "ticker": ticker,
        "company_name": company_name,
        "content": content,
        "path": str(path),
        "final": {
            "verdict": final.verdict,
            "conviction": final.conviction,
            "emoji": final.emoji(),
            "one_liner": final.one_liner,
        },
    }
