"""Stdlib http.server Web UI + JSON API (no third-party dependencies)."""
from __future__ import annotations
import json, tempfile
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from .orchestrator import Orchestrator, replay_trace

STATIC = Path(__file__).resolve().parent.parent / "static"
CKPT = Path(tempfile.gettempdir()) / "multi-agent-research-checkpoints"

def make_handler():
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *a): pass
        def _send(self, code, body, ctype="application/json; charset=utf-8"):
            data = body if isinstance(body, bytes) else body.encode("utf-8")
            self.send_response(code); self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(data))); self.end_headers(); self.wfile.write(data)
        def do_GET(self):
            if self.path in ("/", "/index.html"):
                return self._send(200, (STATIC / "index.html").read_bytes(), "text/html; charset=utf-8")
            if self.path.startswith("/static/"):
                name = Path(self.path).name; f = STATIC / name
                if f.exists():
                    ctype = "text/javascript" if name.endswith(".js") else "text/css"
                    return self._send(200, f.read_bytes(), ctype + "; charset=utf-8")
                return self._send(404, json.dumps({"error": "not found"}))
            if self.path == "/api/health":
                return self._send(200, json.dumps({"status": "ok", "service": "multi-agent-research"}))
            return self._send(404, json.dumps({"error": "not found"}))
        def do_POST(self):
            length = int(self.headers.get("Content-Length", 0))
            try: payload = json.loads(self.rfile.read(length) or b"{}")
            except json.JSONDecodeError: return self._send(400, json.dumps({"error": "invalid json"}))
            if self.path == "/api/research":
                question = str(payload.get("question", "")).strip()
                if not question: return self._send(400, json.dumps({"error": "question required"}, ensure_ascii=False))
                orch = Orchestrator(checkpoint_dir=str(CKPT),
                                    inject_fault=payload.get("inject_fault") or None)
                result = orch.run(question, run_id=payload.get("run_id") or None,
                                  resume=bool(payload.get("resume")))
                result["replay"] = replay_trace(result["trace"])
                return self._send(200, json.dumps(result, ensure_ascii=False))
            if self.path == "/api/eval":
                from .evaluate import run_eval
                return self._send(200, json.dumps(run_eval(), ensure_ascii=False))
            return self._send(404, json.dumps({"error": "not found"}))
    return Handler

def serve(host="127.0.0.1", port=8765):
    server = ThreadingHTTPServer((host, port), make_handler())
    print(f"multi-agent-research listening on http://{host}:{port}")
    server.serve_forever()
