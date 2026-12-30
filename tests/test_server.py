import json, threading, unittest, urllib.request
from http.server import ThreadingHTTPServer
from multi_agent_research.server import make_handler

class TestServer(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), make_handler())
        cls.port = cls.server.server_address[1]
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True); cls.thread.start()
    @classmethod
    def tearDownClass(cls): cls.server.shutdown()
    def _get(self, path):
        with urllib.request.urlopen(f"http://127.0.0.1:{self.port}{path}", timeout=5) as r:
            return r.status, r.read().decode("utf-8")
    def test_health(self):
        status, body = self._get("/api/health")
        self.assertEqual(status, 200); self.assertEqual(json.loads(body)["status"], "ok")
    def test_index_page(self):
        status, body = self._get("/")
        self.assertEqual(status, 200); self.assertIn("多 Agent 研究助手", body)
    def test_research_api(self):
        req = urllib.request.Request(f"http://127.0.0.1:{self.port}/api/research",
            data=json.dumps({"question": "澜江物流路径优化能带来什么改善？"}).encode(),
            headers={"Content-Type": "application/json"}, method="POST")
        with urllib.request.urlopen(req, timeout=10) as r:
            data = json.loads(r.read().decode("utf-8"))
        self.assertIn("研究报告", data["report"]); self.assertIn("replay", data)
    def test_research_api_requires_question(self):
        req = urllib.request.Request(f"http://127.0.0.1:{self.port}/api/research",
            data=b"{}", headers={"Content-Type": "application/json"}, method="POST")
        with self.assertRaises(urllib.error.HTTPError) as ctx: urllib.request.urlopen(req, timeout=5)
        self.assertEqual(ctx.exception.code, 400)
if __name__ == "__main__": unittest.main()
