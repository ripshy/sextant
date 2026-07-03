# Sextant

*A navigation instrument for fixing a precise position — Pharos scans the horizon across a
portfolio; Sextant takes a fix on one name at a time.*

A per-ticker research desk. Six specialist analysts each read the same company through a
different lens — independently, in parallel — and a lead strategist synthesizes their
verdicts into one memo that explicitly calls out where the desk disagrees.

**The desk:**
| Analyst | Lane |
|---|---|
| **Fundamentals** | valuation, margins, growth, balance sheet |
| **Technicals** | trend, momentum, moving averages, RSI, volume |
| **Sentiment** | recent news, narrative shifts, catalysts |
| **Macro** | sector positioning, competitive landscape, macro backdrop |
| **Risk** | volatility, drawdown history, beta, balance-sheet fragility |
| **Quant** | return-distribution stats — skew, kurtosis, autocorrelation, Sharpe, percentile rank |

Each files a `bullish` / `neutral` / `bearish` verdict with conviction 1-5, key points, and
watch points — grounded only in the data it was given, staying in its own lane. The **lead**
then reads all six and writes the memo that matters: the synthesis, the bull case, the bear
case, where the analysts genuinely disagree (e.g. "cheap on fundamentals, technically broken"
is a real and common state — the lead calls it out rather than averaging it away), a
deduplicated watch list, and what would change the call.

> Informational tooling only — not investment advice. It never tells you to buy or sell.

![Sextant web app — live desk run](docs/screenshot.png)

---

## Quick start

```bash
cd sextant
python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt

cp .env.example .env        # fill in ANTHROPIC_API_KEY (FINNHUB_API_KEY optional)

python -m sextant.run AAPL
python -m sextant.run AAPL MSFT --thesis "Long-term AI infra compounder play"
python -m sextant.run NVDA --lead-model claude-opus-4-8   # sharper synthesis on names you care about
```

Each run prints the full memo to the terminal and saves it to `reports/TICKER_TIMESTAMP.md`.

## Web app

A terminal-themed browser UI over the same desk — live-streams each analyst's verdict as it
lands, then the full rendered report, plus an `ls`-style blotter over every saved report.

```bash
python -m sextant.web       # -> opens http://127.0.0.1:8420 (green phosphor by default)
```

Type a ticker at the `sextant>` prompt to run the desk (`AAPL --thesis "..." --model sonnet`
works the same as the CLI flags), or:

| command | effect |
|---|---|
| `reports [TICKER]` | list saved reports as a blotter (ticker/verdict/conviction/date/model), optionally filtered |
| `open <ticker\|filename>` | view a saved report — a bare ticker opens its most recent run |
| `clear` | clear the screen |
| the ◐ icon | toggle green/amber phosphor |

`SEXTANT_WEB_HOST` / `SEXTANT_WEB_PORT` env vars override the default `127.0.0.1:8420`.

`--thesis` is optional free text fed to every analyst and the lead — *why* you're looking at
this name, what your read already is. Sharpens relevance the same way Pharos's per-position
notes and sleeve thesis do.

## Tuning knobs (env vars, see `.env.example`)

| var | effect |
|---|---|
| `SEXTANT_MODEL` | model used for the six analysts |
| `SEXTANT_LEAD_MODEL` | model used for the lead synthesis (defaults to `SEXTANT_MODEL`); bump this one for sharper synthesis while keeping analyst passes cheap |
| `SEXTANT_NEWS_DAYS` | news lookback window |
| `SEXTANT_MAX_HEADLINES` | headline cap fed to Sentiment/Macro |
| `FINNHUB_API_KEY` | optional, cleaner deduped news; falls back to Google News RSS |

## Cost

Seven Claude calls per ticker (6 analysts + 1 lead), run concurrently so wall-clock stays low.
Analysts default to `claude-haiku-4-5` — fractions of a cent per ticker. Set
`SEXTANT_LEAD_MODEL=claude-opus-4-8` (or `--lead-model`) to reserve a stronger model for the
synthesis on names you actually care about, while keeping the six analyst passes cheap.

## Files

```
sextant/data/prices.py         # yfinance price history -> technical + risk stats (shared)
sextant/data/fundamentals.py   # yfinance .info -> valuation/growth/balance-sheet snapshot
sextant/data/news.py           # Finnhub / Google News RSS, deduped
sextant/analysts/base.py       # shared Claude call + strict-JSON verdict parsing
sextant/analysts/*.py          # one persona per file — add another by copying the pattern
sextant/lead.py                # reads all verdicts, synthesizes, flags disagreements
sextant/report.py              # renders + saves the Markdown memo
sextant/desk.py                # shared orchestration (data -> 6 analysts -> lead), used by both run.py and web/
sextant/run.py                 # CLI orchestrator (python -m sextant.run TICKER [TICKER...])
sextant/web/server.py          # FastAPI app: WebSocket run-streaming + reports API
sextant/web/static/            # terminal-themed frontend (index.html / app.js / style.css)
```

**Extending:** to add a new analyst (e.g. options flow, insider activity, ESG), copy the
shape of `analysts/sentiment.py` — a `SYSTEM` prompt, a `build_prompt()`, and an `analyze()`
that calls `call_analyst()` — then add it to the `jobs` dict in `run.py`. It'll automatically
show up in the lead's synthesis and the rendered report.

---

*Not affiliated with Anthropic beyond using their public API. Market data and news may be
delayed or wrong. You are responsible for your own decisions.*
