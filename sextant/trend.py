"""Trend synthesis — reads this ticker's own history of past desk runs and
writes a short read on what's actually SHIFTING between them. Not a seventh
analyst opinion on the company; a diff over time of the desk's own verdicts.
"""
from __future__ import annotations

from anthropic import Anthropic

SYSTEM = """You are reviewing a TIME SERIES of this research desk's own past verdicts on
ONE ticker, oldest first. Your job is NOT to re-analyze the company — it's to identify what
is actually SHIFTING between runs: which analysts flipped verdict, whether conviction is
strengthening or weakening (overall and per-analyst), and whether the lead's call is
becoming more or less confident over time. Be concrete: name the analyst and the shift
(e.g. "Sentiment moved neutral -> bullish between the 07-01 and 07-03 runs"). If nothing
meaningfully changed, say so plainly rather than manufacturing a narrative. 2-4 sentences,
plain text, no markdown, no JSON."""


def _build_prompt(ticker: str, runs: list[dict]) -> str:
    lines = [f"## {ticker} — desk history, oldest to newest"]
    for r in runs:
        lines.append(f"\n### {r.get('date', '?')} (model: {r.get('model') or 'n/a'})")
        lines.append(
            f"Lead: {r.get('emoji', '')} {(r.get('verdict') or 'n/a').upper()} "
            f"(conviction {r.get('conviction', '?')}/5)"
        )
        for name, a in r.get("analysts", {}).items():
            lines.append(
                f"  {name}: {a.get('emoji', '')} {(a.get('verdict') or 'n/a').upper()} "
                f"({a.get('conviction', '?')}/5)"
            )
    lines.append("\nWhat's actually shifting between these runs?")
    return "\n".join(lines)


def synthesize_trend(client: Anthropic, model: str, ticker: str, runs: list[dict]) -> str:
    msg = client.messages.create(
        model=model,
        max_tokens=400,
        system=SYSTEM,
        messages=[{"role": "user", "content": _build_prompt(ticker, runs)}],
    )
    return "".join(b.text for b in msg.content if getattr(b, "type", None) == "text").strip()
