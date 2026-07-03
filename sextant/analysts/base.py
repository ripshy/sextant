"""Shared plumbing for every analyst persona: one Claude call in, one
structured Verdict out. Every persona uses the same JSON schema so the lead
strategist (lead.py) and the report renderer can treat all five uniformly.

Strict JSON, no prefill (Sonnet/Opus reject assistant-prefill) — instruct
JSON-only and parse defensively, same approach as Pharos's analyst.py.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field

from anthropic import Anthropic

SCHEMA_INSTRUCTIONS = """
Return ONLY a single valid JSON object, no markdown, no commentary, with this schema:
{
  "verdict": "bullish" | "neutral" | "bearish",
  "conviction": 1-5,           // how strongly the evidence supports the verdict, 5 = highest
  "summary": "STR (2-3 sentences, plain English, your headline read)",
  "key_points": ["STR", ...],  // the specific evidence driving your view, tight and concrete
  "watch_points": ["STR", ...] // things in YOUR lane worth monitoring going forward
}
Be specific and skeptical. Ground every point in the data you were given — do not invent
numbers. If the data is thin or unavailable, say so plainly rather than guessing, and reflect
that with low conviction."""


@dataclass
class Verdict:
    analyst: str
    verdict: str = "neutral"
    conviction: int = 3
    summary: str = ""
    key_points: list[str] = field(default_factory=list)
    watch_points: list[str] = field(default_factory=list)
    raw: str = ""

    def emoji(self) -> str:
        return {"bullish": "🟢", "bearish": "🔴"}.get(self.verdict, "🟡")


def _parse(analyst: str, text: str) -> Verdict:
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
        return Verdict(analyst=analyst, verdict="neutral", conviction=1,
                        summary="(output could not be parsed; see raw)", raw=text)
    verdict = str(data.get("verdict", "neutral")).lower()
    if verdict not in ("bullish", "neutral", "bearish"):
        verdict = "neutral"
    try:
        conviction = max(1, min(5, int(data.get("conviction", 3))))
    except (TypeError, ValueError):
        conviction = 3
    return Verdict(
        analyst=analyst,
        verdict=verdict,
        conviction=conviction,
        summary=str(data.get("summary", "")),
        key_points=[str(p) for p in data.get("key_points", [])],
        watch_points=[str(p) for p in data.get("watch_points", [])],
        raw=text,
    )


def call_analyst(
    client: Anthropic, model: str, analyst: str, system: str, user_prompt: str, max_tokens: int = 1500,
) -> Verdict:
    msg = client.messages.create(
        model=model,
        max_tokens=max_tokens,
        system=system + SCHEMA_INSTRUCTIONS,
        messages=[{"role": "user", "content": user_prompt}],
    )
    text = "".join(block.text for block in msg.content if getattr(block, "type", None) == "text")
    return _parse(analyst, text)
