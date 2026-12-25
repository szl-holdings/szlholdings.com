"""Exercise the public-site check over real TLS and curl."""
import http.server
import os
import ssl
import shutil
import subprocess
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from tools.verify_live_site import probe


@unittest.skipUnless(shutil.which("openssl") and shutil.which("curl"), "TLS integration needs curl and OpenSSL")
class LiveProbeTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        work = tempfile.TemporaryDirectory()
        cls.addClassCleanup(work.cleanup)
        cert, key = (Path(work.name) / name for name in ("cert.pem", "key.pem"))
        subprocess.run(
            ["openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-days", "1",
             "-subj", "/CN=localhost", "-addext", "subjectAltName=DNS:localhost",
             "-keyout", str(key), "-out", str(cert)],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True,
        )

        class Handler(http.server.BaseHTTPRequestHandler):
            def handle(self):
                try:
                    super().handle()
                except (ConnectionResetError, BrokenPipeError):
                    pass  # The hostname-mismatch client rejects the test certificate.

            def do_GET(self):
                self.server.seen.append(self.path)
                if self.path == "/slow":
                    time.sleep(0.35)
                status = {"/redirect": 302, "/missing": 404}.get(self.path, 200)
                self.send_response(status)
                if status == 302:
                    self.send_header("Location", "/ok")
                self.send_header("Content-Type", "text/plain" if self.path == "/type" else "text/html; charset=utf-8")
                body = {"/drift": b"company domain of record!", "/large": b"a" * 2048,
                        "/empty": b"", "/partial": b"company"}.get(self.path, b"company domain of record.")
                declared = 24 if self.path == "/partial" else len(body)
                self.send_header("Content-Length", str(declared))
                self.end_headers()
                try:
                    self.wfile.write(body)
                except OSError:
                    pass  # The deadline test has already closed its socket.

            def log_message(self, format, *args):
                pass

        server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        cls.addClassCleanup(server.server_close)
        tls = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        tls.minimum_version = ssl.TLSVersion.TLSv1_2
        tls.load_cert_chain(cert, key)
        server.socket = tls.wrap_socket(server.socket, server_side=True)
        server.seen = []
        cls.server = server
        cls.origin = f"https://localhost:{server.server_port}"
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        cls.addClassCleanup(thread.join)
        cls.addClassCleanup(server.shutdown)
        env = patch.dict(os.environ, {"CURL_CA_BUNDLE": str(cert), "NO_PROXY": "localhost,127.0.0.1"})
        env.start()
        cls.addClassCleanup(env.stop)

    def test_responses(self):
        expected = b"company domain of record."
        for path, state in {
            "/ok": "LIVE_HTTPS_OK", "/drift": "LIVE_CONTENT_MISMATCH",
            "/empty": "LIVE_CONTENT_MISMATCH", "/large": "LIVE_CONTENT_MISMATCH",
            "/partial": "LIVE_PROBE_FAILED",
            "/type": "LIVE_MEDIA_MISMATCH", "/missing": "LIVE_HTTP_MISMATCH",
            "/redirect": "LIVE_HTTP_MISMATCH", "/slow": "LIVE_TIMEOUT",
        }.items():
            with self.subTest(path=path):
                before = len(self.server.seen)
                result = probe(self.origin, path, expected, "text/html", deadline=0.1 if path == "/slow" else 3)
                self.assertEqual(result["state"], state, result)
                if path == "/redirect":
                    self.assertEqual(self.server.seen[before:], [path])
                if path == "/ok":
                    self.assertEqual(result["served_sha256"], result["expected_sha256"])

    def test_name_mismatch_fails_at_tls(self):
        origin = self.origin.replace("localhost", "127.0.0.1")
        self.assertEqual(probe(origin, "/ok", b"body", "text/html")["state"], "LIVE_TLS_FAILED")
