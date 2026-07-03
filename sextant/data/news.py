"""News fetch, same two-backend pattern as Pharos:

  1. Finnhub company-news  (better quality) — used if FINNHUB_API_KEY is set.
  2. Google News RSS       (no API key)     — default fallback.

Returns newest-first, deduped by URL. Failures degrade to an empty list.
"""
from __future__ import annotations

import os
import time
import urllib.parse
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

import feedparser
import requests


@dataclass
class Article:
    title: str
    url: str
    source: str
    published: datetime | None
    summary: str = ""

    def published_str(self) -> str:
        return self.published.strftime("%Y-%m-%d %H:%M") if self.published else "n/a"


def _within(dt: datetime | None, cutoff: datetime) -> bool:
    return dt is None or dt >= cutoff


def _finnhub(ticker: str, cutoff: datetime, lookback_days: int, cap: int, key: str) -> list[Article]:
    today = datetime.now(timezone.utc).date()
    frm = (today - timedelta(days=lookback_days)).isoformat()
    url = "https://finnhub.io/api/v1/company-news"
    params = {"symbol": ticker.upper(), "from": frm, "to": today.isoformat(), "token": key}
    r = requests.get(url, params=params, timeout=20)
    r.raise_for_status()
    arts: list[Article] = []
    for item in r.json():
        dt = datetime.fromtimestamp(item["datetime"], tz=timezone.utc) if item.get("datetime") else None
        if not _within(dt, cutoff):
            continue
        arts.append(Article(
            title=item.get("headline", "").strip(),
            url=item.get("url", ""),
            source=item.get("source", "Finnhub"),
            published=dt,
            summary=(item.get("summary", "") or "")[:400],
        ))
    return arts[:cap]


def _google_rss(query: str, cutoff: datetime, lookback_days: int, cap: int) -> list[Article]:
    q = urllib.parse.quote_plus(f"{query} when:{lookback_days}d")
    url = f"https://news.google.com/rss/search?q={q}&hl=en-US&gl=US&ceid=US:en"
    feed = feedparser.parse(url)
    arts: list[Article] = []
    for e in feed.entries:
        dt = None
        if getattr(e, "published_parsed", None):
            dt = datetime.fromtimestamp(time.mktime(e.published_parsed), tz=timezone.utc)
        if not _within(dt, cutoff):
            continue
        source = ""
        if getattr(e, "source", None) and getattr(e.source, "title", None):
            source = e.source.title
        arts.append(Article(
            title=getattr(e, "title", "").strip(),
            url=getattr(e, "link", ""),
            source=source or "Google News",
            published=dt,
            summary="",
        ))
    return arts[:cap]


def get_news(ticker: str, company_name: str, lookback_days: int, cap: int) -> list[Article]:
    cutoff = datetime.now(timezone.utc) - timedelta(days=lookback_days)
    key = os.environ.get("FINNHUB_API_KEY")
    query = company_name.strip() if company_name.strip() else f"{ticker} stock"
    try:
        arts = _finnhub(ticker, cutoff, lookback_days, cap, key) if key else _google_rss(query, cutoff, lookback_days, cap)
    except Exception:  # noqa: BLE001 — degrade, don't crash
        arts = []

    seen: set[str] = set()
    deduped: list[Article] = []
    for a in sorted(arts, key=lambda x: x.published or datetime.min.replace(tzinfo=timezone.utc), reverse=True):
        if a.url and a.url not in seen:
            seen.add(a.url)
            deduped.append(a)
    return deduped[:cap]
