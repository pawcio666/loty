"""Lokalny serwer panelu: serwuje docs/ i obsługuje wyszukiwanie od ręki (/api/search)."""

from __future__ import annotations

import json
import webbrowser
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer

from . import ROOT, search

PORT = 8765


class Handler(SimpleHTTPRequestHandler):
    def do_POST(self):
        if self.path != "/api/search":
            self.send_error(404)
            return
        try:
            body = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))) or b"{}")
            if body.get("tryb") == "dokadkolwiek":
                res = search.anywhere(
                    body.get("z", "PL"), body["od"], body["do"], body.get("pobyt") or None,
                    float(body["max_cena"]) if body.get("max_cena") else None,
                )
            else:
                res = search.run(
                    body.get("z", "PL"), body["do"], body["data"], body.get("powrot") or None,
                    int(body.get("elastycznie") or 0), bool(body.get("przesiadki", True)),
                    None if body.get("max_przesiadek") in (None, "") else int(body["max_przesiadek"]),
                )
            payload, code = json.dumps(res, ensure_ascii=False).encode("utf-8"), 200
        except Exception as e:
            payload, code = json.dumps({"error": str(e)}, ensure_ascii=False).encode("utf-8"), 400
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)

    def end_headers(self):
        self.send_header("Cache-Control", "no-store")
        super().end_headers()

    def log_message(self, fmt, *args):
        if "/api/" in (args[0] if args else ""):
            super().log_message(fmt, *args)


def serve(open_browser: bool = True):
    handler = partial(Handler, directory=str(ROOT / "docs"))
    httpd = ThreadingHTTPServer(("127.0.0.1", PORT), handler)
    url = f"http://localhost:{PORT}"
    print(f"Panel działa: {url}  (Ctrl+C aby zakończyć)")
    if open_browser:
        webbrowser.open(url)
    httpd.serve_forever()
