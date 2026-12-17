"""The local server must only answer its own page (no cross-site requests)."""
import http.client
import json
import os
import sys
import tempfile
import threading
import unittest
from http.server import ThreadingHTTPServer

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.environ["MEDIA_ENCODER_HOME"] = tempfile.mkdtemp()

import server  # noqa: E402
from encoder.queue import JobQueue  # noqa: E402
from encoder.watch import Watcher  # noqa: E402


class ServerTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        server.QUEUE = JobQueue(concurrency=1)
        server.WATCH = Watcher(server.QUEUE, os.path.join(os.environ["MEDIA_ENCODER_HOME"], "w.json"))
        cls.srv = ThreadingHTTPServer(("127.0.0.1", 0), server.Handler)
        cls.port = cls.srv.server_address[1]
        threading.Thread(target=cls.srv.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown()

    def req(self, method, path, headers=None, body=None):
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        c.request(method, path, body=json.dumps(body) if body is not None else None, headers=headers or {})
        r = c.getresponse()
        data = r.read()
        c.close()
        return r.status, data

    def test_own_page_ok(self):
        st, data = self.req("GET", "/api/jobs")
        self.assertEqual(st, 200)
        st, _ = self.req("POST", "/api/expand", {"Origin": f"http://127.0.0.1:{self.port}",
                                                 "Content-Type": "application/json"}, {"paths": []})
        self.assertEqual(st, 200)

    def test_foreign_origin_refused(self):
        for origin in ("https://evil.example", "null", "http://127.0.0.1:1"):
            st, _ = self.req("POST", "/api/expand", {"Origin": origin}, {"paths": []})
            self.assertEqual(st, 403, origin)

    def test_foreign_host_refused(self):
        st, _ = self.req("GET", "/api/jobs", {"Host": f"evil.example:{self.port}"})
        self.assertEqual(st, 403)

    def test_doctor(self):
        st, data = self.req("GET", "/api/doctor")
        self.assertEqual(st, 200)
        self.assertIn("checks", json.loads(data))

    def test_status_has_platform_fields(self):
        st, data = self.req("GET", "/api/status")
        self.assertEqual(st, 200)
        s = json.loads(data)
        for k in ("native_picker", "is_windows", "version", "data_dir"):
            self.assertIn(k, s)


if __name__ == "__main__":
    unittest.main()
