"""Serve the monitor locally: python dashboard/serve.py, then open http://127.0.0.1:8765.

Optional. The same page also runs privately on a hosted page. Served here, it reads the training data from the repo's
`live` branch on GitHub, so it works from any browser or phone without this server.
"""
import argparse
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

HERE = Path(__file__).resolve().parent

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8765)
    args = parser.parse_args()
    with ThreadingHTTPServer(("127.0.0.1", args.port), partial(SimpleHTTPRequestHandler, directory=HERE)) as server:
        print(f"Monitor: http://127.0.0.1:{server.server_port}", flush=True)
        server.serve_forever()
