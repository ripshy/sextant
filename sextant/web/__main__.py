"""python -m sextant.web — launches the terminal-themed web UI and opens a
browser tab. Uses the same ANTHROPIC_API_KEY / .env as the CLI."""
from __future__ import annotations

import os
import threading
import webbrowser

import uvicorn


def main() -> None:
    host = os.environ.get("SEXTANT_WEB_HOST", "127.0.0.1")
    port = int(os.environ.get("SEXTANT_WEB_PORT", "8420"))
    url = f"http://{host}:{port}"
    threading.Timer(1.0, lambda: webbrowser.open(url)).start()
    print(f"Sextant web app -> {url}  (Ctrl+C to stop)")
    uvicorn.run("sextant.web.server:app", host=host, port=port, log_level="warning")


if __name__ == "__main__":
    main()
