"""Sextant web app — a terminal-styled front end over the same run_desk()
orchestration the CLI uses. WebSocket streams live per-analyst progress as
each of the six parallel Claude calls lands, then the lead synthesis, then
the full rendered report — mirroring what run.py already prints to stderr,
just structured as JSON events instead of print() lines.
"""
from __future__ import annotations

import asyncio
import json
import re
from pathlib import Path

from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse, JSONResponse, PlainTextResponse
from fastapi.staticfiles import StaticFiles

from ..config import get_client, get_settings
from ..desk import run_desk
from ..trend import synthesize_trend

APP_DIR = Path(__file__).resolve().parent
STATIC_DIR = APP_DIR / "static"
REPORTS_DIR = Path("reports")

MODEL_ALIASES = {
    "haiku": "claude-haiku-4-5",
    "sonnet": "claude-sonnet-4-6",
    "opus": "claude-opus-4-8",
}

app = FastAPI(title="Sextant")


def _resolve_model(name: str | None, default: str) -> str:
    if not name:
        return default
    return MODEL_ALIASES.get(name.lower(), name)


_TICKER_RE = re.compile(r"^#\s+(\S+)\s+—")
_DATE_RE = re.compile(r"^\*Sextant research desk · (.+?)\*$")
_VERDICT_RE = re.compile(r"^##\s+(\S+)\s+(BULLISH|NEUTRAL|BEARISH)\s+—\s+conviction\s+(\d+)/5", re.IGNORECASE)
_MODEL_RE = re.compile(r"^\*model: (.+?)\*$")
_ANALYST_RE = re.compile(
    r"^###\s+(\S+)\s+([A-Za-z]+)\s+—\s+(BULLISH|NEUTRAL|BEARISH)\s+\(conviction\s+(\d+)/5\)$",
    re.IGNORECASE,
)


def _parse_report_header(text: str) -> dict:
    ticker = date = model = verdict = emoji = None
    conviction = None
    for line in text.splitlines()[:12]:
        if ticker is None and (m := _TICKER_RE.match(line)):
            ticker = m.group(1)
        elif date is None and (m := _DATE_RE.match(line)):
            date = m.group(1)
        elif model is None and (m := _MODEL_RE.match(line)):
            model = m.group(1)
        elif verdict is None and (m := _VERDICT_RE.match(line)):
            emoji, verdict, conviction = m.group(1), m.group(2).lower(), int(m.group(3))
    return {
        "ticker": ticker, "date": date, "model": model,
        "verdict": verdict, "emoji": emoji, "conviction": conviction,
    }


def _parse_full_report(text: str) -> dict:
    """Header fields plus every per-analyst verdict line (### EMOJI Name — VERDICT (conviction N/5))."""
    header = _parse_report_header(text[:2000])
    analysts: dict[str, dict] = {}
    for line in text.splitlines():
        m = _ANALYST_RE.match(line.strip())
        if m:
            emoji, name, verdict, conviction = m.groups()
            analysts[name] = {"emoji": emoji, "verdict": verdict.lower(), "conviction": int(conviction)}
    header["analysts"] = analysts
    return header


@app.get("/")
def index():
    return FileResponse(STATIC_DIR / "index.html")


@app.get("/api/reports")
def list_reports():
    REPORTS_DIR.mkdir(exist_ok=True)
    files = sorted(REPORTS_DIR.glob("*.md"), key=lambda p: p.stat().st_mtime, reverse=True)
    out = []
    for f in files:
        header = _parse_report_header(f.read_text(encoding="utf-8")[:2000])
        out.append({"name": f.name, "size": f.stat().st_size, **header})
    return out


@app.get("/api/reports/{name}")
def get_report(name: str):
    if "/" in name or "\\" in name or ".." in name or not name.endswith(".md"):
        return JSONResponse({"error": "invalid report name"}, status_code=400)
    path = REPORTS_DIR / name
    if not path.is_file():
        return JSONResponse({"error": "not found"}, status_code=404)
    return PlainTextResponse(path.read_text(encoding="utf-8"))


@app.get("/api/compare/{ticker}")
def compare_ticker(ticker: str, n: int = 5):
    REPORTS_DIR.mkdir(exist_ok=True)
    files = sorted(REPORTS_DIR.glob("*.md"), key=lambda p: p.stat().st_mtime)  # oldest first
    matches: list[dict] = []
    for f in files:
        text = f.read_text(encoding="utf-8")
        header = _parse_report_header(text[:2000])
        if (header.get("ticker") or "").upper() == ticker.upper():
            full = _parse_full_report(text)
            full["name"] = f.name
            matches.append(full)
    matches = matches[-max(n, 2):]

    if len(matches) < 2:
        return {"ticker": ticker.upper(), "runs": matches, "trend": None}

    settings = get_settings()
    try:
        trend_text = synthesize_trend(get_client(), settings.model, ticker.upper(), matches)
    except Exception as exc:  # noqa: BLE001 — the table is still useful even if the trend call fails
        return {"ticker": ticker.upper(), "runs": matches, "trend": None, "trend_error": str(exc)}
    return {"ticker": ticker.upper(), "runs": matches, "trend": trend_text}


@app.websocket("/ws/run")
async def ws_run(websocket: WebSocket) -> None:
    await websocket.accept()
    try:
        req = json.loads(await websocket.receive_text())
    except Exception:
        await websocket.close(code=1003)
        return

    ticker = str(req.get("ticker", "")).strip().upper()
    thesis = str(req.get("thesis", "")).strip()
    if not ticker:
        await websocket.send_json({"type": "error", "text": "no ticker given"})
        await websocket.close()
        return

    settings = get_settings()
    model = _resolve_model(req.get("model"), settings.model)
    lead_model = _resolve_model(req.get("lead_model"), settings.synthesis_model())

    loop = asyncio.get_running_loop()
    queue: asyncio.Queue = asyncio.Queue()

    def on_progress(event: str, payload: dict) -> None:
        asyncio.run_coroutine_threadsafe(queue.put({"type": event, **payload}), loop)

    async def worker() -> None:
        try:
            client = get_client()
            result = await loop.run_in_executor(
                None,
                lambda: run_desk(
                    client, model, lead_model, ticker, thesis,
                    settings.news_lookback_days, settings.max_headlines,
                    "reports", on_progress,
                ),
            )
            await queue.put({"type": "report", **result})
        except Exception as exc:  # noqa: BLE001 — surface to the client, don't crash the server
            await queue.put({"type": "error", "text": str(exc)})
        finally:
            await queue.put({"type": "done"})

    task = asyncio.ensure_future(worker())
    try:
        while True:
            msg = await queue.get()
            await websocket.send_json(msg)
            if msg["type"] in ("done", "error"):
                break
    except WebSocketDisconnect:
        pass
    finally:
        task.cancel()
        try:
            await websocket.close()
        except Exception:  # noqa: BLE001 — already closed by the client
            pass


app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")
