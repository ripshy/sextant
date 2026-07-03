"""The Lead — reads all analyst verdicts and writes the one memo that
actually matters: where they agree, where they clash, and what that implies.
This is the "developer" role in the room: doesn't generate new opinions from
scratch, synthesizes the desk's.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field

from anthropic import Anthropic

from .analysts.base import Verdict

SYSTEM = """You are the LEAD strategist running this research desk. Specialist analysts
— Fundamentals, Technicals, Sentiment, Macro, Risk, Quant — have each independently filed a
verdict on the same ticker, from their own lane only. Your job is NOT to add another
independent opinion. Your job is to:
  1. weigh what they collectively imply,
  2. explicitly call out where they DISAGREE and what that disagreement means practically
     (e.g. "cheap on fundamentals but technically broken" is a real, common, actionable state),
  3. produce ONE final verdict with your reasoning, and
  4. give a prioritized, deduplicated watch list pulled from all five analysts' watch points.
You never give buy/sell advice — you inform the user's own judgment. Be decisive: waffling
to "neutral" because analysts disagree is a cop-out unless the disagreement is genuinely
irreconcilable, in which case say that plainly and explain what would resolve it.

Return ONLY a single valid JSON object, no markdown, no commentary, with this schema:
{
  "verdict": "bullish" | "neutral" | "bearish",
  "conviction": 1-5,
  "one_liner": "STR (single sentence, the whole memo in one breath)",
  "thesis_summary": "STR (one tight paragraph)",
  "bull_case": ["STR", ...],
  "bear_case": ["STR", ...],
  "key_disagreements": [
    {"between": "STR (e.g. 'Fundamentals vs. Technicals')", "tension": "STR (what they disagree on)",
     "read": "STR (your call on how to weigh it)"}
  ],
  "watch_points": ["STR", ...],
  "what_would_change_my_mind": ["STR", ...]
}"""


@dataclass
class FinalReport:
    verdict: str = "neutral"
    conviction: int = 3
    one_liner: str = ""
    thesis_summary: str = ""
    bull_case: list[str] = field(default_factory=list)
    bear_case: list[str] = field(default_factory=list)
    key_disagreements: list[dict] = field(default_factory=list)
    watch_points: list[str] = field(default_factory=list)
    what_would_change_my_mind: list[str] = field(default_factory=list)
    raw: str = ""

    def emoji(self) -> str:
        return {"bullish": "🟢", "bearish": "🔴"}.get(self.verdict, "🟡")


def _parse(text: str) -> FinalReport:
    cleaned = text.strip()
    if cleaned.startswith("```"):
        cleaned = cleaned.split("```", 2)[1]
        if cleaned.lstrip().lower().startswith("json"):
            cleaned = cleaned.lstrip()[4:]
    start, end = cleaned.find("{"), cleaned.rfind("}")
    if start != -1 and end != -1:
        cleaned = cleaned[start : end + 1]
    try:
        data = json.loads(cleaned)
    except Exception:
        return FinalReport(
            conviction=1,
            one_liner="(lead synthesis could not be parsed; see raw)",
            raw=text,
        )
    verdict = str(data.get("verdict", "neutral")).lower()
    if verdict not in ("bullish", "neutral", "bearish"):
        verdict = "neutral"
    try:
        conviction = max(1, min(5, int(data.get("conviction", 3))))
    except (TypeError, ValueError):
        conviction = 3
    return FinalReport(
        verdict=verdict,
        conviction=conviction,
        one_liner=str(data.get("one_liner", "")),
        thesis_summary=str(data.get("thesis_summary", "")),
        bull_case=[str(p) for p in data.get("bull_case", [])],
        bear_case=[str(p) for p in data.get("bear_case", [])],
        key_disagreements=list(data.get("key_disagreements", [])),
        watch_points=[str(p) for p in data.get("watch_points", [])],
        what_would_change_my_mind=[str(p) for p in data.get("what_would_change_my_mind", [])],
        raw=text,
    )


def _build_prompt(ticker: str, company_name: str, thesis: str, verdicts: dict[str, Verdict]) -> str:
    lines = [f"## TICKER: {ticker} ({company_name})"]
    if thesis:
        lines.append(f"\n## USER'S THESIS / CONTEXT\n{thesis}")
    lines.append("\n## ANALYST VERDICTS")
    for name, v in verdicts.items():
        lines.append(f"\n### {name} — {v.emoji()} {v.verdict.upper()} (conviction {v.conviction}/5)")
        lines.append(v.summary)
        if v.key_points:
            lines.append("Key points:")
            for p in v.key_points:
                lines.append(f"  - {p}")
        if v.watch_points:
            lines.append("Watch points:")
            for p in v.watch_points:
                lines.append(f"  - {p}")
    lines.append("\nProduce the final JSON synthesis memo.")
    return "\n".join(lines)


def synthesize(
    client: Anthropic, model: str, ticker: str, company_name: str, thesis: str, verdicts: dict[str, Verdict],
) -> FinalReport:
    msg = client.messages.create(
        model=model,
        max_tokens=4096,
        system=SYSTEM,
        messages=[{"role": "user", "content": _build_prompt(ticker, company_name, thesis, verdicts)}],
    )
    text = "".join(block.text for block in msg.content if getattr(block, "type", None) == "text")
    return _parse(text)
