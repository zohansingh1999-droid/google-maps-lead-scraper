"""Extension <-> GUI link: a tiny local server (listens on 127.0.0.1 only)."""
import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import enrich


def make_server(on_urls, status_fn, ports=range(8765, 8771)):
    """on_urls(urls:list[str], done:bool) -> None (called from any thread). status_fn() -> dict.
    Returns (server, port) or (None, None)."""

    class H(BaseHTTPRequestHandler):
        def _send(self, code, obj=None):
            body = json.dumps(obj or {}).encode()
            self.send_response(code)
            self.send_header("Access-Control-Allow-Origin", "*")
            self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
            self.send_header("Access-Control-Allow-Headers", "Content-Type")
            self.send_header("Access-Control-Allow-Private-Network", "true")
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_OPTIONS(self):
            self._send(204)

        def do_GET(self):
            if self.path.startswith("/ping"):
                self._send(200, {"ok": True, **status_fn()})
            else:
                self._send(404, {"ok": False})

        def do_POST(self):
            if not self.path.startswith("/urls"):
                return self._send(404, {"ok": False})
            try:
                n = int(self.headers.get("Content-Length", "0"))
                if n > 5_000_000:
                    return self._send(413, {"ok": False})
                data = json.loads(self.rfile.read(n) or b"{}")
                urls = enrich.extract_urls("\n".join(str(u) for u in data.get("urls", [])))
                on_urls(urls, bool(data.get("done")))
                self._send(200, {"ok": True, "accepted": len(urls), **status_fn()})
            except Exception as e:
                self._send(400, {"ok": False, "error": str(e)})

        def log_message(self, *a):
            pass

    for p in ports:
        try:
            srv = ThreadingHTTPServer(("127.0.0.1", p), H)
        except OSError:
            continue
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        return srv, p
    return None, None
