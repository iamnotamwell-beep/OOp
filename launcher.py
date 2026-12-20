"""One-click desktop launcher for the E FUN local web application.

This file is packaged as a Windows executable by PyInstaller. It starts the
FastAPI server on localhost and opens the default browser automatically.
Close this console window (or press Ctrl+C) to stop the local server.
"""
from __future__ import annotations

import json
import socket
import threading
import time
import urllib.error
import urllib.request
import webbrowser

import uvicorn
from backend.main import app

HOST = "127.0.0.1"
PREFERRED_PORT = 8000


def find_existing_port() -> int | None:
    """Reuse a running E FUN instance instead of starting a second server."""
    for port in range(PREFERRED_PORT, PREFERRED_PORT + 21):
        try:
            with urllib.request.urlopen(f"http://{HOST}:{port}/api/health", timeout=0.25) as response:
                payload = json.loads(response.read().decode("utf-8"))
                if response.status == 200 and payload.get("service") == "efun-api":
                    return port
        except (OSError, ValueError, urllib.error.URLError):
            continue
    return None


def choose_port() -> int:
    """Use the familiar port when free; otherwise choose a free local port."""
    for port in range(PREFERRED_PORT, PREFERRED_PORT + 21):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
            try:
                sock.bind((HOST, port))
                return port
            except OSError:
                continue
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind((HOST, 0))
        return int(sock.getsockname()[1])


def open_browser_when_ready(url: str) -> None:
    health_url = f"{url}/api/health"
    for _ in range(90):
        try:
            with urllib.request.urlopen(health_url, timeout=1.0) as response:
                if response.status == 200:
                    webbrowser.open_new_tab(url)
                    print(f"Browser opened: {url}")
                    return
        except (OSError, urllib.error.URLError):
            time.sleep(0.5)
    print("The server did not become ready in time. Open this address manually:")
    print(url)


def main() -> None:
    existing_port = find_existing_port()
    if existing_port is not None:
        existing_url = f"http://{HOST}:{existing_port}"
        print(f"E FUN is already running: {existing_url}")
        webbrowser.open_new_tab(existing_url)
        return

    port = choose_port()
    url = f"http://{HOST}:{port}"
    print("=" * 58)
    print(" E FUN — Fandom Forum")
    print(" Local application server is starting...")
    print(f" Address: {url}")
    print(" Close this window to stop E FUN.")
    print("=" * 58)

    threading.Thread(target=open_browser_when_ready, args=(url,), daemon=True).start()
    uvicorn.run(
        app,
        host=HOST,
        port=port,
        log_level="warning",
        access_log=False,
        lifespan="on",
    )


if __name__ == "__main__":
    main()
