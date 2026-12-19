"""Text Analyzer.
Start the web app:  python run.py [--port 8000] [--no-browser]"""
from __future__ import annotations

import argparse
import socket
import threading
import webbrowser


def port_is_free(host: str, port: int) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        return s.connect_ex((host, port)) != 0


def main() -> None:
    parser = argparse.ArgumentParser(description="Text Analyzer web server")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument("--no-browser", action="store_true")
    args = parser.parse_args()

    port = args.port
    for candidate in range(args.port, args.port + 20):
        if port_is_free(args.host, candidate):
            port = candidate
            break
    else:
        raise SystemExit(f"No free port found in {args.port}-{args.port + 19}.")
    if port != args.port:
        print(f"Port {args.port} is busy, using {port} instead.")

    url = f"http://{args.host}:{port}"
    print(f"Text Analyzer running at {url}  (press Ctrl+C to stop)")
    if not args.no_browser:
        threading.Timer(1.5, lambda: webbrowser.open(url)).start()

    import uvicorn

    uvicorn.run("app.main:app", host=args.host, port=port, log_level="info")


if __name__ == "__main__":
    main()
