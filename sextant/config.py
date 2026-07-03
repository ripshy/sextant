"""Environment/config loading. No portfolio file needed — Sextant is a per-ticker
deep dive, invoked with a ticker (and optionally a thesis note) on the command line."""
from __future__ import annotations

import os
from dataclasses import dataclass

from anthropic import Anthropic
from dotenv import load_dotenv

load_dotenv()


@dataclass
class Settings:
    model: str = "claude-haiku-4-5"
    lead_model: str = ""
    news_lookback_days: int = 10
    max_headlines: int = 15

    def synthesis_model(self) -> str:
        # Lets you run analysts on a cheaper/faster model and reserve a stronger
        # one for the lead synthesis, e.g. SEXTANT_LEAD_MODEL=claude-opus-4-8.
        return self.lead_model or self.model


def get_settings() -> Settings:
    return Settings(
        model=os.environ.get("SEXTANT_MODEL", "claude-haiku-4-5"),
        lead_model=os.environ.get("SEXTANT_LEAD_MODEL", ""),
        news_lookback_days=int(os.environ.get("SEXTANT_NEWS_DAYS", "10")),
        max_headlines=int(os.environ.get("SEXTANT_MAX_HEADLINES", "15")),
    )


def get_client() -> Anthropic:
    key = os.environ.get("ANTHROPIC_API_KEY")
    if not key:
        raise RuntimeError("ANTHROPIC_API_KEY not set — copy .env.example to .env and fill it in.")
    return Anthropic(api_key=key)
