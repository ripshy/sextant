"""Renders the desk's output — five analyst memos plus the lead's synthesis —
into one Markdown report, printed to the terminal and saved under reports/.
"""
from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path

from .analysts.base import Verdict
from .lead import FinalReport


def render_markdown(
    ticker: str, company_name: str, thesis: str, verdicts: dict[str, Verdict], final: FinalReport,
    model: str = "", lead_model: str = "",
) -> str:
    now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    lines = [
        f"# {ticker} — {company_name or ticker}",
        f"*Sextant research desk · {now}*",
    ]
    if model:
        model_line = f"*model: {model}*" if model == lead_model or not lead_model else f"*model: {model} · lead: {lead_model}*"
        lines.append(model_line)
    lines += [
        "",
        f"## {final.emoji()} {final.verdict.upper()} — conviction {final.conviction}/5",
        f"**{final.one_liner}**" if final.one_liner else "",
        "",
    ]
    if thesis:
        lines += ["## Your thesis / context", thesis, ""]

    lines += ["## Synthesis", final.thesis_summary, ""]

    if final.bull_case:
        lines.append("### Bull case")
        lines += [f"- {p}" for p in final.bull_case]
        lines.append("")
    if final.bear_case:
        lines.append("### Bear case")
        lines += [f"- {p}" for p in final.bear_case]
        lines.append("")
    if final.key_disagreements:
        lines.append("### Where the desk disagrees")
        for d in final.key_disagreements:
            lines.append(f"- **{d.get('between', '')}** — {d.get('tension', '')}")
            if d.get("read"):
                lines.append(f"  - *Lead's read:* {d['read']}")
        lines.append("")
    if final.watch_points:
        lines.append("### Watch points")
        lines += [f"- {p}" for p in final.watch_points]
        lines.append("")
    if final.what_would_change_my_mind:
        lines.append("### What would change this call")
        lines += [f"- {p}" for p in final.what_would_change_my_mind]
        lines.append("")

    lines.append("---\n")
    lines.append("## Analyst desk (detail)\n")
    for name, v in verdicts.items():
        lines.append(f"### {v.emoji()} {name} — {v.verdict.upper()} (conviction {v.conviction}/5)")
        lines.append(v.summary)
        if v.key_points:
            lines.append("")
            lines += [f"- {p}" for p in v.key_points]
        if v.watch_points:
            lines.append("")
            lines.append("_Watching:_ " + "; ".join(v.watch_points))
        lines.append("")

    lines.append(
        "---\n*Informational tooling only — not investment advice. Sextant never tells you "
        "to buy or sell. Market data and news may be delayed or wrong.*"
    )
    return "\n".join(lines)


def save_report(ticker: str, content: str, out_dir: str = "reports") -> Path:
    Path(out_dir).mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    path = Path(out_dir) / f"{ticker.upper()}_{stamp}.md"
    path.write_text(content, encoding="utf-8")
    return path
