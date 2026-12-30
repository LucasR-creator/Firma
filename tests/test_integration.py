"""Offline regressions against the actual HTTP server."""
import base64
import http.client
import io
import json
import re
import threading
import unittest
from unittest.mock import patch
import zipfile

import firma


class HttpTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = firma.ThreadingHTTPServer(("127.0.0.1", 0), firma.App)
        cls.address = "127.0.0.1:" + str(cls.server.server_port)
        cls.host_patch = patch.object(firma, "host", cls.address)
        cls.host_patch.start()
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join()
        cls.host_patch.stop()

    def call(self, path, data=None, *, headers=None, method=None):
        request_headers = {
            "Origin": "http://" + self.address,
            "X-Firma": firma.secret,
            "Content-Type": "application/json",
        }
        request_headers.update(headers or {})
        conn = http.client.HTTPConnection(self.address, timeout=5)
        try:
            body = json.dumps(data).encode() if data is not None else None
            conn.request(method or ("GET" if data is None else "POST"), path,
                         body, request_headers)
            response = conn.getresponse()
            return response.status, response.read()
        finally:
            conn.close()

    def test_page_injects_session_token(self):
        status, body = self.call("/")
        self.assertEqual(status, 200)
        self.assertNotIn(b"__SECRET__", body)
        self.assertNotIn(b"__FIRMA_JS__", body)
        token = re.search(rb"""["']X-Firma["']:\s*["']([a-f0-9]{64})["']""", body)[1].decode()
        self.assertEqual(self.call("/catalogo29", headers={"X-Firma": token})[0], 200)

    def test_wrong_token(self):
        self.assertEqual(self.call("/run", {}, headers={"X-Firma": "wrong"})[0], 403)

    def test_wrong_origin(self):
        self.assertEqual(self.call("/lab", {}, headers={"Origin": "http://example.test"})[0], 403)

    def test_wrong_host(self):
        self.assertEqual(self.call("/", headers={"Host": "example.test"})[0], 404)

    def test_catalog_requires_token(self):
        self.assertEqual(self.call("/catalogo29", headers={"X-Firma": ""})[0], 404)

    def test_invalid_model_requests(self):
        for value in ([], {}, {"model": 7}, {"model": "x", "messages": []},
                      {"model": "x", "messages": [{"role": "user", "content": 7}]}):
            with self.subTest(value=value):
                self.assertEqual(self.call("/run", value)[0], 400)

    def test_paid_model_rejected(self):
        status, body = self.call("/run", {"model": "openrouter/vendor/paid",
                          "messages": [{"role": "user", "content": "Oi"}]})
        self.assertEqual(status, 403)
        self.assertEqual(json.loads(body)["code"], "paid")

    def test_simulated_free_model_stream(self):
        name = "opencode/demo-free"
        with patch.object(firma, "models", [name]), patch.object(
            firma, "command", return_value="Entrega de teste"
        ) as provider:
            status, body = self.call("/run", {"model": name,
                "messages": [{"role": "user", "content": "Ata: criar login"}]})
        self.assertEqual(status, 200)
        self.assertEqual(json.loads(body)["choices"][0]["message"]["content"], "Entrega de teste")
        self.assertIn("Ata: criar login", provider.call_args.args[1])

    def test_sql_lab(self):
        status, body = self.call("/lab", {"files": {"main.sql": "SELECT 42 AS resposta;"},
                          "entry": "main.sql", "lang": "sql"})
        self.assertEqual(status, 200)
        self.assertIn("42", json.loads(body)["out"])

    def test_lab_rejects_path_traversal(self):
        status, _ = self.call("/lab", {"op": "zip", "files": {"../private": "x"}})
        self.assertEqual(status, 400)

    def test_lab_zip(self):
        status, body = self.call("/lab", {"op": "zip", "files": {"index.html": "<main>Oi</main>"}})
        self.assertEqual(status, 200)
        with zipfile.ZipFile(io.BytesIO(base64.b64decode(json.loads(body)["zip"]))) as archive:
            self.assertEqual(archive.read("index.html"), b"<main>Oi</main>")

    def test_script_catalog_escapes_html(self):
        with patch.object(firma, "catalog_view", ({}, "</script><script>alert(1)</script>")):
            status, body = self.call("/")
        self.assertEqual(status, 200)
        self.assertNotIn(b"</script><script>alert(1)", body)
        self.assertIn(b"\\u003c/script>", body)


if __name__ == "__main__":
    unittest.main()
