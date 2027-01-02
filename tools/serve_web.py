"""
Shows the website on this computer, at http://localhost:8000

    python tools/serve_web.py
    python tools/serve_web.py --no-threads    as on a host that doesn't allow threads

Build it first with tools/build_web.py. It sends the same headers as the real host,
which reads them from web/_headers.
"""
import argparse
import http.server
import pathlib

WEB = pathlib.Path(__file__).resolve().parent.parent / "web"


def siteHeaders(threads=True):
    """The (name, value) pairs in web/_headers. Browsers only allow threads with the Cross-Origin ones."""
    lines = (WEB / "_headers").read_text(encoding="utf-8").splitlines()
    headers = [tuple(line.strip().split(": ", 1)) for line in lines if line.startswith(" ")]
    return [(name, value) for name, value in headers if threads or not name.startswith("Cross-Origin")]


class Handler(http.server.SimpleHTTPRequestHandler):
    site_headers = []
    protocol_version = "HTTP/1.1"  # so that browsers can use a connection for more than one file
    # Windows can have other types registered for these, which browsers would refuse.
    extensions_map = {".html": "text/html; charset=utf-8", ".css": "text/css", ".js": "text/javascript",
                      ".svg": "image/svg+xml", ".wasm": "application/wasm", "": "application/octet-stream"}

    def __init__(self, *args):
        super().__init__(*args, directory=str(WEB))

    def end_headers(self):
        for name, value in self.site_headers:
            self.send_header(name, value)
        self.send_header("Cache-Control", "no-cache")  # so that changes show up at once
        super().end_headers()

    def log_request(self, code="-", size="-"):
        if int(code) >= 400:
            super().log_request(code, size)


class Server(http.server.ThreadingHTTPServer):
    request_queue_size = 128  # with the usual 5, it refuses files when a busy computer asks for many at once


def makeServer(port, threads=True):
    """Serves the site with serve_forever(). Port 0 picks a free one, which is then in server_port."""
    handler = type("SiteHandler", (Handler,), {"site_headers": siteHeaders(threads)})
    return Server(("localhost", port), handler)


def main():
    parser = argparse.ArgumentParser(description="Shows the website on this computer.")
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument("--no-threads", action="store_true", help="leave out what browsers need to allow threads")
    args = parser.parse_args()
    with makeServer(args.port, threads=not args.no_threads) as server:
        print(f"http://localhost:{args.port}", flush=True)
        server.serve_forever()


if __name__ == "__main__":
    main()
