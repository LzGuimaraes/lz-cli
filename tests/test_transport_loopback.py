"""Real HTTP transport against a loopback-only protocol fixture."""

import json
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from lz.ai.transport import Cancellation, ProviderError, events, request


class Fixture(BaseHTTPRequestHandler):
    def send_bytes(self, status, raw, headers=None):
        self.send_response(status)
        for key, value in (headers or {}).items():
            self.send_header(key, value)
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def do_GET(self):
        if self.path == "/redirect":
            self.send_bytes(302, b"", {"Location": "http://127.0.0.1:9/should-not-follow"})
        else:
            self.send_bytes(429, b"{}", {"Retry-After": "7"})

    def do_POST(self):
        payload = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        raw = "data: " + json.dumps({"echo": payload["fixture"]}) + "\n\ndata: [DONE]\n"
        self.send_bytes(200, raw.encode(), {"Content-Type": "text/event-stream"})

    def log_message(self, *_):
        pass


class LoopbackTransport(unittest.TestCase):
    def setUp(self):
        try:
            self.server = ThreadingHTTPServer(("127.0.0.1", 0), Fixture)
        except PermissionError:
            self.skipTest("O sandbox não permite servir HTTP no loopback.")
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.addCleanup(self.close)
        self.endpoint = ("127.0.0.1", self.server.server_port, False)

    def close(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=2)

    def test_json_post_and_sse_response(self):
        cancel = Cancellation()
        with request(self.endpoint, "/post", {}, cancel, {"fixture": "mensagem de teste"}) as response:
            self.assertEqual(list(events(response, "sse", cancel)), [{"echo": "mensagem de teste"}])

    def test_http_status_keeps_quota_and_rejects_redirect(self):
        for path, text in (("/limit", "atingiu"), ("/redirect", "redirecionar")):
            with self.subTest(path=path), self.assertRaisesRegex(ProviderError, text) as raised:
                with request(self.endpoint, path, {}, Cancellation()):
                    self.fail("A requisição deveria falhar antes de entregar o corpo.")
            if path == "/limit":
                self.assertEqual(raised.exception.limits["retry-after"], "7")
